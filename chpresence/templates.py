"""Tiny template language for presence text.

    {field}        replaced by the field's value
    [ ... ]        optional group: dropped entirely unless EVERY {field} inside
                   it has a value. Lets "{artist}[ · {difficulty}]" degrade to
                   just the artist when the difficulty isn't known, with no
                   dangling separator. Groups nest: in
                   "[{difficulty} · {instrument}[ · {modifiers}]]" only the
                   inner group drops when there are no modifiers.

Unknown field names are left as typed ("{sogn}") so a typo is visible in the
preview instead of silently vanishing. A bracket without a partner is kept as
plain text.
"""
from __future__ import annotations

import re
from urllib.parse import quote_plus

# (group, field, description) for the settings window's field picker.
# "live" fields change while you play and are re-sent every few seconds.
FIELDS: list[tuple[str, str, str]] = [
    ("Song", "song", "Song title"),
    ("Song", "artist", "Artist"),
    ("Song", "album", "Album"),
    ("Song", "year", "Year"),
    ("Song", "genre", "Genre"),
    ("Song", "charter", "Charter"),
    ("Song", "playlist", "Playlist / setlist"),
    ("Song", "source", "Source game/pack, e.g. Rock Band 3 DLC"),
    ("Song", "length", "Song length, e.g. 4:56"),
    ("Progress (live)", "time", "Elapsed / total, e.g. 1:23 / 4:56"),
    ("Progress (live)", "progress", "Percent through the song, e.g. 28%"),
    ("Progress (live)", "elapsed", "Time elapsed, e.g. 1:23"),
    ("Progress (live)", "remaining", "Time left, e.g. 3:33"),
    ("Your part", "instrument", "Instrument, e.g. Pro Drums"),
    ("Your part", "difficulty", "Difficulty, e.g. Expert"),
    ("Your part", "modifiers", "Modifiers, e.g. 2x Kick"),
    ("Your part", "speed", "Song speed, only when not 100%, e.g. 75%"),
    ("Your part", "profile", "Profile name"),
    ("Previous best", "best_accuracy", "Your saved best %, e.g. 97%"),
    ("Previous best", "best_score", "Your saved best score, e.g. 412,880"),
    ("Previous best", "best_stars", "Your saved best stars, e.g. ★★★★★"),
    ("Previous best", "plays", "Times you've played this song"),
    ("Results", "accuracy", "Notes hit %, e.g. 98.2%"),
    ("Results", "score", "Score, e.g. 436,120"),
    ("Results", "stars", "Stars as ★★★★★"),
    ("Results", "stars_n", "Stars as a number"),
    ("Results", "fc", "\"FC\" on a full combo"),
    ("Results", "new_best", "\"New best!\" when you beat your saved best"),
    ("Results", "best_delta", "How much you beat it by, e.g. +23,240"),
    ("Results", "notes", "Notes hit / total, e.g. 992/1,029"),
    ("Results", "streak", "Best streak"),
    ("Results", "mode", "Game mode, e.g. Quickplay, Practice"),
    ("Session", "last_song", "Previous song"),
    ("Session", "last_artist", "Previous artist"),
    ("Session", "last_accuracy", "Previous song's notes hit %"),
    ("Session", "last_score", "Previous song's score"),
    ("Session", "session_songs", "Songs finished since Clone Hero started"),
    ("Session", "session_time", "Time since Clone Hero started (live)"),
    ("Session", "library", "Songs in your library, e.g. 15,213"),
]

_FIELD = re.compile(r"\{(\w+)\}")
_SPACES = re.compile(r"[ \t]{2,}")
# "1 songs played" -> "1 song played": counts come from fields, words from the
# template, so fix the one plural the presets and defaults produce.
_ONE_SONGS = re.compile(r"(?<![\d,.])1 songs\b")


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


def _fields_here(node: list) -> list[str]:
    """Field names directly in this group (not in nested groups)."""
    return [n for part in node if isinstance(part, str) for n in _FIELD.findall(part)]


def _sub_fields(text: str, ctx: dict[str, str], url: bool) -> str:
    def rep(m: re.Match) -> str:
        name = m.group(1)
        if name not in ctx:
            return m.group(0)
        val = ctx[name] or ""
        return quote_plus(val) if url else val
    return _FIELD.sub(rep, text)


def _emit(node: list, ctx: dict[str, str], url: bool) -> str:
    out = []
    for part in node:
        if isinstance(part, list):
            # a group needs every field written directly in it; nested
            # groups decide for themselves
            if any(not ctx.get(n) for n in _fields_here(part)):
                continue
            out.append(_emit(part, ctx, url))
        else:
            out.append(_sub_fields(part, ctx, url))
    return "".join(out)


def render(template: str, ctx: dict[str, str], url: bool = False) -> str:
    """Render `template`. With url=True, values are URL-encoded (for buttons)."""
    if not template:
        return ""
    out = _emit(_parse(template), ctx, url)
    if not url:
        out = _SPACES.sub(" ", out)
        out = _ONE_SONGS.sub("1 song", out)
    return out.strip()
