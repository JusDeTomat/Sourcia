#!/usr/bin/env bash
# Signs the macOS app, so that macOS lets it open.
#
#   With an Apple Developer ID (99 $/year), the app is signed and notarized by Apple: it opens with a double
#   click, on any Mac, even downloaded from a browser. Set once:
#     SOURCIA_SIGN_IDENTITY="Developer ID Application: Company (TEAMID)"     (security find-identity -v -p codesigning)
#     SOURCIA_NOTARY_PROFILE=sourcia      (xcrun notarytool store-credentials sourcia --apple-id … --team-id …)
#   Without it, the app gets a local signature: it opens when installed with the command of the install page
#   (downloaded by Terminal, macOS does not hold it back); downloaded from a browser, macOS asks to allow it
#   once in System Settings > Privacy & Security.
set -euo pipefail
app="$1"
xattr -cr "$app"  # Finder information and other extended attributes: codesign refuses to sign them

if [ -z "${SOURCIA_SIGN_IDENTITY:-}" ]; then
  codesign --force --deep --sign - "$app"
  echo "✓ Signed locally (no SOURCIA_SIGN_IDENTITY: see desktop/sign.sh to have it notarized by Apple)"
  exit 0
fi

echo "→ Signing with $SOURCIA_SIGN_IDENTITY"
codesign --force --deep --timestamp --options runtime \
  --entitlements "$(dirname "$0")/entitlements.plist" --sign "$SOURCIA_SIGN_IDENTITY" "$app"
codesign --verify --strict "$app"

if [ -z "${SOURCIA_NOTARY_PROFILE:-}" ]; then
  echo "✓ Signed (no SOURCIA_NOTARY_PROFILE: not notarized, macOS will still warn on other Macs)"
  exit 0
fi
echo "→ Notarization by Apple (a few minutes)"
zip="$(mktemp -d)/Sourcia-notarize.zip"
ditto -c -k --keepParent "$app" "$zip"
xcrun notarytool submit "$zip" --keychain-profile "$SOURCIA_NOTARY_PROFILE" --wait
xcrun stapler staple "$app"  # the ticket travels with the app: no Internet check needed when it opens
spctl --assess --type execute "$app"
echo "✓ Signed and notarized by Apple"
