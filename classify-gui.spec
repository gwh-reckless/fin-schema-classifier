# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for classify-gui
打包命令: pyinstaller classify-gui.spec
"""

import os

block_cipher = None

# jieba 的词典文件需要显式带上
try:
    import jieba
    jieba_dir = os.path.dirname(jieba.__file__)
    jieba_datas = [
        (os.path.join(jieba_dir, "dict.txt"), "jieba"),
    ]
except ImportError:
    jieba_datas = []

a = Analysis(
    ["gui.py"],
    pathex=[],
    binaries=[],
    datas=[
        ("level.json", "."),
        ("gui_web", "gui_web"),
        ("scorers", "scorers"),
        ("icon.png", "."),
        ("icon.ico", "."),
    ] + jieba_datas,
    hiddenimports=[
        "jieba", "jieba.posseg",
        "openpyxl", "openpyxl.styles",
        "webview.platforms.edgechromium",
        "webview.platforms.winforms",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="classify-gui",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,           # 不显示控制台窗口
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version="version_info.txt",
    icon="icon.ico",         # Windows exe 图标
)
