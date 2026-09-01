#!/usr/bin/env bash
# ============================================
# Build-Skript fuer Linux-Executable
# Erzeugt dist/TradingPipeline (ohne Python)
# Voraussetzung: Linux mit Python 3 + pip
# ============================================
set -e

echo ""
echo "=== Trading Pipeline Linux-Build ==="
echo ""

# Python und PyInstaller pruefen
if ! python3 -c "import PyInstaller" 2>/dev/null; then
    echo "Installiere PyInstaller..."
    python3 -m pip install pyinstaller
fi

# Benoetigte Pakete sicherstellen
if ! python3 -c "import yfinance, pandas, plotly, dash, ta" 2>/dev/null; then
    echo "Installiere Abhaengigkeiten..."
    python3 -m pip install -r requirements.txt
fi

echo ""
echo "Erstelle ausfuehrbares Binary..."
python3 -m PyInstaller --clean --noconfirm build.spec

echo ""
echo "============================================"
echo "Build erfolgreich!"
echo "Binary: dist/TradingPipeline"
echo "============================================"
echo ""
