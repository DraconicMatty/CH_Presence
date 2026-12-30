"""Fetch the notices for third-party code inside Qt and Python into LICENSES/.

    python tools/third_party_notices.py [qt_version] [python_version]

Qt's libraries contain other projects' code (FreeType, libpng, PCRE2...), and
so does Python (expat, libmpdec...). Their licenses ask for the notice to ship
with binaries, and the Qt and Python wheels don't carry them. This reads them
from the projects' own sources:

  * Qt: every qt_attribution.json in the qtbase, qtsvg, qtimageformats and
    qtwayland repositories at the given tag, for the modules the builds ship,
    with the license file each one names;
  * ICU, which Qt's Linux package carries next to its own libraries;
  * Python: the "Incorporated Software" part of Doc/license.rst.

It writes LICENSES/third_party/<id>.txt and index.json, which licenses.py
reads for the Open-Source Licenses dialog. Run it again when the PySide6 or
Python version the builds use changes, and commit the result.

Versions default to the ones installed here.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "LICENSES", "third_party")
USER_AGENT = "third-party-notices"

QT_REPOS = ("qtbase", "qtsvg", "qtimageformats", "qtwayland")
# Qt's documentation module for each library and plugin in the builds. D-Bus
# is in the macOS and Linux builds only, Wayland in the Linux one. Qt files
# its Wayland protocols under the compositor module; the client uses them too.
QT_MODULES = {"qtcore": "Qt Core", "qtgui": "Qt GUI", "qtnetwork": "Qt Network", "qtwidgets": "Qt Widgets",
              "qtopengl": "Qt OpenGL", "qtsvg": "Qt SVG", "qtimageformats": "Qt Image Formats",
              "qtdbus": "Qt D-Bus", "qtwaylandcompositor": "Qt Wayland"}
# The ICU release in Qt's Linux package (libicu*.so.73).
ICU_TAG = "release-73-2"
# What an attribution's code ends up in. Tools, tests, examples and docs
# aren't in the builds.
SHIPPED_PARTS = {"libs", "plugins"}


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def _text(url: str) -> str:
    return _get(url).decode("utf-8", "replace").replace("\r\n", "\n")


def _as_list(value) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def qt_attributions(version: str) -> list[dict]:
    found = []
    for repo in QT_REPOS:
        tree = json.loads(_get(f"https://api.github.com/repos/qt/{repo}/git/trees/v{version}?recursive=1"))
        if tree.get("truncated"):
            raise SystemExit(f"{repo}: GitHub cut the file list short")
        raw = f"https://raw.githubusercontent.com/qt/{repo}/v{version}/"
        paths = {entry["path"] for entry in tree["tree"]}
        for path in sorted(paths):
            if not path.endswith("qt_attribution.json"):
                continue
            folder = os.path.dirname(path)
            # strict=False: some of Qt's files have line breaks inside strings
            for item in _as_list(json.loads(_text(raw + path), strict=False)):
                parts = set(_as_list(item.get("QtParts")) or ["libs"])
                module = (item.get("QDocModule") or "").lower()
                if module not in QT_MODULES or not parts & SHIPPED_PARTS:
                    continue

                def fetch(name: str, item=item, folder=folder, raw=raw) -> str:
                    url = raw + os.path.normpath(os.path.join(folder, name)).replace("\\", "/")
                    try:
                        return _text(url).strip("\n")
                    except urllib.error.HTTPError as exc:
                        raise SystemExit(f"{item.get('Id')}: {url}: {exc}") from exc

                texts = [fetch(name) for name in _as_list(item.get("LicenseFiles")) + _as_list(item.get("LicenseFile"))]
                if not texts:
                    # No file of its own: the repository keeps one text per
                    # license identifier, under LICENSES/.
                    spdx = [word for word in re.findall(r"[\w.+-]+", item.get("LicenseId") or "")
                            if word not in ("AND", "OR", "WITH")]
                    texts = [_text(raw + f"LICENSES/{word}.txt").strip("\n") for word in spdx
                             if f"LICENSES/{word}.txt" in paths]
                copyright_lines = [str(line) for line in _as_list(item.get("Copyright"))]
                if item.get("CopyrightFile"):
                    copyright_lines.append(fetch(item["CopyrightFile"]))
                found.append({
                    "id": "qt-" + re.sub(r"[^a-z0-9]+", "-", item["Id"].lower()).strip("-"),
                    "name": item["Name"],
                    "license": item.get("LicenseId") or item.get("License") or "",
                    "group": "Inside Qt",
                    "used_in": QT_MODULES[module],
                    "usage": " ".join((item.get("QtUsage") or "").split()),
                    "version": str(item.get("Version") or ""),
                    "homepage": item.get("Homepage") or "",
                    "copyright": "\n".join(copyright_lines).strip(),
                    "text": "\n\n".join(texts),
                })
    return sorted(found, key=lambda e: (e["name"].lower(), e["id"]))


def icu() -> dict:
    return {
        "id": "icu",
        "name": "ICU (International Components for Unicode)",
        "license": "Unicode-DFS-2016 and others",
        "group": "Inside Qt",
        "used_in": "Qt Core, Linux builds",
        "usage": "Unicode and locale support.",
        "version": ICU_TAG.removeprefix("release-").split("-")[0],
        "homepage": "https://icu.unicode.org",
        "copyright": "",
        "text": _text(f"https://raw.githubusercontent.com/unicode-org/icu/{ICU_TAG}/icu4c/LICENSE").strip("\n"),
    }


def python_incorporated(version: str) -> dict:
    rst = _text(f"https://raw.githubusercontent.com/python/cpython/v{version}/Doc/license.rst")
    start = rst.index("Licenses and Acknowledgements for Incorporated Software")
    body = rst[start:]
    body = re.sub(r"^\.\. (index|_[\w-]+):.*\n(?:[ \t]+.*\n)*", "", body, flags=re.M)     # index entries, anchors
    body = re.sub(r":(?:mod|c?func|class|file|ref|source|option|data):`~?([^`<]+?)(?: <[^`>]*>)?`", r"\1", body)
    body = re.sub(r"``([^`]+)``", r"\1", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return {
        "id": "python-incorporated-software",
        "name": "Software Incorporated in Python",
        "license": "Various",
        "group": "Inside Python",
        "used_in": f"Python {version}",
        "usage": "Code from other projects in Python's interpreter and standard library, from Python's own "
                 "license documentation.",
        "version": version,
        "homepage": "https://docs.python.org/3/license.html",
        "copyright": "",
        "text": body.strip(),
    }


def write(entries: list[dict], versions: dict[str, str]) -> None:
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    index = []
    for entry in entries:
        header = [entry["name"] + (f" {entry['version']}" if entry["version"] else ""),
                  f"Used in: {entry['used_in']}"]
        if entry["homepage"]:
            header.append(entry["homepage"])
        if entry["copyright"]:
            header += ["", entry["copyright"]]
        text = "\n".join(header) + "\n\n" + ("-" * 72) + "\n\n" + (entry["text"] or "(no license text given)") + "\n"
        with open(os.path.join(OUT, entry["id"] + ".txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        index.append({key: entry[key] for key in ("id", "name", "license", "group", "used_in", "usage")})
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"versions": versions, "entries": index}, f, indent=1, ensure_ascii=False)
        f.write("\n")


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        qt_version = argv[1]
    else:
        from PySide6.QtCore import qVersion
        qt_version = qVersion()
    python_version = argv[2] if len(argv) > 2 else sys.version.split()[0]
    entries = qt_attributions(qt_version)
    ids = [entry["id"] for entry in entries]
    assert len(ids) == len(set(ids)), "two attributions share an id"
    entries.append(icu())
    entries.append(python_incorporated(python_version))
    write(entries, {"qt": qt_version, "python": python_version})
    for entry in entries:
        print(f"{entry['used_in']:18} {entry['license'][:40]:40} {len(entry['text']):7,}  {entry['name']}")
    print(f"\n{len(entries)} notices written to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
