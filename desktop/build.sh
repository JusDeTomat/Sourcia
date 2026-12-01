#!/usr/bin/env bash
# Builds the desktop app: dist/Sourcia.app (macOS) or dist/Sourcia/ (Linux).
set -euo pipefail
cd "$(dirname "$0")/.."

echo "→ Interface"
(cd frontend && npm ci --no-audit --no-fund ${NPM_CACHE:+--cache "$NPM_CACHE"} && npm run build)

echo "→ Python environment"
command -v uv >/dev/null || { echo "uv is required: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
uv sync --frozen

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
uv run --frozen pyinstaller --noconfirm --clean --distpath dist --workpath build desktop/Sourcia.spec

if [ "$(uname)" = "Darwin" ]; then
  echo "✓ dist/Sourcia.app"
else
  echo "✓ dist/Sourcia/Sourcia"
fi
