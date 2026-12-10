"""Acesso ao sistema: comandos, disco, rede e chroot.

Tudo o que o instalador precisa do sistema operacional passa por aqui, o que
mantém os módulos de interface e de perfis livres de detalhes de implementação.
"""

from __future__ import annotations

import email.utils
import json
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "CommandError",
    "Disk",
    "chroot",
    "detect_mirror",
    "disk_partitions",
    "human_size",
    "internet_available",
    "is_uefi",
    "list_disks",
    "log",
    "mount_chroot",
    "open_nmtui",
    "output",
    "run",
    "sync_clock",
    "umount_chroot",
]


class CommandError(RuntimeError):
    """Um comando externo terminou com código de saída diferente de zero."""

    def __init__(self, command: list[str], returncode: int, stderr: str = ""):
        self.command = command
        self.returncode = returncode
        self.stderr = stderr
        super().__init__(
            f"Comando falhou ({returncode}): {' '.join(command)}"
            + (f"\n{stderr.strip()}" if stderr.strip() else "")
        )


_LOG_PATH: Path | None = None


def log_path() -> Path:
    global _LOG_PATH
    if _LOG_PATH is None:
        base = Path("/var/log") if os.geteuid() == 0 and Path("/var/log").is_dir() else Path("/tmp")
        _LOG_PATH = base / "omega-installer.log"
    return _LOG_PATH


