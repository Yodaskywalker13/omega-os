"""Execução da instalação: debootstrap/chroot (online) ou cópia do live (offline)."""

from __future__ import annotations

import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__, partitioning, profiles, releases, system, ui

__all__ = ["InstallConfig", "install"]

SOURCE_ROOT = Path("/")
DEFAULT_TARGET = Path("/target")
GITHUB_PACKAGES_DIR = Path("/var/tmp/omega-pkgs")


@dataclass
class InstallConfig:
    mode: str  # "offline" | "online"
    browser: str = "none"
    desktop: str = "none"
    profile: str = "base"
    disk: system.Disk | None = None
    plan: partitioning.PartitionPlan | None = None
    username: str = ""
    fullname: str = ""
    password: str = ""
    root_password: str = ""
    hostname: str = "omega"
    timezone: str = "America/Sao_Paulo"
    locale: str = "pt_BR.UTF-8"
    keymap: str = "br"
    target: Path = DEFAULT_TARGET
    started_at: float = field(default_factory=time.time)
    installed_apps: set[str] = field(default_factory=set)

    @property
    def online(self) -> bool:
        return self.mode == "online"


# ---------------------------------------------------------------------------
# Etapas da instalação
# ---------------------------------------------------------------------------
def install(config: InstallConfig) -> None:
    """Executa a instalação completa. Levanta exceção em caso de falha."""
    if config.plan is None:
        raise ValueError("Plano de particionamento ausente.")
    target = config.target
    system.log(
        "=== início da instalação: "
        f"modo={config.mode} perfil={config.profile} de={config.desktop} "
        f"navegador={config.browser} disco={config.plan.disk} ==="
    )
    try:
        ui.section("Preparando o disco")
        partitioning.mount_plan(config.plan, target)

        ui.section("Instalando o sistema base")
        if config.online:
            ui.info("Sincronizando o relógio com a rede...")
            if system.sync_clock():
                ui.success("Relógio do sistema conferido.")
            else:
                ui.warn(
                    "Não foi possível sincronizar o relógio. Se o apt reclamar de "
                    "assinatura, ajuste a data da máquina e tente de novo."
                )
            _install_base_online(config)
        else:
            _install_base_offline(config)
        partitioning.write_fstab(config.plan, target)

        ui.section("Configurando o sistema")
        _write_basic_config(config)
        _configure_apt(config)
        system.mount_chroot(target)
        if config.online:
            _apt_update(config)
            _install_packages(config)
            _install_external_apps(config)
        else:
            _cleanup_live_system(config)
        _configure_services(config)
        _create_user(config)
        _install_omega_ecosystem(config)
        _install_bootloader(config)
        _finalize(config)
    finally:
        system.umount_chroot(target)
        partitioning.unmount_plan(config.plan, target)
        system.log("=== fim da instalação ===")


# ---------------------------------------------------------------------------
# Base do sistema
# ---------------------------------------------------------------------------
_DEBOOTSTRAP_INCLUDE = ",".join(
    [
        "systemd-sysv",
        "dbus",
        "kmod",
        "udev",
        "network-manager",
        "wpasupplicant",
        "linux-image-amd64",
        "initramfs-tools",
        "firmware-linux-free",
        "firmware-iwlwifi",
        "firmware-realtek",
        "firmware-atheros",
        "firmware-brcm80211",
        "firmware-amd-graphics",
        "firmware-intel-sound",
        "firmware-misc-nonfree",
        "sudo",
        "locales",
        "tzdata",
        "console-setup",
        "keyboard-configuration",
        "kbd",
        "rsync",
        "wget",
        "curl",
        "ca-certificates",
        "gnupg",
        "xz-utils",
        "zstd",
        "parted",
        "dosfstools",
        "e2fsprogs",
        "os-prober",
        "efibootmgr",
        "nano",
        "less",
        "bash-completion",
        "htop",
        "python3",
    ]
)


def _install_base_online(config: InstallConfig) -> None:
    mirror = system.detect_mirror()
    ui.info(f"Espelho Debian: {mirror}")
    ui.info("Baixando e instalando a base mínima com debootstrap (pode demorar)...")
    command = [
        "debootstrap",
        "--arch=amd64",
        "--variant=minbase",
        "--components=main,contrib,non-free,non-free-firmware",
        f"--include={_DEBOOTSTRAP_INCLUDE}",
        "trixie",
        str(config.target),
        mirror,
    ]
    system.run(command, env={"DEBIAN_FRONTEND": "noninteractive"})
    ui.success("Base Debian 13 instalada.")


