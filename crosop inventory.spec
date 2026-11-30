# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = ['flask', 'flask_cors', 'werkzeug', 'werkzeug.serving', 'openpyxl', 'reportlab', 'qrcode', 'PIL', 'requests', 'sqlite3', 'PySide6', 'PySide6.QtCore', 'PySide6.QtGui', 'PySide6.QtWidgets']
hiddenimports += collect_submodules('reportlab')


a = Analysis(
    ['C:\\Users\\Administrator\\Desktop\\crosop-inventory\\src\\main.py'],
    pathex=[],
    binaries=[],
    datas=[('C:\\Users\\Administrator\\Desktop\\crosop-inventory\\src\\static', 'src/static'), ('C:\\Users\\Administrator\\Desktop\\crosop-inventory\\src\\static\\assets\\crosopide_logo.jpg', 'src/static/assets'), ('C:\\Users\\Administrator\\Desktop\\crosop-inventory\\src\\static\\assets\\crosopide_logo.png', 'src/static/assets'), ('C:\\Users\\Administrator\\Desktop\\crosop-inventory\\src\\static\\assets\\crosopide_logo.jpg', '.'), ('C:\\Users\\Administrator\\Desktop\\crosop-inventory\\src\\static\\assets\\crosopide_logo.png', '.')],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='crosop inventory',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:\\Users\\Administrator\\Desktop\\crosop-inventory\\crosop_inventory.ico'],
)
