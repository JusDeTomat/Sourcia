#!/usr/bin/env bash
# The ZIPs to upload in the company console, for every system: dist/Sourcia-{macOS,Windows,Linux}.zip
#
# This computer's ZIP is built here. PyInstaller cannot build for another system, so the other ZIPs are built by
# GitHub Actions (.github/workflows/packages.yml) on the pushed commit and downloaded into dist/.
set -euo pipefail
cd "$(dirname "$0")/.."

others() { echo "  The other ZIPs: $1"; echo "  This computer's ZIP is ready; run make package again once it's fixed."; exit 0; }

# GitHub first, before the long build: installed and signed in once (the sign-in opens in the browser).
github=1
if ! command -v gh >/dev/null; then
  if command -v brew >/dev/null; then
    echo "→ Installing the GitHub command (once)"
    brew install --quiet gh || github=0
  else
    github=0
  fi
fi
if [ "$github" = 1 ] && ! gh auth status >/dev/null 2>&1; then
  if [ -t 0 ]; then
    echo "→ Sign in to GitHub (once): it builds the Windows and Linux versions"
    gh auth login --hostname github.com --git-protocol ssh --skip-ssh-key --web || github=0
  else
    github=0
  fi
fi

./desktop/build.sh
case "$(uname)" in
  Darwin) here=macOS; rm -f dist/Sourcia-macOS.zip
          ditto -c -k --sequesterRsrc --keepParent dist/Sourcia.app dist/Sourcia-macOS.zip ;;
  *)      here=Linux; (cd dist && rm -f Sourcia-Linux.zip && zip -qry Sourcia-Linux.zip Sourcia) ;;
esac
echo "✓ dist/Sourcia-$here.zip (built here)"

[ "$github" = 1 ] || others "they are built by GitHub: install its command (https://cli.github.com) and sign in (gh auth login)"

commit=$(git rev-parse HEAD)
git fetch --quiet origin
git merge-base --is-ancestor "$commit" "origin/$(git rev-parse --abbrev-ref HEAD)" 2>/dev/null \
  || others "they are built from the pushed code: push this commit first (git push)"
[ -z "$(git status --porcelain -- backend frontend desktop pyproject.toml uv.lock)" ] \
  || echo "  Note: uncommitted changes are only in this computer's ZIP, not in the others."

# A run for this commit already done (or under way), else a new one.
run=$(gh run list --workflow packages.yml --commit "$commit" --json databaseId,conclusion \
        --jq '[.[] | select(.conclusion == "success" or .conclusion == "")][0].databaseId // empty')
if [ -z "$run" ]; then
  echo "→ Building the other systems on GitHub (about 10 minutes)"
  gh workflow run packages.yml --ref "$(git rev-parse --abbrev-ref HEAD)"
  for _ in $(seq 30); do
    sleep 2
    run=$(gh run list --workflow packages.yml --commit "$commit" --json databaseId --jq '.[0].databaseId // empty')
    [ -n "$run" ] && break
  done
  [ -n "$run" ] || others "GitHub did not start the build; see the Actions tab of the repository"
fi
gh run watch "$run" --exit-status --interval 20 >/dev/null || others "the build failed on GitHub: gh run view $run --log-failed"

tmp=$(mktemp -d)
gh run download "$run" --dir "$tmp"
for system in macOS Windows Linux; do
  [ "$system" = "$here" ] && continue
  if [ -f "$tmp/Sourcia-$system/Sourcia-$system.zip" ]; then
    mv -f "$tmp/Sourcia-$system/Sourcia-$system.zip" dist/
    echo "✓ dist/Sourcia-$system.zip (built on GitHub)"
  fi
done
rm -rf "$tmp"
echo "Upload them in the console: Deployment → step 2."