_RSYNC_EXCLUDES = (
    "/proc",
    "/sys",
    "/dev",
    "/run",
    "/tmp",
    "/mnt",
    "/media",
    "/live",
    "/cdrom",
    "/target",
    "/lost+found",
    "/var/cache/apt/archives",
    "/var/log",
    "/root/.bash_history",
    "/etc/mtab",
    "/etc/resolv.conf",
)


def _install_base_offline(config: InstallConfig) -> None:
    """Copia o sistema live (que é a base mínima) para o destino, sem rede."""
    target = str(config.target)
    ui.info("Copiando o sistema live para o disco (modo offline, sem rede)...")
    command = ["rsync", "-aAXH", "--numeric-ids"]
    command += [f"--exclude={item.lstrip('/')}" for item in _RSYNC_EXCLUDES]
    command += ["/", target + "/"]
    system.run(command)

    # Diretórios ponto de montagem/temporários não são copiados pelo rsync.
    for directory, mode in (
        ("proc", "0555"),
        ("sys", "0555"),
        ("dev", "0755"),
        ("run", "0755"),
        ("tmp", "1777"),
        ("mnt", "0755"),
        ("media", "0755"),
        ("var/log", "0755"),
        ("var/tmp", "1777"),
    ):
        path = f"{target}/{directory}"
        system.run(["mkdir", "-p", path], check=False)
        system.run(["chmod", mode, path], check=False)

    system.run(
        ["rm", "-f", target + "/etc/systemd/system/getty@tty1.service.d/autologin.conf"],
        check=False,
    )
    system.run(["rm", "-f", target + "/root/.bash_profile"], check=False)
    system.run(["rm", "-f", target + "/etc/machine-id"], check=False)
    ui.success("Sistema base copiado.")


def _cleanup_live_system(config: InstallConfig) -> None:
    """Remove do destino os pacotes e resquícios do sistema live."""
    target = str(config.target)
    ui.info("Removendo os componentes de sistema live do destino...")
    system.chroot(
        target,
        "apt-get purge -y live-boot live-boot-initramfs-tools "
        "live-config live-config-systemd >/dev/null 2>&1 || true",
        check=False,
    )
    for leftover in ("/etc/live", "/lib/live", "/usr/share/live", "/etc/live.conf"):
        system.run(["rm", "-rf", target + leftover], check=False)


