"""Write the app icon as a multi-size .ico for the exe.

    python tools/make_icon.py [out.ico]     (default: chpresence/assets/chpresence.ico)

The .ico is committed, so builds don't need to run this; rerun it only after
changing icons.app_pixmap().
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from chpresence import icons  # noqa: E402


def write_ico(path: str, sizes=(16, 24, 32, 48, 64, 128, 256)) -> None:
    """Hand-rolled ICO container of PNG frames (Qt's ico writer only stores one size)."""
    import struct
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    frames = []
    for s in sizes:
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        icons.app_pixmap(s).toImage().save(buf, "PNG")
        frames.append((s, bytes(ba)))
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
    print("wrote", out)
