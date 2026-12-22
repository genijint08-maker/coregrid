#!/bin/bash
set -e
echo "========================================="
echo "  Bass Booster 200 — macOS сборка"
echo "  Python 3.14 + PyQt6"
echo "========================================="

# 1. Установка зависимостей
echo "[1/4] Установка библиотек..."
python3.14 -m pip install -r requirements.txt

# 2. Очистка
echo "[2/4] Очистка..."
rm -rf build dist BassBooster200.spec

# 3. Сборка .app
echo "[3/4] Сборка .app (2-5 мин)..."
python3.14 -m PyInstaller --noconfirm --clean \
    --windowed \
    --onefile \
    --name BassBooster200 \
    --icon=icon.icns \
    bass_booster.py

# 4. Проверка
echo "[4/4] Результат:"
if [ -f "dist/BassBooster200.app" ]; then
    echo "? Готово: dist/BassBooster200.app"
    open dist
else
    echo "? Ошибка сборки. Проверь вывод выше."
    exit 1
fi