# ---------------------------------------------------------------------------
# Configuração e pacotes
# ---------------------------------------------------------------------------
def _write(path: Path, content: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    path.chmod(mode)


def _write_basic_config(config: InstallConfig) -> None:
    target = config.target
    _write(target / "etc" / "hostname", config.hostname + "\n")
    _write(
        target / "etc" / "hosts",
        "127.0.0.1\tlocalhost\n"
        "127.0.1.1\t%s\n"
        "::1\t\tlocalhost ip6-localhost ip6-loopback\n"
        "ff02::1\t\tip6-allnodes\n"
        "ff02::2\t\tip6-allrouters\n" % config.hostname,
    )
    _write(
        target / "etc" / "locale.gen",
        f"{config.locale} UTF-8\nen_US.UTF-8 UTF-8\n",
    )
    _write(
        target / "etc" / "default" / "locale",
        f'LANG="{config.locale}"\nLANGUAGE="{config.locale.split(".")[0]}"\n',
    )
    _write(
        target / "etc" / "default" / "keyboard",
        'XKBMODEL="pc105"\nXKBLAYOUT="%s"\nXKBVARIANT=""\nXKBOPTIONS=""\n'
        'BACKSPACE="guess"\n' % config.keymap,
    )
    _write(target / "etc" / "timezone", config.timezone + "\n")
    system.run(
        ["ln", "-sf", f"/usr/share/zoneinfo/{config.timezone}", str(target / "etc" / "localtime")],
        check=False,
    )
    system.run(["rm", "-f", str(target / "etc" / "machine-id")], check=False)


def _configure_apt(config: InstallConfig) -> None:
    target = config.target
    mirror = system.detect_mirror()
    lines = [
        "# Repositórios do Ômega OS (Debian 13 Trixie)",
        f"deb {mirror} trixie main contrib non-free non-free-firmware",
        f"deb {mirror} trixie-updates main contrib non-free non-free-firmware",
        "deb http://security.debian.org/debian-security trixie-security main contrib non-free non-free-firmware",
        "",
    ]
    _write(target / "etc" / "apt" / "sources.list", "\n".join(lines))
    sources_dir = target / "etc" / "apt" / "sources.list.d"
    if sources_dir.is_dir():
        for entry in sources_dir.iterdir():
            if entry.suffix in (".list", ".sources"):
                entry.unlink()
    # Evita que o apt tente usar o meio live como repositório no chroot.
    _write(target / "etc" / "apt" / "apt.conf.d" / "99omega-no-cdrom", "")


def _apt_update(config: InstallConfig) -> None:
    target = str(config.target)
    if profiles.needs_i386(config.profile):
        ui.info("Habilitando a arquitetura i386 (Steam/Wine)...")
        system.chroot(target, ["dpkg", "--add-architecture", "i386"])
    ui.info("Atualizando os índices do apt...")
    system.chroot(
        target,
        ["/usr/bin/env", "DEBIAN_FRONTEND=noninteractive", "/usr/bin/apt-get", "update"],
    )


def _apt_install(config: InstallConfig, packages: list[str], *, simulate: bool = True) -> None:
    if not packages:
        return
    target = str(config.target)
    env = ["/usr/bin/env", "DEBIAN_FRONTEND=noninteractive"]
    options = [
        "-o", "Dpkg::Options::=--force-confdef",
        "-o", "Dpkg::Options::=--force-confold",
    ]
    if simulate:
        result = system.chroot(
            target,
            env + ["/usr/bin/apt-get", "install", "-s", "-y"] + options + packages,
            check=False,
            capture=True,
        )
        if result.returncode != 0:
            ui.warn("O apt não conseguiu resolver todos os pacotes:")
            detail = (result.stdout or "") + (result.stderr or "")
            print("\n".join(detail.strip().splitlines()[-12:]))
            if not ui.confirm("Tentar instalar mesmo assim?", default=False):
                raise RuntimeError("Instalação de pacotes abortada pelo usuário.")
    system.chroot(
        target,
        env + ["/usr/bin/apt-get", "install", "-y", "--no-install-recommends"] + options + packages,
    )


def _install_packages(config: InstallConfig) -> None:
    packages = profiles.packages_for(config.profile, config.desktop, config.browser)
    ui.info(f"Instalando {len(packages)} pacotes (ambiente, navegador e perfil)...")
    _apt_install(config, packages)
    if "flatpak" in packages:
        ui.info("Configurando o Flathub no Flatpak...")
        system.chroot(
            config.target,
            [
                "/usr/bin/flatpak", "remote-add", "--if-not-exists", "flathub",
                "https://dl.flathub.org/repo/flathub.flatpakrepo",
            ],
            check=False,
        )
    ui.success("Pacotes do perfil instalados.")


def _install_external_apps(config: InstallConfig) -> None:
    apps = profiles.external_apps(config.profile)
    if not apps:
        return
    GITHUB_PACKAGES_DIR.mkdir(parents=True, exist_ok=True)
    for app in apps:
        ui.info(f"Buscando a última release estável do {app.name}...")
        try:
            asset = releases.latest_stable_deb(app.repo, app.arch_tokens)
            ui.info(f"{app.name} {asset.tag}: {asset.name}")
            local = releases.download(asset, GITHUB_PACKAGES_DIR / asset.name)
            remote = f"/var/tmp/{asset.name}"
            shutil.copy2(local, config.target / "var" / "tmp" / asset.name)
            _apt_install(config, [remote], simulate=False)
            system.chroot(config.target, ["rm", "-f", remote], check=False)
            config.installed_apps.add(app.key)
            ui.success(f"{app.name} instalado.")
        except (releases.ReleaseError, system.CommandError) as exc:
            ui.warn(f"Não foi possível instalar o {app.name}: {exc}")
            if not ui.confirm("Continuar a instalação sem esse aplicativo?", default=True):
                raise


def _configure_services(config: InstallConfig) -> None:
    target = str(config.target)
    ui.info("Ajustando locale, fuso horário e serviços...")
    system.chroot(
        target,
        ["/usr/bin/env", "DEBIAN_FRONTEND=noninteractive", "/usr/sbin/locale-gen"],
        check=False,
    )
    system.chroot(
        target,
        ["/usr/bin/env", "DEBIAN_FRONTEND=noninteractive", "/usr/sbin/dpkg-reconfigure", "-f", "noninteractive", "tzdata"],
        check=False,
    )
    system.chroot(target, ["/usr/bin/systemctl", "enable", "NetworkManager.service"], check=False)
    display_manager = profiles.desktop(config.desktop).display_manager if config.online else None
    if display_manager and config.desktop != "none":
        system.chroot(target, ["/usr/bin/systemctl", "enable", display_manager], check=False)
        system.chroot(target, ["/usr/bin/systemctl", "set-default", "graphical.target"], check=False)
    else:
        system.chroot(target, ["/usr/bin/systemctl", "set-default", "multi-user.target"], check=False)
    system.chroot(target, ["/usr/bin/systemctl", "enable", "fstrim.timer"], check=False)
    system.chroot(target, ["/usr/bin/systemctl", "enable", "systemd-timesyncd.service"], check=False)
    system.chroot(target, ["/usr/bin/systemd-machine-id-setup"], check=False)


def _create_user(config: InstallConfig) -> None:
    target = str(config.target)
    ui.info(f"Criando o usuário {config.username}...")
    candidates = ["sudo", "audio", "video", "plugdev", "netdev", "cdrom", "bluetooth"]
    groups = [
        group
        for group in candidates
        if system.chroot(target, ["/usr/bin/getent", "group", group], check=False, capture=True).returncode == 0
    ]
    command = ["/usr/sbin/useradd", "-m", "-s", "/bin/bash", "-c", config.fullname or config.username]
    if groups:
        command += ["-G", ",".join(groups)]
    command.append(config.username)
    system.chroot(target, command)
    system.chroot(target, ["/usr/sbin/chpasswd"], stdin_text=f"{config.username}:{config.password}\n")
    if config.root_password:
        system.chroot(target, ["/usr/sbin/chpasswd"], stdin_text=f"root:{config.root_password}\n")
    else:
        system.chroot(target, ["/usr/bin/passwd", "-l", "root"], check=False)


# ---------------------------------------------------------------------------
# Ecossistema Ômega
# ---------------------------------------------------------------------------
def _copy(source: str, destination: Path) -> bool:
    origin = SOURCE_ROOT / source.lstrip("/")
    if not origin.exists():
        ui.warn(f"Arquivo do ecossistema ausente: {source}")
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(origin, destination)
    return True


def _copy_tree(source: str, destination: Path) -> bool:
    origin = SOURCE_ROOT / source.lstrip("/")
    if not origin.is_dir():
        ui.warn(f"Diretório do ecossistema ausente: {source}")
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(origin, destination, dirs_exist_ok=True)
    return True


def _install_omega_ecosystem(config: InstallConfig) -> None:
    ui.section("Aplicando o ecossistema Ômega")
    target = config.target
    _copy("/usr/share/pixmaps/omega-logo.png", target / "usr/share/pixmaps/omega-logo.png")
    _copy_tree("/usr/share/wallpapers/omega", target / "usr/share/wallpapers/omega")

    if config.desktop == "none":
        ui.info("Sem ambiente gráfico: os atalhos gráficos do Ômega não foram instalados.")
        return

    for binary in ("omega-welcome", "omega-launcher", "omega-set-wallpaper", "omega-windows-layout"):
        _copy(f"/usr/local/bin/{binary}", target / "usr" / "local" / "bin" / binary)

    applications = target / "usr/share/applications"
    applications.mkdir(parents=True, exist_ok=True)
    for desktop_file in ("omega-welcome.desktop", "omega-launcher.desktop"):
        if _copy(f"/usr/share/omega/{desktop_file}", applications / desktop_file):
            _copy(
                f"/usr/share/omega/{desktop_file}",
                target / "etc/skel/Desktop" / desktop_file,
            )

    _copy(
        "/usr/share/omega/omega-welcome-autostart.desktop",
        target / "etc/xdg/autostart/omega-welcome.desktop",
    )
    _copy(
        "/usr/share/omega/omega-welcome-autostart.desktop",
        target / "etc/skel/.config/autostart/omega-welcome.desktop",
    )
    if config.desktop == "kde":
        _copy(
            "/usr/share/omega/omega-wallpaper.desktop",
            target / "etc/xdg/autostart/omega-wallpaper.desktop",
        )
        _copy("/usr/share/omega/kdeglobals", target / "etc/skel/.config/kdeglobals")

    if "linuxtoys" in config.installed_apps:
        if _copy(
            "/usr/share/omega/linuxtoys.desktop",
            target / "usr/share/applications/toys.linux.LinuxToys.desktop",
        ):
            _copy(
                "/usr/share/omega/linuxtoys.desktop",
                target / "etc/skel/Desktop/LinuxToys.desktop",
            )

    if config.profile == "windows" and config.desktop == "kde":
        _windows_kde_layout(config)
    ui.success("Ecossistema Ômega aplicado.")


def _windows_kde_layout(config: InstallConfig) -> None:
    """Configura o KDE com aparência e comportamento familiares ao Windows."""
    target = config.target
    home = target / "home" / config.username
    skel = target / "etc" / "skel"

    kdeglobals = (
        "[KDE]\n"
        "LookAndFeelPackage=org.kde.breezedark.desktop\n"
        "SingleClick=false\n\n"
        "[General]\n"
        "ColorScheme=BreezeDark\n\n"
        "[Icons]\n"
        "Theme=breeze-dark\n"
    )
    kwinrc = (
        "[org.kde.kdecoration2]\n"
        "ButtonsOnLeft=\n"
        "ButtonsOnRight=IAX\n\n"
        "[Windows]\n"
        "ClickRaise=true\n"
    )
    dolphinrc = "[General]\nDoubleClickToOpenItems=true\n"
    autostart = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Ômega Windows Layout\n"
        "Exec=/usr/local/bin/omega-windows-layout\n"
        "X-KDE-autostart-after=panel\n"
        "NoDisplay=true\n"
    )

    for base in (skel, home):
        _write(base / ".config" / "kdeglobals", kdeglobals)
        _write(base / ".config" / "kwinrc", kwinrc)
        _write(base / ".config" / "dolphinrc", dolphinrc)
        _write(base / ".config" / "autostart" / "omega-windows-layout.desktop", autostart)

    if home.exists():
        system.run(["chown", "-R", f"{config.username}:{config.username}", str(home)], check=False)


