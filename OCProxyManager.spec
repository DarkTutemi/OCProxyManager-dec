# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['H:\\OCProxyManager_v2.0.0_Release\\OCProxyManager\\run.py'],
    pathex=[],
    binaries=[],
    datas=[('H:\\OCProxyManager_v2.0.0_Release\\OCProxyManager\\static', 'static'), ('H:\\OCProxyManager_v2.0.0_Release\\OCProxyManager\\data\\resources', 'data/resources')],
    hiddenimports=['uvicorn', 'uvicorn.logging', 'uvicorn.loops', 'uvicorn.loops.auto', 'uvicorn.protocols', 'uvicorn.protocols.http', 'uvicorn.protocols.http.auto', 'uvicorn.protocols.websockets', 'uvicorn.protocols.websockets.auto', 'uvicorn.lifespans', 'uvicorn.lifespans.on', 'fastapi', 'fastapi.staticfiles', 'fastapi.middleware.cors', 'fastapi.responses', 'starlette', 'starlette.routing', 'starlette.middleware', 'aiohttp', 'aiohttp_socks', 'websockets', 'pystray', 'PIL', 'wmi', 'win32com', 'win32api', 'pydantic', 'requests', 'psutil', 'jinja2', 'yaml', 'schedule', 'cryptography', 'dotenv'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PyQt5', 'PyQt6', 'tkinter', 'matplotlib'],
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
    name='OCProxyManager',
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
    icon=['H:\\OCProxyManager_v2.0.0_Release\\OCProxyManager\\static\\logo.ico'],
)
