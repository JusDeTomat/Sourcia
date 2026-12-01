#!/usr/bin/env bash
# Builds the desktop app: dist/Sourcia.app (macOS) or dist/Sourcia/ (Linux).
set -euo pipefail
cd "$(dirname "$0")/.."

echo "→ Interface"
(cd frontend && npm ci --no-audit --no-fund ${NPM_CACHE:+--cache "$NPM_CACHE"} && npm run build)

echo "→ Python environment"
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
  echo "→ Icon"
  ICONSET=$(mktemp -d)/Sourcia.iconset
  mkdir -p "$ICONSET"
  for s in 16 32 64 128 256 512; do
    sips -z $s $s desktop/assets/icon.png --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
    sips -z $((s*2)) $((s*2)) desktop/assets/icon.png --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$ICONSET" -o desktop/assets/Sourcia.icns
fi

echo "→ Packaging"
"$PY" -m PyInstaller --noconfirm --clean --distpath dist --workpath build desktop/Sourcia.spec

if [ "$(uname)" = "Darwin" ]; then
  echo "✓ dist/Sourcia.app"
else
  echo "✓ dist/Sourcia/Sourcia"
fi
