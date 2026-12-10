"""Fluxo interativo do instalador do Ômega OS."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

from . import __version__, install, partitioning, profiles, system, ui

__all__ = ["main"]


def _arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="omega-installer",
        description="Instalador em modo texto do Ômega OS (Debian 13 Trixie).",
    )
    parser.add_argument("--version", action="version", version=f"omega-installer {__version__}")
    return parser.parse_args(argv)


def _require_root() -> None:
    if os.geteuid() != 0:
        ui.error("O instalador precisa ser executado como root (sudo omega-installer).")
        raise SystemExit(1)


# ---------------------------------------------------------------------------
# Etapas
# ---------------------------------------------------------------------------
def _choose_mode() -> str:
    while True:
        mode = ui.menu(
            "Etapa 1/4 · Modo de instalação",
            [
                (
                    "offline",
                    "Offline",
                    "Instala apenas a base mínima do Debian 13: kernel, systemd, "
                    "NetworkManager, firmwares essenciais e ferramentas de terminal.",
                ),
                (
                    "online",
                    "Online",
                    "Valida a conexão e libera a escolha de navegador, ambiente gráfico "
                    "e perfil (Padrão, Gamer, Windows User ou Full).",
                ),
            ],
            default=2,
        )
        if mode == "offline":
            return "offline"
        if system.internet_available():
            ui.success("Conexão com a internet validada.")
            return "online"
        ui.warn("Sem conexão com a internet.")
        action = ui.menu(
            "Sem conexão",
            [
                ("nmtui", "Abrir nmtui", "Configurar Wi-Fi/Ethernet pelo NetworkManager."),
                ("retry", "Tentar novamente", "Verificar a conexão mais uma vez."),
                ("offline", "Continuar offline", "Instalar apenas a base mínima."),
                ("exit", "Sair", "Cancelar o instalador."),
            ],
            default=1,
        )
        if action == "nmtui":
            system.open_nmtui()
        elif action == "offline":
            return "offline"
        elif action == "exit":
            raise ui.Cancelled("Instalação cancelada pelo usuário.")


def _choose_browser() -> str:
    options = [(choice.key, choice.label, choice.description) for choice in profiles.BROWSERS]
    return str(ui.menu("Etapa 2/4 · Navegador", options, default=1))


def _choose_desktop() -> str:
    options = [(choice.key, choice.label, choice.description) for choice in profiles.DESKTOPS]
    return str(ui.menu("Etapa 2/4 · Ambiente gráfico", options, default=1))


def _choose_profile(desktop: str) -> tuple[str, str]:
    options = [(choice.key, choice.label, choice.description) for choice in profiles.PROFILES]
    profile = str(ui.menu("Etapa 3/4 · Perfil de instalação", options, default=1))
    if profile == "windows" and desktop != "kde":
        ui.warn(
            "O perfil Windows User foi feito para o KDE Plasma: barra inferior, "
            "menu iniciar à esquerda, duplo clique e tema escuro."
        )
        if ui.confirm("Usar o KDE Plasma com esse perfil?", default=True):
            desktop = "kde"
        else:
            ui.warn("O layout estilo Windows não será aplicado neste ambiente.")
    return profile, desktop


def _live_disk_name() -> str | None:
    """Descobre o disco que contém a mídia live, para nunca apagá-lo."""
    try:
        source = system.output(["findmnt", "-n", "-o", "SOURCE", "/run/live/medium"])
    except system.CommandError:
        return None
    if not source.startswith("/dev/"):
        return None
    try:
        parent = system.output(["lsblk", "-n", "-o", "PKNAME", source]).splitlines()
    except system.CommandError:
        parent = []
    if parent and parent[0].strip():
        return parent[0].strip()
    # Fallback: deriva o disco a partir do nome da partição (sda1, nvme0n1p1...).
    match = re.match(r"(nvme\d+n\d+|mmcblk\d+|sd[a-z]+|vd[a-z]+|hd[a-z]+)", Path(source).name)
    return match.group(1) if match else None


def _choose_disk() -> system.Disk:
    disks = system.list_disks()
    if not disks:
        raise RuntimeError("Nenhum disco físico encontrado.")
    live_disk = _live_disk_name()
    usable = []
    for disk in disks:
        if live_disk and disk.name == live_disk:
            ui.warn(f"{disk.device} contém a mídia live e foi ignorado.")
            continue
        usable.append(disk)
    if not usable:
        raise RuntimeError("Nenhum disco disponível para instalação (além da mídia live).")
    options = [
        (
            disk,
            disk.label,
            "removível" if disk.removable else f"transporte {disk.transport or 'desconhecido'}",
        )
        for disk in usable
    ]
    return ui.menu("Etapa 4/4 · Disco de instalação", options, default=1)


def _partition(disk: system.Disk) -> partitioning.PartitionPlan:
    uefi = system.is_uefi()
    method = ui.menu(
        "Particionamento",
        [
            (
                "auto",
                "Automático (recomendado)",
                f"Detecta {'UEFI/GPT' if uefi else 'BIOS/MBR'} e cria automaticamente "
                "as partições necessárias (EFI quando aplicável, swap e raiz ext4).",
            ),
            (
                "manual",
                "Manual (cfdisk)",
                "Abre o cfdisk para você criar as partições e depois pergunta qual usar.",
            ),
        ],
        default=1,
    )
    if method == "auto":
        if disk.size_bytes < 8 * 1024**3:
            raise RuntimeError(
                f"Disco muito pequeno ({disk.size}). Use pelo menos 8 GiB para o Ômega OS."
            )
        if disk.size_bytes < 16 * 1024**3:
            ui.warn("Disco pequeno: o perfil escolhido pode não caber com folga.")
        partitions = system.disk_partitions(disk.device)
        if partitions:
            ui.warn(f"{disk.device} já contém partições/dados:")
            for partition in partitions:
                ui.info(f"  /dev/{partition.get('name')} · {partition.get('size')} · {partition.get('fstype') or 'sem sistema de arquivos'}")
            answer = ui.text(f"Digite APAGAR para destruir TODOS os dados de {disk.device}")
            if answer != "APAGAR":
                raise ui.Cancelled("Particionamento cancelado.")
        if not ui.confirm(f"Confirma apagar {disk.device} ({disk.size})?", default=False):
            raise ui.Cancelled("Particionamento cancelado.")
        return partitioning.auto_partition(disk, uefi)
    return partitioning.manual_partition(disk, uefi)


def _user_data() -> dict[str, str]:
    ui.section("Usuário e configurações regionais")
    while True:
        username = ui.text("Nome de usuário", default="omega")
        if ui.validate_username(username):
            break
        ui.error("Use letras minúsculas, números, '_' ou '-' (começando por letra).")
    fullname = ui.text("Nome completo", default="", required=False)
    hostname = ui.text("Nome da máquina", default="omega")
    timezone = ui.text("Fuso horário", default="America/Sao_Paulo")
    locale = ui.text("Locale", default="pt_BR.UTF-8")
    keymap = ui.text("Layout do teclado", default="br")
    password = ui.password("Senha do usuário")
    root_password = ""
    if ui.confirm("Definir também uma senha de root?", default=False):
        root_password = ui.password("Senha de root")
    return {
        "username": username,
        "fullname": fullname,
        "hostname": hostname,
        "timezone": timezone,
        "locale": locale,
        "keymap": keymap,
        "password": password,
        "root_password": root_password,
    }


def _summary(config: install.InstallConfig) -> None:
    rows = [
        ("Modo", "Offline (base mínima)" if not config.online else "Online"),
        ("Perfil", config.profile),
        ("Ambiente", "Nenhum (terminal)" if config.desktop == "none" else profiles.desktop(config.desktop).label),
        ("Navegador", "Nenhum" if config.browser == "none" else profiles.browser(config.browser).label),
        ("Usuário", f"{config.username} ({config.fullname or 'sem nome completo'})"),
        ("Máquina", config.hostname),
        ("Fuso/locale", f"{config.timezone} · {config.locale} · teclado {config.keymap}"),
    ]
    if config.plan:
        rows += partitioning.disk_summary(config.plan)
    ui.summary(rows)


# ---------------------------------------------------------------------------
# Entrada principal
# ---------------------------------------------------------------------------
def _run() -> int:
    ui.banner()
    _require_root()

    mode = _choose_mode()
    browser = "none"
    desktop = "none"
    profile = "base"
    if mode == "online":
        browser = _choose_browser()
        desktop = _choose_desktop()
        profile, desktop = _choose_profile(desktop)

    disk = _choose_disk()
    plan = _partition(disk)
    data = _user_data()

    config = install.InstallConfig(
        mode=mode,
        browser=browser,
        desktop=desktop,
        profile=profile,
        disk=disk,
        plan=plan,
        **data,
    )
    _summary(config)
    if not ui.confirm("Iniciar a instalação? O disco será gravado.", default=False):
        ui.warn("Instalação cancelada.")
        return 1
    typed = ui.text("Digite INSTALAR para confirmar", default="")
    if typed != "INSTALAR":
        ui.warn("Confirmação inválida. Instalação cancelada.")
        return 1

    ui.clear()
    ui.banner()
    try:
        install.install(config)
    except system.CommandError as exc:
        ui.error(str(exc))
        ui.info(f"Log completo: {system.log_path()}")
        ui.pause()
        return 1
    except Exception as exc:  # noqa: BLE001 - o instalador precisa mostrar qualquer falha
        ui.error(f"Falha inesperada: {exc}")
        ui.info(f"Log completo: {system.log_path()}")
        ui.pause()
        return 1

    ui.success("Instalação concluída com sucesso!")
    ui.info("Remova a mídia live e reinicie para entrar no Ômega OS.")
    if ui.confirm("Reiniciar agora?", default=True):
        subprocess.call(["reboot"])
    return 0


def main(argv: list[str] | None = None) -> int:
    _arguments(sys.argv[1:] if argv is None else argv)
    try:
        return _run()
    except ui.Cancelled as exc:
        print()
        ui.warn(str(exc))
        return 130
    except KeyboardInterrupt:
        print()
        ui.warn("Instalação interrompida.")
        return 130
