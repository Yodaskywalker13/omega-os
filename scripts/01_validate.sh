#!/usr/bin/env bash
# Valida a sintaxe de tudo o que entra na ISO antes do build.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "== Python: compilando módulos e launchers =="
mapfile -t PY_FILES < <(
  find config/includes.chroot/usr/lib/omega-installer -name '*.py' -print
  printf '%s\n' \
    config/includes.chroot/usr/local/bin/omega-installer \
    config/includes.chroot/usr/local/bin/omega-launcher
)
python3 -m py_compile "${PY_FILES[@]}"
echo "   ${#PY_FILES[@]} arquivos Python OK"

echo "== Shell: bash -n e sh -n =="
sh -n auto/config
for file in config/hooks/live/*.hook.chroot config/hooks/live/*.hook.binary; do
  [ -e "$file" ] || continue
  sh -n "$file"
  echo "   $file"
done
sh -n config/includes.chroot/usr/local/bin/omega-windows-layout
for file in scripts/*.sh; do
  bash -n "$file"
  echo "   $file"
done

echo "== Testes do instalador =="
python3 -m unittest discover -s tests -q

echo "== Limpando caches de compilação =="
find config/includes.chroot -type d -name '__pycache__' -prune -exec rm -rf {} +
find config/includes.chroot -name '*.pyc' -delete

echo "Validação concluída com sucesso."
