"""Gera ``packaging/icon/f4d.ico`` a partir do desenho de ``formatador.gui.appicon``.

Uso:  python scripts/gerar_icone.py
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice  # noqa: E402

from formatador.gui import appicon  # noqa: E402

TARGET = ROOT / "packaging" / "icon" / "f4d.ico"


def png_bytes(size: int) -> bytes:
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    appicon.render(size).save(buf, "PNG")
    buf.close()
    return bytes(data)


def build_ico() -> bytes:
    images = [(s, png_bytes(s)) for s in appicon.SIZES]
    head = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for size, png in images:
        dim = 0 if size >= 256 else size  # 0 significa 256
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset + len(blobs))
        blobs += png
    return head + entries + blobs


if __name__ == "__main__":
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_bytes(build_ico())
    print(f"gravado: {TARGET.relative_to(ROOT)} ({TARGET.stat().st_size} bytes, {len(appicon.SIZES)} tamanhos)")
