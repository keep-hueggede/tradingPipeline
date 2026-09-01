@echo off
REM ============================================
REM Build-Skript fuer Windows-Executable
REM Erzeugt dist/TradingPipeline.exe (ohne Python)
REM ============================================
setlocal

echo.
echo === Trading Pipeline Windows-Build ===
echo.

REM Python und PyInstaller pruefen
python -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo Installiere PyInstaller...
    python -m pip install pyinstaller
)

REM Optional: Benoetigte Pakete sicherstellen
python -c "import yfinance, pandas, plotly, dash, ta" 2>nul
if errorlevel 1 (
    echo Installiere Abhaengigkeiten...
    python -m pip install -r requirements.txt
)

echo.
echo Erstelle ausfuehrbares Binary...
echo.

REM Build starten
python -m PyInstaller --clean --noconfirm build.spec

if errorlevel 1 (
    echo.
    echo FEHLER beim Build!
    exit /b 1
)

echo.
echo ============================================
echo Build erfolgreich!
echo Binary: dist\TradingPipeline.exe
echo ============================================
echo.

endlocal