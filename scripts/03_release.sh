#!/usr/bin/env bash
# Publica o código no GitHub e cria/anexa a ISO em uma Release.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VERSION="$(tr -d '[:space:]' < VERSION)"
TAG="v${VERSION}"
ISO="iso_out/omega-os-amd64-${VERSION}.iso"
CHECKSUM="${ISO}.sha256"

if [ ! -f "$ISO" ] || [ ! -f "$CHECKSUM" ]; then
  echo "erro: ISO/checksum não encontrados. Rode scripts/02_prepare.sh primeiro." >&2
  exit 1
fi

echo "== Publicando o código (publicar .) =="
printf 'p\nRefatoração: instalador TUI e ISO enxuta %s\n' "$TAG" | publicar .

echo "== Criando a tag $TAG =="
if ! git rev-parse "$TAG" >/dev/null 2>&1; then
  git tag -a "$TAG" -m "Ômega OS $TAG"
fi
git push origin "$TAG"

echo "== Publicando a Release =="
NOTES="ISO enxuta com instalador TUI (modos Offline e Online: Padrão, Gamer, Windows User e Full)."
if gh release view "$TAG" >/dev/null 2>&1; then
  gh release upload "$TAG" "$ISO" "$CHECKSUM" --clobber
else
  gh release create "$TAG" "$ISO" "$CHECKSUM" \
    --title "Ômega OS $TAG" \
    --notes "$NOTES"
fi
