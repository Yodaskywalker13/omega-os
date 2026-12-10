"""Interface de texto (TUI) do instalador do Ômega OS.

Sem dependências externas: usa apenas a biblioteca padrão do Python 3 para
desenhar menus numerados, avisos e formulários no terminal do sistema live.
"""

from __future__ import annotations

import getpass
import os
import re
import shutil
import sys

__all__ = [
    "Cancelled",
    "banner",
    "clear",
    "confirm",
    "error",
    "info",
    "menu",
    "password",
    "pause",
    "section",
    "success",
    "summary",
    "text",
    "warn",
]


class Cancelled(Exception):
    """Levantada quando o usuário cancela a instalação (Ctrl+C ou opção 0)."""


# ---------------------------------------------------------------------------
# Cores ANSI (desabilitadas quando a saída não é um terminal)
# ---------------------------------------------------------------------------
class Colors:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[97m"


def _color_enabled() -> bool:
    return (
        sys.stdout.isatty()
        and os.environ.get("TERM", "") not in ("", "dumb")
        and "NO_COLOR" not in os.environ
    )


_COLOR = _color_enabled()


def _paint(text: str, color: str) -> str:
    if not _COLOR:
        return text
    return f"{color}{text}{Colors.RESET}"


def _width() -> int:
    return shutil.get_terminal_size((80, 24)).columns


def clear() -> None:
    """Limpa a tela quando o terminal permite."""
    if sys.stdout.isatty():
        sys.stdout.write("\033[2J\033[H")
        sys.stdout.flush()


def banner() -> None:
    art = r"""
   ____                 _      ___  ____
  / __ \               | |    / _ \/ ___|
 | |  | |_ __ ___   __ _| |__ | | | \___ \
 | |  | | '_ ` _ \ / _` | '_ \| | | |___) |
 | |__| | | | | | | (_| | |_) | |_| / __/
  \____/|_| |_| |_|\__,_|_.__/ \___/|_|
"""
    clear()
    print(_paint(art.rstrip("\n"), Colors.CYAN))
    print(_paint("   Instalador do Ômega OS · Debian 13 (Trixie)", Colors.BOLD))
    print(_paint("   " + "─" * min(62, _width() - 3), Colors.DIM))
    print()


def section(title: str) -> None:
    print()
    print(_paint(f"══ {title} ", Colors.CYAN) + _paint("═" * max(0, min(60, _width() - len(title) - 5)), Colors.DIM))
    print()


def info(message: str) -> None:
    print(f"  {_paint('•', Colors.BLUE)} {message}")


def success(message: str) -> None:
    print(f"  {_paint('✔', Colors.GREEN)} {message}")


def warn(message: str) -> None:
    print(f"  {_paint('!', Colors.YELLOW)} {_paint(message, Colors.YELLOW)}")


def error(message: str) -> None:
    print(f"  {_paint('✘', Colors.RED)} {_paint(message, Colors.RED)}")


def _read(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:
        raise Cancelled("Entrada encerrada pelo usuário.") from None
    except KeyboardInterrupt:
        raise Cancelled("Instalação cancelada pelo usuário.") from None


def text(prompt: str, default: str | None = None, *, required: bool = True) -> str:
    """Pergunta um texto, aceitando um valor padrão entre colchetes."""
    suffix = f" [{default}]" if default else ""
    while True:
        answer = _read(f"  {_paint('?', Colors.CYAN)} {prompt}{suffix}: ").strip()
        if answer:
            return answer
        if default is not None:
            return default
        if not required:
            return ""
        error("Este campo é obrigatório.")


def password(prompt: str = "Senha", *, confirm: bool = True) -> str:
    """Pergunta uma senha (sem eco) e, opcionalmente, pede confirmação."""
    while True:
        try:
            first = getpass.getpass(f"  {prompt}: ")
            if len(first) < 4:
                error("Use pelo menos 4 caracteres.")
                continue
            if not confirm:
                return first
            second = getpass.getpass(f"  Confirme a {prompt.lower()}: ")
        except (EOFError, KeyboardInterrupt):
            raise Cancelled("Instalação cancelada pelo usuário.") from None
        if first != second:
            error("As senhas não conferem. Tente novamente.")
            continue
        return first


def confirm(prompt: str, default: bool = True) -> bool:
    hint = "S/n" if default else "s/N"
    answer = _read(f"  {_paint('?', Colors.CYAN)} {prompt} [{hint}]: ").strip().lower()
    if not answer:
        return default
    return answer in ("s", "sim", "y", "yes", "1")


def menu(
    title: str,
    options: list[tuple[object, str, str]],
    *,
    default: int = 1,
    cancel: bool = True,
    cancel_label: str = "Cancelar",
) -> object:
    """Mostra um menu numerado e devolve o valor da opção escolhida.

    `options` é uma lista de tuplas ``(valor, rótulo, descrição)``.
    """
    section(title)
    for index, (_value, label, description) in enumerate(options, start=1):
        marker = _paint(" (recomendado)", Colors.GREEN) if index == default else ""
        print(f"  {_paint(str(index), Colors.BOLD)}) {label}{marker}")
        if description:
            for line in _wrap(description, indent=6):
                print(_paint(line, Colors.DIM))
        print()
    if cancel:
        print(f"  {_paint('0', Colors.BOLD)}) {cancel_label}")
        print()

    while True:
        raw = _read(
            f"  Escolha [{default}]: "
        ).strip()
        if not raw:
            return options[default - 1][0]
        if cancel and raw == "0":
            raise Cancelled("Instalação cancelada pelo usuário.")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        error("Opção inválida.")


def _wrap(text_value: str, indent: int = 4) -> list[str]:
    width = max(20, _width() - indent - 2)
    words = text_value.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) > width and current:
            lines.append(" " * indent + current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(" " * indent + current)
    return lines


def summary(rows: list[tuple[str, str]]) -> None:
    section("Resumo da instalação")
    width = max((len(key) for key, _ in rows), default=0)
    for key, value in rows:
        print(f"  {_paint(key.ljust(width), Colors.BOLD)}  {value}")
    print()


def pause(message: str = "Pressione Enter para continuar...") -> None:
    try:
        input(f"  {_paint(message, Colors.DIM)}")
    except (EOFError, KeyboardInterrupt):
        pass


def validate_username(value: str) -> bool:
    return bool(re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", value))


def validate_hostname(value: str) -> bool:
    return bool(re.fullmatch(r"[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", value))
