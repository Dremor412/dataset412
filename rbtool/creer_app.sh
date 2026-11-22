#!/bin/sh
# Fabrique « RB Toolkit.app » à côté de ce script : un double-clic lance
# l'interface. Aucune dépendance : l'app appelle python3 sur rbt.py.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HERE/RB Toolkit.app"
mkdir -p "$APP/Contents/MacOS"
cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>RB Toolkit</string>
  <key>CFBundleIdentifier</key><string>local.rbtoolkit</string>
  <key>CFBundleExecutable</key><string>rbtoolkit</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSMinimumSystemVersion</key><string>10.13</string>
</dict></plist>
EOF
cat > "$APP/Contents/MacOS/rbtoolkit" <<'EOF'
#!/bin/sh
DIR="$(cd "$(dirname "$0")/../../.." && pwd)"
PY="$DIR/.venv/bin/python3"
[ -x "$PY" ] || PY="$(command -v python3)"
exec "$PY" "$DIR/rbt.py" serveur >> "$DIR/data/serveur.log" 2>&1
EOF
chmod +x "$APP/Contents/MacOS/rbtoolkit"
echo "Créé : $APP"
