"""Descoberta e download de aplicativos publicados no GitHub Releases.

Usado para o Heroic Games Launcher e o Linux Toys: consulta a API pública,
ignora rascunhos/pré-releases e baixa o primeiro ``.deb`` amd64 estável.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

__all__ = ["ReleaseAsset", "ReleaseError", "download", "latest_stable_deb"]


class ReleaseError(RuntimeError):
    """Falha ao consultar ou baixar uma release do GitHub."""


@dataclass(frozen=True)
class ReleaseAsset:
    repo: str
    tag: str
    name: str
    url: str
    size: int
    sha256: str | None = None


_USER_AGENT = "omega-installer/1.0 (+https://github.com/Yodaskywalker13/omega-os)"


def _api_get(url: str) -> object:
    headers = {
        "User-Agent": _USER_AGENT,
        "Accept": "application/vnd.github+json",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise ReleaseError(
                "A API do GitHub recusou a consulta (limite de requisições). "
                "Tente novamente em alguns minutos."
            ) from exc
        raise ReleaseError(f"Falha ao consultar {url}: HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ReleaseError(f"Sem conexão com o GitHub: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ReleaseError("Resposta inválida da API do GitHub.") from exc


def _is_arch_ok(name: str, arch_tokens: tuple[str, ...]) -> bool:
    lowered = name.lower()
    if not lowered.endswith(".deb"):
        return False
    if any(blocked in lowered for blocked in ("arm64", "aarch64", "armhf", "i386")):
        return False
    return any(token in lowered for token in arch_tokens)


def latest_stable_deb(
    repo: str,
    arch_tokens: tuple[str, ...] = ("amd64", "x86_64"),
) -> ReleaseAsset:
    """Retorna o ``.deb`` amd64 da release estável mais recente de ``repo``.

    Pré-releases (por exemplo ``v3.0.0-beta``) e rascunhos são ignorados.
    """
    releases = _api_get(f"https://api.github.com/repos/{repo}/releases?per_page=30")
    if not isinstance(releases, list):
        raise ReleaseError(f"Resposta inesperada da API para {repo}.")
    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        tag = str(release.get("tag_name") or "")
        for asset in release.get("assets") or []:
            name = str(asset.get("name") or "")
            if not _is_arch_ok(name, arch_tokens):
                continue
            digest = str(asset.get("digest") or "")
            sha256 = digest.split(":", 1)[1] if digest.startswith("sha256:") else None
            return ReleaseAsset(
                repo=repo,
                tag=tag,
                name=name,
                url=str(asset.get("browser_download_url") or ""),
                size=int(asset.get("size") or 0),
                sha256=sha256,
            )
    raise ReleaseError(
        f"Nenhum .deb amd64 estável encontrado nas releases de {repo}."
    )


def _progress(downloaded: int, total: int) -> None:
    if not sys.stdout.isatty():
        return
    total = total or 1
    percent = min(100, downloaded * 100 // total)
    bar_total = 28
    filled = percent * bar_total // 100
    bar = "█" * filled + "░" * (bar_total - filled)
    mib = downloaded / (1024 * 1024)
    total_mib = total / (1024 * 1024)
    sys.stdout.write(f"\r    {bar} {percent:3d}%  {mib:6.1f}/{total_mib:.1f} MiB")
    sys.stdout.flush()


def download(asset: ReleaseAsset, destination: str | Path) -> Path:
    """Baixa ``asset`` para ``destination`` validando o SHA-256 quando disponível."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(asset.url, headers={"User-Agent": _USER_AGENT})
    digest = hashlib.sha256()
    downloaded = 0
    fd, temporary = tempfile.mkstemp(prefix=destination.name + ".", dir=str(destination.parent))
    try:
        with os.fdopen(fd, "wb") as handle, urllib.request.urlopen(request, timeout=60) as response:
            total = int(response.headers.get("Content-Length") or asset.size or 0)
            while True:
                chunk = response.read(1024 * 256)
                if not chunk:
                    break
                handle.write(chunk)
                digest.update(chunk)
                downloaded += len(chunk)
                _progress(downloaded, total)
            if total and downloaded != total:
                raise ReleaseError(
                    f"Download incompleto de {asset.name}: {downloaded} de {total} bytes."
                )
        if asset.sha256 and digest.hexdigest() != asset.sha256:
            raise ReleaseError(
                f"SHA-256 não confere para {asset.name} "
                f"(esperado {asset.sha256}, obtido {digest.hexdigest()})."
            )
        os.replace(temporary, destination)
        if sys.stdout.isatty():
            sys.stdout.write("\n")
        return destination
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise ReleaseError(f"Falha ao baixar {asset.name}: {exc}") from exc
