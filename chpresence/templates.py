"""Tiny template language for presence text.

    {field}        replaced by the field's value
    [ ... ]        optional group: dropped when a {field} directly inside it is
                   empty. Lets "{artist}[ · {difficulty}]" degrade to just the
                   artist when the difficulty isn't known, with no dangling
                   separator. Groups nest: "[{song}[ ({year})]]".

Lists: fields with only a separator between them form a list. Separators are
· • | , ; + & and the dashes - – —, with spaces around them or not. An empty
item is left out along with its separator, and for its group a list only
counts as empty when EVERY item is. So "[{difficulty} · {instrument} ·
{modifiers}]" reads "Expert · Pro Drums" when there are no modifiers instead
of the whole line vanishing. Not separators: a plain space ("{difficulty}
{instrument}" is one phrase), "/" and ":" ("{elapsed} / {length}" needs both
halves). A · • | , or ; left dangling at either end of the line is trimmed.

A count of exactly 1 makes the word after it singular ("1 Song Played"). Only
a field's own value counts, never a "1" inside a song title.

Forgiving output, strict feedback: a stray "{" or "}" is left out of the text,
a bracket without a partner is kept as plain text, and an unknown field name
is shown as typed ("{sogn}") so the typo is visible. problems() lists all of
these for the settings window.
"""
from __future__ import annotations

import re
from urllib.parse import quote

# (group, field, description) for the settings window's field picker.
# "live" fields change while you play and are re-sent every few seconds.
FIELDS: list[tuple[str, str, str]] = [
    ("Song", "song", "Song Title"),
    ("Song", "artist", "Artist"),
    ("Song", "album", "Album"),
    ("Song", "year", "Year"),
    ("Song", "genre", "Genre"),
    ("Song", "charter", "Charter"),
    ("Song", "playlist", "Playlist"),
    ("Song", "source", "Source, e.g. Rock Band 3 DLC"),
    ("Song", "length", "Length, e.g. 4:56"),
    ("Progress (Live)", "time", "Elapsed / Total, e.g. 1:23 / 4:56"),
    ("Progress (Live)", "progress", "Percent, e.g. 28%"),
    ("Progress (Live)", "elapsed", "Elapsed, e.g. 1:23"),
    ("Progress (Live)", "remaining", "Remaining, e.g. 3:33"),
    ("Your Part", "instrument", "Instrument, e.g. Pro Drums"),
    ("Your Part", "difficulty", "Difficulty, e.g. Expert"),
    ("Your Part", "modifiers", "Modifiers, e.g. 2x Kick"),
    ("Your Part", "speed", "Speed if Not 100%, e.g. 75%"),
    ("Your Part", "profile", "Profile Name"),
    ("Previous Best", "best_accuracy", "Best Accuracy, e.g. 97%"),
    ("Previous Best", "best_score", "Best Score, e.g. 412,880"),
    ("Previous Best", "best_stars", "Best Stars, e.g. ★★★★★"),
    ("Previous Best", "plays", "Times Played"),
    ("Results", "accuracy", "Accuracy, e.g. 98.2%"),
    ("Results", "score", "Score, e.g. 436,120"),
    ("Results", "stars", "Stars, e.g. ★★★★★"),
    ("Results", "stars_n", "Stars as a Number"),
    ("Results", "fc", "\"FC\" on a Full Combo"),
    ("Results", "new_best", "\"New Best!\" on a New Best"),
    ("Results", "best_delta", "Margin Over Your Best, e.g. +23,240"),
    ("Results", "notes", "Notes Hit / Total, e.g. 992/1,029"),
    ("Results", "streak", "Best Streak"),
    ("Results", "mode", "Game Mode, e.g. Quickplay"),
    ("Session", "last_song", "Last Played Song"),
    ("Session", "last_artist", "Last Played Artist"),
    ("Session", "last_accuracy", "Last Played Accuracy"),
    ("Session", "last_score", "Last Played Score"),
    ("Session", "session_songs", "Songs Played This Session"),
    ("Session", "session_time", "Session Time"),
    ("Session", "library", "Library Size, e.g. 15,213"),
]

KNOWN_FIELDS = frozenset(f for _g, f, _d in FIELDS)

_FIELD = re.compile(r"\{(\w+)\}")
# Text between two fields that only separates them (needs a separator mark;
# whitespace alone doesn't count).
_SEP = re.compile(r"[ \t]*[·•|,;+&\-–—][ \t·•|,;+&\-–—]*")
_EDGES = re.compile(r"^[\s·•|,;]+|[\s·•|,;]+$")
_SPACES = re.compile(r"[ \t]{2,}")
# "1 Songs Played" -> "1 Song Played". A field whose value is exactly "1" is
# followed by this mark while the line is put together, so the fix can't touch
# a "1" that is part of a value (a song called "Level 1 Times Square").
_ONE_MARK = "\x00"
_ONE_COUNT = re.compile(_ONE_MARK + r" (?:songs|plays|times)\b", re.IGNORECASE)


