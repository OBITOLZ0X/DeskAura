# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for DeskAura.

Build the native taskbar TAP DLL first (see native/build.bat), then run:
    pyinstaller --noconfirm DeskAura.spec
"""

a = Analysis(
    ['deskaura.py'],
    pathex=[],
    binaries=[('DeskAuraTaskbarTAP.dll', '.')] if __import__('os').path.exists('DeskAuraTaskbarTAP.dll') else [],
    datas=[('assets/deskaura.ico', 'assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtPdf', 'PySide6.Qt3DCore', 'PySide6.QtQuick', 'PySide6.QtQml'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='DeskAura',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/deskaura.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='DeskAura',
)
