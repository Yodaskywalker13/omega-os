"""Catálogo de navegadores, ambientes gráficos e perfis do Ômega OS.

Os pacotes daqui são instalados no sistema final (não entram na ISO live), por
isso os perfis podem ser completos sem aumentar o tamanho da imagem.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "BROWSERS",
    "DESKTOPS",
    "GITHUB_APPS",
    "PROFILES",
    "GithubApp",
    "browser",
    "desktop",
    "external_apps",
    "i386_packages",
    "needs_i386",
    "packages_for",
    "profile",
]


@dataclass(frozen=True)
class Choice:
    key: str
    label: str
    description: str
    packages: tuple[str, ...] = ()
    display_manager: str | None = None


@dataclass(frozen=True)
class GithubApp:
    key: str
    name: str
    repo: str
    profiles: frozenset[str]
    arch_tokens: tuple[str, ...] = ("amd64", "x86_64")


BROWSERS: tuple[Choice, ...] = (
    Choice(
        "falkon",
        "Falkon (Leve/Qt)",
        "Navegador Qt leve, rápido e com baixo consumo de memória. Ideal para máquinas modestas.",
        ("falkon",),
    ),
    Choice(
        "firefox",
        "Firefox ESR",
        "Navegador estável de longa duração, compatível com extensões e amplamente suportado.",
        ("firefox-esr",),
    ),
    Choice(
        "both",
        "Ambos",
        "Instala o Falkon e o Firefox ESR; você escolhe qual usar em cada momento.",
        ("falkon", "firefox-esr"),
    ),
)

DESKTOPS: tuple[Choice, ...] = (
    Choice(
        "kde",
        "KDE Plasma (Minimalista - Recomendado)",
        "Plasma 6 com aparência escura do Ômega, leve por padrão e altamente configurável.",
        (
            "plasma-desktop",
            "sddm",
            "konsole",
            "dolphin",
            "kate",
            "ark",
            "plasma-nm",
            "plasma-pa",
            "kde-config-screenlocker",
            "powerdevil",
            "kscreen",
            "breeze",
            "breeze-gtk-theme",
            "systemsettings",
            "kde-cli-tools",
            "xdg-desktop-portal-kde",
            "qt6-wayland",
        ),
        "sddm",
    ),
    Choice(
        "xfce",
        "XFCE (Leve)",
        "Ambiente clássico e econômico, ótimo para hardware antigo e uso geral.",
        (
            "xfce4",
            "lightdm",
            "lightdm-gtk-greeter",
            "xfce4-terminal",
            "thunar",
            "thunar-archive-plugin",
            "xfce4-pulseaudio-plugin",
            "network-manager-gnome",
        ),
        "lightdm",
    ),
    Choice(
        "gnome",
        "GNOME",
        "Ambiente moderno e polido, com foco em simplicidade e acessibilidade.",
        (
            "gnome-core",
            "gdm3",
            "gnome-terminal",
            "nautilus",
            "gnome-tweaks",
            "network-manager-gnome",
        ),
        "gdm3",
    ),
    Choice(
        "sway",
        "Sway (Wayland Tiling)",
        "Compositor Wayland em mosaico, leve e controlado por teclado.",
        (
            "sway",
            "swaybg",
            "swayidle",
            "swaylock",
            "foot",
            "waybar",
            "wofi",
            "grim",
            "slurp",
            "wl-clipboard",
            "xdg-desktop-portal-wlr",
            "xwayland",
            "network-manager-gnome",
        ),
        None,
    ),
    Choice(
        "none",
        "Nenhuma (Apenas Terminal)",
        "Sem ambiente gráfico: ideal para servidores, VMs e estações enxutas.",
        (),
        None,
    ),
)

PROFILES: tuple[Choice, ...] = (
    Choice(
        "default",
        "Padrão",
        "Ambiente gráfico + navegador, VLC, suíte office, Flatpak com Flathub e o ecossistema Ômega.",
        ("vlc", "libreoffice-writer", "libreoffice-calc", "libreoffice-impress", "flatpak"),
    ),
    Choice(
        "gamer",
        "Gamer",
        "Ambiente gráfico enxuto (sem office), drivers Vulkan/Mesa, Steam, Heroic Games Launcher, "
        "Linux Toys e GameMode.",
        (
            "steam-installer",
            "steam-devices",
            "gamemode",
            "mesa-vulkan-drivers",
            "mesa-utils",
            "vulkan-tools",
            "libgl1-mesa-dri",
        ),
    ),
    Choice(
        "windows",
        "Windows User (Migração)",
        "KDE com layout familiar ao Windows, Wine + Winetricks, Steam pronto para Proton, "
        "suíte office compatível e Linux Toys.",
        (
            "wine",
            "winetricks",
            "steam-installer",
            "steam-devices",
            "libreoffice-writer",
            "libreoffice-calc",
            "libreoffice-impress",
            "fonts-liberation",
            "fonts-crosextra-carlito",
            "fonts-crosextra-caladea",
            "cabextract",
            "p7zip-full",
            "unzip",
            "ntfs-3g",
            "exfatprogs",
        ),
    ),
    Choice(
        "full",
        "Full",
        "Tudo do Padrão, do Gamer e do Windows User combinado em um único sistema.",
        (),
    ),
)

GITHUB_APPS: tuple[GithubApp, ...] = (
    GithubApp(
        key="heroic",
        name="Heroic Games Launcher",
        repo="Heroic-Games-Launcher/HeroicGamesLauncher",
        profiles=frozenset({"gamer", "full"}),
    ),
    GithubApp(
        key="linuxtoys",
        name="Linux Toys",
        repo="psygreg/linuxtoys",
        profiles=frozenset({"gamer", "windows", "full"}),
    ),
)

# Pacotes comuns a qualquer perfil (ferramentas de sistema e de terminal).
BASE_PACKAGES: tuple[str, ...] = (
    "sudo",
    "locales",
    "tzdata",
    "console-setup",
    "keyboard-configuration",
    "kbd",
    "network-manager",
    "wpasupplicant",
    "wireless-regdb",
    "systemd-timesyncd",
    "rfkill",
    "rsync",
    "wget",
    "curl",
    "ca-certificates",
    "gnupg",
    "xz-utils",
    "zstd",
    "file",
    "less",
    "nano",
    "vim-tiny",
    "bash-completion",
    "htop",
    "man-db",
    "manpages",
    "pciutils",
    "usbutils",
    "dmidecode",
    "os-prober",
    "efibootmgr",
    "dosfstools",
    "e2fsprogs",
    "parted",
    "python3",
    "fonts-dejavu",
    "fonts-noto-core",
    "fonts-liberation",
    "xdg-utils",
)

# Áudio moderno (PipeWire) para os ambientes gráficos.
AUDIO_PACKAGES: tuple[str, ...] = (
    "pipewire",
    "pipewire-pulse",
    "wireplumber",
    "alsa-utils",
)


def _find(choices: tuple[Choice, ...], key: str) -> Choice:
    for choice in choices:
        if choice.key == key:
            return choice
    raise KeyError(key)


def browser(key: str) -> Choice:
    return _find(BROWSERS, key)


def desktop(key: str) -> Choice:
    return _find(DESKTOPS, key)


def profile(key: str) -> Choice:
    return _find(PROFILES, key)


def _dedupe(packages) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for package in packages:
        if package and package not in seen:
            seen.add(package)
            result.append(package)
    return result


def needs_i386(profile_key: str) -> bool:
    """Steam e Wine precisam da arquitetura i386 (habilitada antes do apt update)."""
    return profile_key in ("gamer", "windows", "full")


def i386_packages(profile_key: str) -> list[str]:
    """Pacotes i386 explícitos para os perfis que usam Steam/Wine."""
    packages: list[str] = []
    if profile_key in ("gamer", "full"):
        packages += [
            "mesa-vulkan-drivers:i386",
            "libgl1-mesa-dri:i386",
            "libglx-mesa0:i386",
        ]
    if profile_key in ("windows", "full"):
        packages += ["wine32:i386"]
    return packages


def packages_for(profile_key: str, desktop_key: str, browser_key: str) -> list[str]:
    """Lista final e ordenada de pacotes do sistema instalado."""
    if profile_key == "full":
        profile_packages = (
            profile("default").packages
            + profile("gamer").packages
            + profile("windows").packages
        )
    else:
        profile_packages = profile(profile_key).packages

    desktop_choice = desktop(desktop_key)
    packages: list[str] = list(BASE_PACKAGES)
    packages += list(desktop_choice.packages)
    if desktop_key != "none":
        packages += list(AUDIO_PACKAGES)
        # Ômega Welcome é uma aplicação PyQt5.
        packages.append("python3-pyqt5")
    packages += list(browser(browser_key).packages)
    packages += list(profile_packages)
    packages += i386_packages(profile_key)
    return _dedupe(packages)


def external_apps(profile_key: str) -> list[GithubApp]:
    """Aplicativos baixados das releases do GitHub para o perfil escolhido."""
    return [app for app in GITHUB_APPS if profile_key in app.profiles]
