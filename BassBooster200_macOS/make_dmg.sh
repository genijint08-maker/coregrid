#!/bin/bash
set -e
echo "========================================="
echo "  Упаковка в .dmg"
echo "========================================="

APP="dist/BassBooster200.app"
DMG="dist/BassBooster200.dmg"

if [ ! -d "$APP" ]; then
    echo "? .app не найден. Сначала запусти build_mac.sh"
    exit 1
fi

# Удаляем старый DMG
rm -f "$DMG"

# Создаём DMG с красивым окном установки
echo "Создание DMG..."
hdiutil create -volname "Bass Booster 200" \
    -srcfolder "$APP" \
    -ov -format UDZO \
    "$DMG"

echo "? Готово: $DMG"
open dist