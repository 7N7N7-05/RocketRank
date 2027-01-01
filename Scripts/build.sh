#!/usr/bin/env bash
set -euo pipefail
PROJ="$(cd "$(dirname "$0")/.." && pwd)"
APP="$PROJ/RocketRank.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

echo "=== 1. Generate AppIcon.icns ==="
(cd "$PROJ" && swift "$PROJ/Scripts/make_icon.swift")
iconutil -c icns "$PROJ/Resources/RocketRank.iconset" -o "$APP/Contents/Resources/AppIcon.icns"
rm -rf "$PROJ/Resources/RocketRank.iconset"

echo "=== 2. Write Info.plist ==="
cat <<'PLIST' > "$APP/Contents/Info.plist"
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>RocketRank</string>
    <key>CFBundleDisplayName</key>
    <string>RocketRank</string>
    <key>CFBundleIdentifier</key>
    <string>com.rocketrank.app</string>
    <key>CFBundleVersion</key>
    <string>1.1.0</string>
    <key>CFBundleShortVersionString</key>
    <string>1.1</string>
    <key>CFBundleExecutable</key>
    <string>RocketRank</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
    <key>LSMinimumSystemVersion</key>
    <string>14.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>NSPrincipalClass</key>
    <string>NSApplication</string>
</dict>
</plist>
PLIST

echo "=== 3. Bundle scanner.py & sing-box ==="
if [ ! -f "$PROJ/Resources/sing-box" ]; then
  echo "Downloading sing-box v1.14.13 (darwin-arm64)..."
  mkdir -p "$PROJ/Resources/sb_tmp"
  curl -fSL --max-time 120 \
    "https://github.com/SagerNet/sing-box/releases/download/v1.14.13/sing-box-1.14.13-darwin-arm64.tar.gz" \
    -o "$PROJ/Resources/sing-box.tar.gz"
  tar -xzf "$PROJ/Resources/sing-box.tar.gz" -C "$PROJ/Resources/sb_tmp" --strip-components=1
  mv "$PROJ/Resources/sb_tmp/sing-box" "$PROJ/Resources/sing-box"
  rm -rf "$PROJ/Resources/sb_tmp" "$PROJ/Resources/sing-box.tar.gz"
fi
cp "$PROJ/Resources/scanner.py" "$APP/Contents/Resources/scanner.py"
chmod +x "$APP/Contents/Resources/scanner.py"
cp "$PROJ/Resources/sing-box" "$APP/Contents/Resources/sing-box"
chmod +x "$APP/Contents/Resources/sing-box"

echo "=== 4. Compile SwiftUI binary ==="
swiftc -O -parse-as-library -swift-version 5 -target arm64-apple-macosx14.0 \
  -framework SwiftUI -framework AppKit \
  "$PROJ/Sources/Localization.swift" \
  "$PROJ/Sources/RocketRankApp.swift" \
  -o "$APP/Contents/MacOS/RocketRank"

echo "=== 5. Ad-hoc codesign ==="
codesign --force --sign - "$APP/Contents/Resources/sing-box"
codesign --force --deep --sign - "$APP"

echo "=== 6. Done ==="
echo "Built: $APP"
ls -lh "$APP/Contents/MacOS/RocketRank" "$APP/Contents/Resources/"
