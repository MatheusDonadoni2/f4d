"""O arquivo .ico que vai no executável e no instalador."""
import os
import struct
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

ROOT = Path(__file__).resolve().parents[1]
ICO = ROOT / "packaging" / "icon" / "f4d.ico"


def test_committed_ico_is_valid_with_all_sizes():
    from formatador.gui.appicon import SIZES
    data = ICO.read_bytes()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind, count) == (0, 1, len(SIZES))
    got = []
    for i in range(count):
        w, h, _c, _r, planes, bpp, size, offset = struct.unpack("<BBBBHHII", data[6 + 16 * i:22 + 16 * i])
        got.append(w or 256)
        assert w == h and (planes, bpp) == (1, 32)
        assert data[offset:offset + 8] == b"\x89PNG\r\n\x1a\n" and offset + size <= len(data)
    assert got == list(SIZES)


def test_generator_script_produces_the_same_structure():
    sys.path.insert(0, str(ROOT / "scripts"))
    import gerar_icone
    built = gerar_icone.build_ico()
    assert built[:6] == ICO.read_bytes()[:6] and len(built) > 1000


def test_rendered_icon_is_not_empty():
    from formatador.gui.appicon import render
    img = render(64)
    assert img.width() == 64 and img.pixelColor(32, 32).alpha() == 255  # dentro do quadrado
    assert img.pixelColor(0, 0).alpha() == 0                             # canto arredondado: transparente
