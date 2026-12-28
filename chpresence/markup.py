"""Clean Clone Hero's rich-text markup out of song metadata.

Charters love styling their names (``<color=#4CFF4C>Bob</color>``) and song.ini
fields can carry HTML entities. Discord shows text verbatim, so tags would leak
straight onto the user's profile card. We strip ALL tags and decode entities;
nothing is ever handed to an HTML renderer, so a crafted name is just characters.
"""
from __future__ import annotations

import html as _html
import re

# Any <...> run. A bare "<3" with no closing ">" isn't matched and survives.
_TAG = re.compile(r"<[^>]*>")
# Only entities that end in ";". html.unescape alone also decodes bare ones,
# which turns a title like "Cut&copy" into "Cut©".
_ENTITY = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")
_WS = re.compile(r"\s+")


def strip_markup(text: str | None) -> str:
    if not text:
        return ""
    if "<" not in text and "&" not in text:
        return text.strip()
    out = _TAG.sub("", text)
    if "&" in out:
        out = _ENTITY.sub(lambda m: _html.unescape(m.group(0)), out)
    return _WS.sub(" ", out).strip()
