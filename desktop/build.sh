#!/usr/bin/env bash
# Construit le logiciel de bureau : dist/DocPME.app (macOS) ou dist/DocPME/ (Linux).
set -euo pipefail
cd "$(dirname "$0")/.."

echo "→ Interface"
(cd frontend && npm ci --no-audit --no-fund ${NPM_CACHE:+--cache "$NPM_CACHE"} && npm run build)

echo "→ Environnement Python"
PY=desktop/.venv/bin/python
if [ ! -x "$PY" ]; then
  if command -v uv >/dev/null; then uv venv -q --python 3.12 desktop/.venv; else python3.12 -m venv desktop/.venv; fi
fi
if command -v uv >/dev/null; then
  uv pip install -q --python "$PY" -r desktop/requirements.txt
else
  "$PY" -m pip install -q -r desktop/requirements.txt
fi

if [ "$(uname)" = "Darwin" ]; then
  echo "→ Icône"
  ICONSET=$(mktemp -d)/DocPME.iconset
  mkdir -p "$ICONSET"
  for s in 16 32 64 128 256 512; do
    sips -z $s $s desktop/assets/icon.png --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
    sips -z $((s*2)) $((s*2)) desktop/assets/icon.png --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$ICONSET" -o desktop/assets/DocPME.icns
fi

echo "→ Empaquetage"
"$PY" -m PyInstaller --noconfirm --clean --distpath dist --workpath build desktop/DocPME.spec

if [ "$(uname)" = "Darwin" ]; then
  echo "✓ dist/DocPME.app"
else
  echo "✓ dist/DocPME/DocPME"
fi