def log(message: str) -> None:
    """Grava uma linha no log da instalação (e ecoa no terminal se for verboso)."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        with log_path().open("a", encoding="utf-8") as handle:
            handle.write(f"[{stamp}] {message}\n")
    except OSError:
        pass


def run(
    command: list[str] | str,
    *,
    check: bool = True,
    capture: bool = False,
    cwd: str | Path | None = None,
    env: dict[str, str] | None = None,
    stdin_text: str | None = None,
) -> subprocess.CompletedProcess:
    """Executa um comando registrando-o no log.

    Por padrão o código de saída é validado e uma ``CommandError`` é levantada.
    """
    if isinstance(command, str):
        shell_command = command
        display = command
        args: list[str] | str = command
        shell = True
    else:
        shell_command = " ".join(command)
        display = shell_command
        args = command
        shell = False
    log(f"$ {shell_command}")
    try:
        result = subprocess.run(
            args,
            shell=shell,
            cwd=str(cwd) if cwd else None,
            env={**os.environ, **(env or {})},
            capture_output=capture,
            text=True,
            input=stdin_text,
            check=False,
        )
    except FileNotFoundError as exc:
        raise CommandError([display], 127, str(exc)) from exc
    if result.stdout:
        log(result.stdout.rstrip())
    if result.stderr:
        log(result.stderr.rstrip())
    if check and result.returncode != 0:
        raise CommandError([display], result.returncode, result.stderr or "")
    return result


def output(command: list[str], *, check: bool = True) -> str:
    """Executa um comando e devolve sua saída padrão (sem espaços nas pontas)."""
    return run(command, check=check, capture=True).stdout.strip()


def chroot(target: str | Path, command: list[str] | str, **kwargs) -> subprocess.CompletedProcess:
    """Executa um comando dentro do sistema instalado em ``target``."""
    if isinstance(command, str):
        inner = ["/bin/bash", "-lc", command]
    else:
        inner = command
    return run(["chroot", str(target)] + inner, **kwargs)


def mount_chroot(target: str | Path) -> None:
    """Monta os sistemas de arquivos pseudo-físicos necessários no chroot.

    Usa bind mounts de /dev e /sys (inclusive efivarfs, necessário ao GRUB em
    UEFI), proc próprio e um /run temporário.
    """
    target = str(target)

    def bind(source: str, destination: str) -> None:
        Path(destination).mkdir(parents=True, exist_ok=True)
        if os.path.ismount(destination):
            return
        run(["mount", "--rbind", source, destination], check=False)
        run(["mount", "--make-rslave", destination], check=False)

    proc = f"{target}/proc"
    Path(proc).mkdir(parents=True, exist_ok=True)
    if not os.path.ismount(proc):
        run(["mount", "-t", "proc", "proc", proc], check=False)
    bind("/dev", f"{target}/dev")
    bind("/sys", f"{target}/sys")
    run_dir = f"{target}/run"
    Path(run_dir).mkdir(parents=True, exist_ok=True)
    if not os.path.ismount(run_dir):
        run(["mount", "-t", "tmpfs", "tmpfs", run_dir], check=False)

    # O resolv.conf do sistema live é copiado para o chroot ter DNS durante o
    # apt. O destino pode ser um symlink para /run (por isso é removido antes).
    live_resolv = Path("/etc/resolv.conf")
    if live_resolv.exists():
        try:
            target_resolv = Path(target) / "etc" / "resolv.conf"
            if target_resolv.is_symlink() or target_resolv.exists():
                target_resolv.unlink()
            shutil.copy2(live_resolv, target_resolv)
        except OSError as exc:
            log(f"aviso: não foi possível copiar resolv.conf: {exc}")


def umount_chroot(target: str | Path) -> None:
    """Desmonta o que ``mount_chroot`` montou (ignora erros de desmontagem)."""
    target = str(target)
    for destination in (
        f"{target}/run",
        f"{target}/dev",
        f"{target}/sys",
        f"{target}/proc",
    ):
        if os.path.ismount(destination):
            run(["umount", "-R", "-l", destination], check=False)


# ---------------------------------------------------------------------------
# Rede
# ---------------------------------------------------------------------------
def internet_available(hosts: tuple[tuple[str, int], ...] = (("deb.debian.org", 80), ("github.com", 443))) -> bool:
    """Testa a conectividade com os servidores necessários à instalação online."""
    for host, port in hosts:
        try:
            with socket.create_connection((host, port), timeout=6):
                return True
        except OSError:
            continue
    return False


def open_nmtui() -> None:
    """Abre o NetworkManager TUI para o usuário configurar a conexão."""
    if shutil.which("nmtui") is None:
        raise CommandError(["nmtui"], 127, "nmtui não encontrado (instale network-manager).")
    subprocess.call(["nmtui"])


def detect_mirror() -> str:
    """Espelha o Debian usando a mesma origem configurada no sistema live, se houver."""
    candidates = [Path("/etc/apt/sources.list")]
    candidates += sorted(Path("/etc/apt/sources.list.d").glob("*.list"))
    pattern = re.compile(r"^\s*deb\s+(?:\[[^\]]*\]\s+)?(https?://\S+)\s+\S+", re.MULTILINE)
    for candidate in candidates:
        try:
            content = candidate.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        match = pattern.search(content)
        while match:
            url = match.group(1)
            if url.startswith(("http://", "https://")):
                return url.rstrip("/")
            match = pattern.search(content, match.end())
    return "http://deb.debian.org/debian"


def is_uefi() -> bool:
    return Path("/sys/firmware/efi").exists()


# ---------------------------------------------------------------------------
# Discos
# ---------------------------------------------------------------------------
@dataclass
class Disk:
    name: str
    size: str
    size_bytes: int
    model: str
    transport: str
    removable: bool

    @property
    def device(self) -> str:
        return f"/dev/{self.name}"

    @property
    def label(self) -> str:
        model = self.model.strip() or "Disco"
        return f"{self.device} · {self.size} · {model}"


def human_size(size_bytes: int) -> str:
    value = float(size_bytes)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{size_bytes} B"


def list_disks() -> list[Disk]:
    """Lista discos físicos reais usando ``lsblk -d`` (exclui loop/sr/zram)."""
    raw = output(["lsblk", "-J", "-b", "-d", "-o", "NAME,SIZE,MODEL,TYPE,TRAN,RM"])
    try:
        data = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return []
    disks: list[Disk] = []
    for item in data.get("blockdevices", []):
        name = str(item.get("name", ""))
        kind = str(item.get("type") or "")
        if kind != "disk" or name.startswith(("loop", "sr", "zram", "ram")):
            continue
        try:
            size_bytes = int(item.get("size") or 0)
        except (TypeError, ValueError):
            size_bytes = 0
        if size_bytes <= 0:
            continue
        disks.append(
            Disk(
                name=name,
                size=human_size(size_bytes),
                size_bytes=size_bytes,
                model=str(item.get("model") or "").strip(),
                transport=str(item.get("tran") or "").strip(),
                removable=str(item.get("rm") or "0") in ("1", "true", "True"),
            )
        )
    return disks


def disk_partitions(disk: str) -> list[dict]:
    """Devolve as partições (com fstype/mountpoint) de um disco."""
    device = disk if disk.startswith("/dev/") else f"/dev/{disk}"
    raw = output(["lsblk", "-J", "-o", "NAME,SIZE,FSTYPE,MOUNTPOINT,LABEL,TYPE", device], check=False)
    try:
        data = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return []
    result: list[dict] = []
    for item in data.get("blockdevices", []):
        for child in item.get("children") or []:
            if child.get("type") in ("part", "crypt", "lvm"):
                result.append(child)
    return result


def partition_device(disk: str, number: int) -> str:
    """Nome da partição respeitando discos cujo nome termina em dígito (nvme, mmc)."""
    base = disk.rstrip("/")
    if re.search(r"\d$", base):
        return f"{base}p{number}"
    return f"{base}{number}"


def network_time() -> int | None:
    """Obtém a hora UTC atual pelo cabeçalho HTTP ``Date`` de um servidor Debian."""
    for url in ("http://deb.debian.org/debian/", "http://security.debian.org/debian-security/"):
        request = urllib.request.Request(
            url, method="HEAD", headers={"User-Agent": "omega-installer"}
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                header = response.headers.get("Date")
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            log(f"aviso: não foi possível obter a hora de {url}: {exc}")
            continue
        if not header:
            continue
        parsed = email.utils.parsedate_to_datetime(header)
        if parsed is not None:
            return int(parsed.timestamp())
    return None


def sync_clock() -> bool:
    """Ajusta o relógio do sistema se estiver fora da hora da rede.

    O apt moderno (sqv) recusa assinaturas "not live yet" quando o relógio da
    máquina está atrasado em relação ao repositório Debian.
    """
    remote = network_time()
    if remote is None:
        return False
    drift = remote - int(time.time())
    if abs(drift) <= 120:
        return True
    log(f"Ajustando o relógio do sistema em {drift:+d} segundos (hora da rede).")
    result = run(["date", "-u", "-s", f"@{remote}"], check=False, capture=True)
    if result.returncode != 0:
        return False
    return True
