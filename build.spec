# -*- mode: python ; coding: utf-8 -*-
# PyInstaller Spec für Thaddäus Trader (Windows/Linux)
# Erzeugt ein Einführ-Ausführbares Binary ohne Python-Installation (thaddaeus.exe).

from PyInstaller.utils.hooks import collect_submodules, collect_data_files

hiddenimports = []
datas = []

# Dash und Plotly bringen viele dynamisch geladene Module mit
hiddenimports += collect_submodules('dash')
hiddenimports += collect_submodules('plotly')
hiddenimports += collect_submodules('yfinance')
hiddenimports += collect_submodules('ta')
hiddenimports += collect_submodules('waitress')
hiddenimports += collect_submodules('pandas')

# Plotly Daten (Templates, Contour-Plots etc.)
datas += collect_data_files('plotly')

# Dash Komponenten-Daten
datas += collect_data_files('dash')

# Eigenes Design-System (assets/style.css) ins Bundle übernehmen
datas += [('assets', 'assets')]

a = Analysis(
    ['run.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib_tests'],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='thaddaeus',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