# ---------------------------------------------------------------------------
# Bootloader e finalização
# ---------------------------------------------------------------------------
def _install_bootloader(config: InstallConfig) -> None:
    assert config.plan is not None
    target = str(config.target)
    ui.section("Instalando o gerenciador de boot (GRUB)")

    if config.online:
        if config.plan.uefi:
            _apt_install(config, ["grub-efi-amd64", "efibootmgr"])
        else:
            # Evita o prompt do debconf sobre onde instalar o GRUB (BIOS).
            system.chroot(
                target,
                f"echo 'grub-pc grub-pc/install_devices multiselect {config.plan.disk}' "
                "| /usr/bin/debconf-set-selections",
                check=False,
            )
            _apt_install(config, ["grub-pc"])

    grub_default = target + "/etc/default/grub"
    if Path(grub_default).exists():
        content = Path(grub_default).read_text(encoding="utf-8")
        if "GRUB_DISABLE_OS_PROBER" in content:
            content = "\n".join(
                "GRUB_DISABLE_OS_PROBER=false" if line.startswith("GRUB_DISABLE_OS_PROBER") else line
                for line in content.splitlines()
            )
        else:
            content += "\nGRUB_DISABLE_OS_PROBER=false\n"
        _write(Path(grub_default), content + ("" if content.endswith("\n") else "\n"))

    if config.plan.uefi:
        system.chroot(
            target,
            [
                "/usr/sbin/grub-install", "--target=x86_64-efi",
                "--efi-directory=/boot/efi",
                "--bootloader-id=OmegaOS",
                "--recheck",
            ],
        )
        # Caminho removível de segurança (caso a NVRAM seja ignorada).
        system.chroot(
            target,
            [
                "/usr/sbin/grub-install", "--target=x86_64-efi",
                "--efi-directory=/boot/efi",
                "--removable", "--no-nvram", "--recheck",
            ],
            check=False,
        )
    else:
        system.chroot(
            target,
            ["/usr/sbin/grub-install", "--target=i386-pc", "--recheck", config.plan.disk],
        )

    system.chroot(target, ["/usr/sbin/update-initramfs", "-u", "-k", "all"], check=False)
    system.chroot(target, ["/usr/sbin/update-grub"], check=False)
    ui.success("GRUB instalado.")


def _finalize(config: InstallConfig) -> None:
    target = config.target
    ui.info("Finalizando (limpeza, log e sincronização)...")
    _write(
        target / "etc" / "omega" / "release",
        "OMEGA_NAME=\"Ômega OS\"\n"
        f"OMEGA_VERSION=\"{__version__}\"\n"
        f"OMEGA_PROFILE=\"{config.profile}\"\n"
        f"OMEGA_DESKTOP=\"{config.desktop}\"\n"
        f"OMEGA_BROWSER=\"{config.browser}\"\n"
        f"OMEGA_MODE=\"{config.mode}\"\n"
        f"OMEGA_INSTALL_DATE=\"{time.strftime('%Y-%m-%d %H:%M:%S')}\"\n",
    )
    system.chroot(target, ["/usr/bin/apt-get", "clean"], check=False)
    try:
        shutil.copy2(system.log_path(), target / "var" / "log" / "omega-installer.log")
    except OSError:
        pass
    system.run(["sync"], check=False)
