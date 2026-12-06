#!/bin/bash
# Builds ~/Applications/Speech Coach.app so you can open Speech Coach like any Mac app.
# Run once:  ./make_app.sh   (run again if you move this folder or change icon.png)
# A .app is just a folder with a fixed layout that macOS treats as an app.
set -e
PROJECT="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/Applications/Speech Coach.app"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

# What runs when you click the app. Apps opened from Finder don't load your terminal
# setup, so we add the folders where uv and claude live to PATH ourselves.
cat > "$APP/Contents/MacOS/speech-coach" <<EOF
#!/bin/bash
cd "$PROJECT"
export PATH="/opt/homebrew/bin:\$HOME/.local/bin:\$PATH"
exec uv run desktop.py
EOF
chmod +x "$APP/Contents/MacOS/speech-coach"

# The app's ID card. NSMicrophoneUsageDescription is required before macOS lets an app use the mic.
cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Speech Coach</string>
  <key>CFBundleIdentifier</key><string>local.speech-coach</string>
  <key>CFBundleExecutable</key><string>speech-coach</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>NSMicrophoneUsageDescription</key><string>Speech Coach records your practice answers.</string>
</dict></plist>
EOF

# Icon: macOS wants one .icns file holding many sizes. sips resizes, iconutil packs them.
ICONSET="$(mktemp -d)/AppIcon.iconset"
mkdir "$ICONSET"
for size in 16 32 128 256 512; do
  sips -z $size $size "$PROJECT/icon.png" --out "$ICONSET/icon_${size}x${size}.png" >/dev/null
  sips -z $((size*2)) $((size*2)) "$PROJECT/icon.png" --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"

# Ad-hoc signature (free, local, no Apple account). macOS attaches mic permission to an
# app's signature; unsigned, it has nothing to remember your "Allow" against.
codesign --force --sign - "$APP"

touch "$APP"  # nudges Finder/Dock to notice the new icon
echo "Built: $APP"
