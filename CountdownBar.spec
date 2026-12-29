# -*- mode: python ; coding: utf-8 -*-
# Build with:  .venv\Scripts\pyinstaller.exe --noconfirm --clean CountdownBar.spec
# Output:      dist/CountdownBar/CountdownBar.exe + dist/CountdownBar/_internal/
# onedir keeps the Qt DLLs as separate, replaceable files (LGPL compliance).

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('assets/app.ico', 'assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PySide6.QtNetwork',
        'PySide6.QtQml',
        'PySide6.QtQuick',
        'PySide6.QtQuickWidgets',
        'PySide6.QtOpenGL',
        'PySide6.QtOpenGLWidgets',
        'PySide6.QtSql',
        'PySide6.QtSvg',
        'PySide6.QtXml',
        'PySide6.QtTest',
        'PySide6.QtDBus',
        'PySide6.QtPrintSupport',
        'tkinter',
        'unittest',
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='CountdownBar',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/app.ico'],
    version='version_info.txt',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='CountdownBar',
)
