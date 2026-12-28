"""Tiny template language for presence text.

    {field}        replaced by the field's value
    [ ... ]        optional group: dropped entirely unless EVERY {field} inside
                   it has a value. Lets "{artist}[ · {difficulty}]" degrade to
                   just the artist when the difficulty isn't known, with no
                   dangling separator.

Unknown field names are left as typed ("{sogn}") so a typo is visible in the
preview instead of silently vanishing.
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

_GROUP = re.compile(r"\[([^\[\]]*)\]")
_FIELD = re.compile(r"\{(\w+)\}")
_SPACES = re.compile(r"[ \t]{2,}")


def _sub_fields(text: str, ctx: dict[str, str], url: bool) -> str:
    def rep(m: re.Match) -> str:
        name = m.group(1)
        if name not in ctx:
            return m.group(0)
        val = ctx[name] or ""
        return quote_plus(val) if url else val
    return _FIELD.sub(rep, text)


def render(template: str, ctx: dict[str, str], url: bool = False) -> str:
    """Render `template`. With url=True, values are URL-encoded (for buttons)."""
    if not template:
        return ""

    def group(m: re.Match) -> str:
        inner = m.group(1)
        names = _FIELD.findall(inner)
        if any(not ctx.get(n) for n in names):
            return ""
        return _sub_fields(inner, ctx, url)

    out = _GROUP.sub(group, template)
    out = _sub_fields(out, ctx, url)
    if not url:
        out = _SPACES.sub(" ", out)
    return out.strip()
