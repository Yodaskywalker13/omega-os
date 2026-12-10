#!/usr/bin/env bash
# Gera a ISO enxuta do Ômega OS com live-build e valida o tamanho final.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VERSION="$(tr -d '[:space:]' < VERSION)"
ISO_NAME="omega-os-amd64-${VERSION}.iso"
MAX_BYTES=$((2 * 1024 * 1024 * 1024))   # limite do GitHub Releases
TARGET_BYTES=$((800 * 1024 * 1024))     # meta da ISO enxuta

"$ROOT/scripts/01_validate.sh"

if [ "$(id -u)" -ne 0 ]; then
  echo "erro: o live-build precisa de root. Rode com sudo ou dentro de um container." >&2
  exit 1
fi

for tool in lb debootstrap xorriso mksquashfs python3; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "erro: '$tool' não encontrado. Instale live-build, debootstrap, xorriso e squashfs-tools." >&2
    exit 1
  fi
done

echo "== Limpando a árvore de build anterior =="
lb clean --all

echo "== Configurando o live-build =="
lb config

echo "== Construindo a ISO (isso pode demorar) =="
lb build

SOURCE_ISO=""
for candidate in live-image-amd64.hybrid.iso binary.hybrid.iso live-image-amd64.iso; do
  if [ -f "$candidate" ]; then
    SOURCE_ISO="$candidate"
    break
  fi
done
if [ -z "$SOURCE_ISO" ]; then
  echo "erro: a ISO não foi encontrada após o build." >&2
  exit 1
fi

mkdir -p iso_out
mv -f "$SOURCE_ISO" "iso_out/${ISO_NAME}"
(
  cd iso_out
  sha256sum "${ISO_NAME}" > "${ISO_NAME}.sha256"
)

SIZE_BYTES="$(stat -c %s "iso_out/${ISO_NAME}")"
SIZE_HUMAN="$(du -h "iso_out/${ISO_NAME}" | cut -f1)"

echo
echo "ISO gerada: iso_out/${ISO_NAME} (${SIZE_HUMAN})"
echo "Checksum:  iso_out/${ISO_NAME}.sha256"
if [ "$SIZE_BYTES" -ge "$MAX_BYTES" ]; then
  echo "erro: a ISO excede o limite de 2 GB do GitHub Releases." >&2
  exit 1
fi
if [ "$SIZE_BYTES" -ge "$TARGET_BYTES" ]; then
  echo "aviso: a ISO passou da meta de 800 MB (mas cabe no limite de 2 GB)." >&2
else
  echo "Tamanho dentro da meta de 800 MB."
fi