def _parse(text: str) -> list:
    """Split a template into literal strings and nested groups (lists).
    Brackets are matched on the TEMPLATE only, so a value that contains
    brackets (a song called "Intro [Live]") is never mistaken for a group."""
    root: list = []
    stack = [root]
    buf = ""
    for ch in text:
        if ch == "[":
            if buf:
                stack[-1].append(buf)
                buf = ""
            grp: list = []
            stack[-1].append(grp)
            stack.append(grp)
        elif ch == "]" and len(stack) > 1:
            if buf:
                stack[-1].append(buf)
                buf = ""
            stack.pop()
        else:
            buf += ch
    if buf:
        stack[-1].append(buf)
    # Unclosed "[": turn those groups back into literal text.
    while len(stack) > 1:
        grp = stack.pop()
        parent = stack[-1]
        idx = next(i for i, x in enumerate(parent) if x is grp)
        parent[idx:idx + 1] = ["["] + grp
    return root


def _split(text: str, url: bool) -> list[str]:
    """[text, field, text, field, ..., text]. Stray braces are dropped from the
    text pieces (not for URLs, which are kept exactly as typed)."""
    parts = _FIELD.split(text)
    if not url:
        parts[0::2] = [p.replace("{", "").replace("}", "") for p in parts[0::2]]
    return parts


def _runs(parts: list[str], url: bool) -> list[list[int]]:
    """Field indices grouped into lists. Field k sits at parts[2k+1]; the text
    before it is parts[2k]. URLs have no lists: every field stands alone."""
    runs: list[list[int]] = []
    for k in range(len(parts) // 2):
        if k and not url and _SEP.fullmatch(parts[2 * k]):
            runs[-1].append(k)
        else:
            runs.append([k])
    return runs


def _value(name: str, ctx: dict[str, str], url: bool) -> str:
    if name not in ctx:
        return "{" + name + "}"         # unknown: shown as typed, so it's noticed
    val = ctx[name] or ""
    # %20 for spaces, not "+": "+" only means a space in a query string, and a
    # field can sit in the path (open.spotify.com/search/{artist}).
    return quote(val, safe="") if url and val else val


def _group_drops(node: list, ctx: dict[str, str], url: bool) -> bool:
    """A group needs every field (or list) written directly in it; nested
    groups decide for themselves."""
    for part in node:
        if isinstance(part, str):
            parts = _split(part, url)
            for run in _runs(parts, url):
                if not any(_value(parts[2 * k + 1], ctx, url) for k in run):
                    return True
    return False


def _render_text(text: str, ctx: dict[str, str], url: bool) -> str:
    parts = _split(text, url)
    out = [parts[0]]
    for run in _runs(parts, url):
        prev = None
        for k in run:
            val = _value(parts[2 * k + 1], ctx, url)
            if not val:
                continue
            if prev is not None:
                out.append(parts[2 * prev + 2])     # the separator after the last item shown
            out.append(val + _ONE_MARK if val == "1" and not url else val)
            prev = k
        out.append(parts[2 * run[-1] + 2])          # the text after the list
    return "".join(out)


def _emit(node: list, ctx: dict[str, str], url: bool) -> str:
    out = []
    for part in node:
        if isinstance(part, list):
            if not _group_drops(part, ctx, url):
                out.append(_emit(part, ctx, url))
        else:
            out.append(_render_text(part, ctx, url))
    return "".join(out)


def render(template: str, ctx: dict[str, str], url: bool = False) -> str:
    """Render `template`. With url=True, values are URL-encoded (for buttons)."""
    if not template:
        return ""
    out = _emit(_parse(template), ctx, url)
    if not url:
        out = _SPACES.sub(" ", out)
        out = _ONE_COUNT.sub(lambda m: m.group(0)[:-1], out).replace(_ONE_MARK, "")
        out = _EDGES.sub("", out)
    return out.strip()


def problems(template: str) -> list[str]:
    """What in a template probably isn't what the user meant, as sentences for
    the settings window. render() copes with all of it; this makes it visible."""
    if not template:
        return []
    wj = "\u2060"       # word joiner: keeps "][" / "}{" from wrapping apart
    out = []
    for name in dict.fromkeys(_FIELD.findall(template)):
        if name not in KNOWN_FIELDS:
            out.append(f"{{{name}}} isn't a field.")
    rest = _FIELD.sub("", template)
    if "}{" in rest:
        out.append(f'"}}{wj}{{" is ignored. Did you mean "]{wj}["?')
    elif "{" in rest or "}" in rest:
        out.append('A stray "{" or "}" is ignored.')
    depth = unopened = 0
    for ch in template:
        if ch == "[":
            depth += 1
        elif ch == "]":
            if depth:
                depth -= 1
            else:
                unopened += 1
    if depth:
        out.append('A "[" is never closed.')
    if unopened:
        out.append('A "]" has no "[" before it.')
    return out
