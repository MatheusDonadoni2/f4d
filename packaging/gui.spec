# -*- mode: python ; coding: utf-8 -*-
# Aplicativo com janela, em pasta (onedir). Uso: pyinstaller packaging/gui.spec --noconfirm --distpath dist/gui --workpath build/gui
#
# Pasta, e não arquivo único, de propósito: o PySide6/Qt é LGPL e assim o usuário pode trocar as bibliotecas do Qt.
# O que o app não usa (QML, rede, PDF, OpenGL por software, traduções que não são do português) fica de fora.
from pathlib import Path

ROOT = Path(SPECPATH).parent

a = Analysis(
    [str(ROOT / "packaging" / "gui_entry.py")],
    pathex=[str(ROOT / "src")],
    excludes=[
        "tkinter", "pytest", "unittest", "ssl", "_ssl", "_hashlib",
        "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtNetwork", "PySide6.QtPdf", "PySide6.QtOpenGL",
        "PySide6.QtVirtualKeyboard", "PySide6.QtWebEngineCore", "PySide6.QtMultimedia",
    ],
    noarchive=False,
)

# Nomes (em minúsculas, com "/") que não entram no pacote.
DROP = (
    "opengl32sw", "qt6qml", "qt6quick", "qt6pdf", "qt6network", "qt6opengl", "qt6virtualkeyboard", "qt6svgwidgets",
    "libcrypto", "libssl", "qdirect2d", "plugins/tls/", "plugins/networkinformation/", "plugins/generic/",
    "plugins/platforminputcontexts/", "imageformats/qpdf",
)


def _norm(entry):
    return entry[0].replace("\\", "/").lower()


def _keep(entry):
    name = _norm(entry)
    if any(part in name for part in DROP):
        return False
    if "/translations/" in name and "_pt" not in name:  # mantém só os textos do Qt em português
        return False
    return True


a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]

pyz = PYZ(a.pure)
ICON = str(ROOT / "packaging" / "icon" / "f4d.ico")
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Formatador", console=False, upx=False, icon=ICON)
coll = COLLECT(exe, a.binaries, a.datas, name="Formatador", upx=False)
