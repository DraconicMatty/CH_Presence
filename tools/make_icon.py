"""Write the app icon: a multi-size .ico for the exe and an .icns for the macOS app.

    python tools/make_icon.py [out.ico]     (default: chpresence/assets/chpresence.ico)

The .icns goes next to the .ico under the same name. Both are committed, so
builds don't need to run this; rerun it only after changing icons.app_pixmap().
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QApplication

from chpresence import icons

# .icns entry types that hold a PNG, by pixel size ("ic11" is 16 pt at 2x, and so on).
ICNS_TYPES = ((b"ic11", 32), (b"ic12", 64), (b"ic07", 128), (b"ic08", 256),
              (b"ic13", 256), (b"ic09", 512), (b"ic14", 512), (b"ic10", 1024))


def _png(size: int) -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    icons.app_pixmap(size).toImage().save(buf, "PNG")
    return bytes(ba)


def write_icns(path: str) -> None:
    """Hand-rolled ICNS container of PNG frames (Qt's icns writer only stores one size)."""
    import struct
    body = b""
    for kind, size in ICNS_TYPES:
        data = _png(size)
        body += kind + struct.pack(">I", 8 + len(data)) + data
    with open(path, "wb") as f:
        f.write(b"icns" + struct.pack(">I", 8 + len(body)) + body)


def write_ico(path: str, sizes=(16, 24, 32, 48, 64, 128, 256)) -> None:
    """Hand-rolled ICO container of PNG frames (Qt's ico writer only stores one size)."""
    import struct
    frames = [(s, _png(s)) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries, blobs = b"", b""
    for s, data in frames:
        dim = 0 if s >= 256 else s
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        blobs += data
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(header + entries + blobs)


if __name__ == "__main__":
    app = QApplication(sys.argv[:1])
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "chpresence", "assets", "chpresence.ico")
    write_ico(out)
    write_icns(os.path.splitext(out)[0] + ".icns")
    print("wrote", out, "and its .icns")
