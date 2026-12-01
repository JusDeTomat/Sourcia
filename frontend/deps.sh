#!/usr/bin/env bash
# Installs the interface's Node dependencies, only when they are missing or older than package-lock.json
# (npm ci empties node_modules first: running it for nothing can leave the project without its tools).
set -euo pipefail
cd "$(dirname "$0")"

if [ -f node_modules/.package-lock.json ] && [ node_modules/.package-lock.json -nt package-lock.json ]; then
  exit 0
fi

log=$(mktemp)
if ! npm ci --no-audit --no-fund ${NPM_CACHE:+--cache "$NPM_CACHE"} 2>&1 | tee "$log"; then
  if grep -q "EACCES" "$log"; then
    echo
    echo "npm cannot write to its cache (files left there by an earlier 'sudo npm'). Fix it once with:"
    echo "  sudo chown -R $(id -u):$(id -g) ~/.npm"
  fi
  rm -f "$log"
  exit 1
fi
rm -f "$log"
