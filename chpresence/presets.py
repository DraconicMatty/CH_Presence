"""Ready-made choices for each line of the card. Qt-free.

The card builder shows each line as a dropdown of nine presets plus "Custom...",
which reveals the template editor (templates.py syntax). Presets ARE templates,
so settings keep storing a plain template string: picking a preset writes its
template, and a saved template that matches a preset shows as that preset.

The first preset of each line is that line's default (config.DEFAULTS).
"""
from __future__ import annotations

CUSTOM = "Custom…"

# (setting key) -> [(label, template)] — exactly nine each.
PRESETS: dict[str, list[tuple[str, str]]] = {
    # ------------------------------------------------------------ in a song
    "song.details": [
        ("Song", "{song}"),
        ("Song – Artist", "{song} – {artist}"),
        ("Artist – Song", "{artist} – {song}"),
        ("Song (Year)", "{song}[ ({year})]"),
        ("Song – Album", "{song}[ – {album}]"),
        ("Song · Difficulty · Instrument", "{song}[ · {difficulty} · {instrument}]"),
        ("Song · Progress %", "{song}[ · {progress}]"),
        ("Song · Elapsed / total", "{song}[ · {time}]"),
        ("Song · Previous best", "{song}[ · Best {best_accuracy}]"),
    ],
    "song.state": [
        ("Difficulty · Instrument · Modifiers", "[{difficulty} · {instrument} · {modifiers}]"),
        ("Artist · Difficulty · Instrument", "{artist}[ · {difficulty} · {instrument}]"),
        ("Artist", "{artist}"),
        ("by Artist", "by {artist}"),
        ("Artist · Album", "{artist}[ · {album}]"),
        ("Difficulty · Instrument", "[{difficulty} · {instrument}]"),
        ("Artist · Progress %", "{artist}[ · {progress}]"),
        ("Elapsed / total", "[{time}]"),
        ("Previous best", "[Best {best_accuracy}][ · {best_score} pts]"),
    ],
    "song.large_text": [
        ("Album (Year)", "[{album}][ ({year})]"),
        ("Album", "[{album}]"),
        ("Album · Genre", "[{album}][ · {genre}]"),
        ("Charted by …", "[Charted by {charter}]"),
        ("Source game / pack", "[{source}]"),
        ("Genre · Year", "[{genre}][ · {year}]"),
        ("Song length", "[Length {length}]"),
        ("Times played", "[Played {plays} times]"),
        ("Previous best", "[Best {best_accuracy}][ · {best_stars}]"),
    ],
    "song.small_text": [
        ("Instrument · Difficulty · Modifiers · Best",
         "[{instrument}][ · {difficulty}][ · {modifiers}][ · Best {best_accuracy}]"),
        ("Instrument · Difficulty", "[{instrument}][ · {difficulty}]"),
        ("Difficulty · Instrument", "[{difficulty} · {instrument}]"),
        ("Instrument", "[{instrument}]"),
        ("Modifiers", "[{modifiers}]"),
        ("Previous best", "[Best {best_accuracy}][ · {best_score} pts]"),
        ("Instrument · Speed", "[{instrument}][ · {speed}]"),
        ("Profile name", "[{profile}]"),
        ("Source game / pack", "[{source}]"),
    ],
    # ------------------------------------------------------------ results
    "results.details": [
        ("Song", "{song}"),
        ("Song – Artist", "{song} – {artist}"),
        ("Finished Song", "Finished {song}"),
        ("Results: Song", "Results: {song}"),
        ("Song · Accuracy", "{song}[ · {accuracy}]"),
        ("Song · Stars", "{song}[ · {stars}]"),
        ("Song · FC", "{song}[ · {fc}]"),
        ("Artist – Song", "{artist} – {song}"),
        ("Song · Score", "{song}[ · {score} pts]"),
    ],
    "results.state": [
        ("Result: Accuracy (Difficulty · Instrument · Modifiers)",
         "Result: [{accuracy} ({difficulty} · {instrument} · {modifiers})]"),
        ("Accuracy · Stars · FC · New best", "[{accuracy}][ · {stars}][ · {fc}][ · {new_best}]"),
        ("Accuracy · Stars", "[{accuracy}][ · {stars}]"),
        ("Score · Accuracy", "[{score} pts][ · {accuracy}]"),
        ("Accuracy · Notes hit", "[{accuracy}][ · {notes} notes]"),
        ("Stars · FC", "[{stars}][ · {fc}]"),
        ("Score · New best (+margin)", "[{score} pts][ · {new_best}][ {best_delta}]"),
        ("Difficulty · Instrument · Accuracy", "[{difficulty} · {instrument}][ · {accuracy}]"),
        ("Accuracy · Best streak", "[{accuracy}][ · {streak} streak]"),
    ],
    "results.small_text": [
        ("Accuracy · Stars", "[{accuracy}][ · {stars}]"),
        ("Instrument · Difficulty · Score", "[{instrument} · {difficulty}][ · {score} pts]"),
        ("Instrument · Difficulty", "[{instrument}][ · {difficulty}]"),
        ("Score", "[{score} pts]"),
        ("Notes hit", "[{notes} notes]"),
        ("Best streak", "[Best streak {streak}]"),
        ("Modifiers", "[{modifiers}]"),
        ("Game mode", "[{mode}]"),
        ("New best (+margin)", "[{new_best}][ {best_delta}]"),
    ],
    # ------------------------------------------------------------ browsing
    "menu.details": [
        ("Choosing Song (N Plays This Session)", "Choosing Song[ ({session_songs} Plays This Session)]"),
        ("Choosing Song (Previous: Song)", "Choosing Song[ (Previous: {last_song})]"),
        ("Browsing Song Library", "Browsing Song Library"),
        ("In the menus", "In the menus"),
        ("Picking a song", "Picking a song"),
        ("Browsing N songs", "Browsing [{library} ]songs"),
        ("In the menus · songs played", "In the menus[ · {session_songs} songs played]"),
        ("In the menus · session time", "In the menus[ · {session_time}]"),
        ("Last played: Song", "[Last played: {last_song}]"),
    ],
    "menu.state": [
        ("Difficulty · Instrument · Modifiers", "[{difficulty} · {instrument} · {modifiers}]"),
        ("Last played: Song · Accuracy", "[Last played: {last_song}][ · {last_accuracy}]"),
        ("Last played: Song", "[Last played: {last_song}]"),
        ("Last: Song – Artist", "[Last: {last_song}][ – {last_artist}]"),
        ("Songs this session", "[{session_songs} songs this session]"),
        ("Session time", "[Session {session_time}]"),
        ("Library size", "[{library} songs in the library]"),
        ("Last score", "[Last score: {last_score}]"),
        ("Nothing", ""),
    ],
    "menu.large_text": [
        ("Songs played this session", "[{session_songs} songs played this session]"),
        ("Clone Hero · N songs", "Clone Hero[ · {library} songs]"),
        ("Clone Hero", "Clone Hero"),
        ("N songs", "[{library} songs]"),
        ("Time in Clone Hero", "[In Clone Hero for {session_time}]"),
        ("Last played", "[Last played: {last_song}]"),
        ("Last score", "[Last score: {last_score}]"),
        ("Profile name", "[{profile}]"),
        ("Nothing", ""),
    ],
}


def index_of(key: str, template: str) -> int:
    """Preset index for a saved template, or len(presets) (= Custom)."""
    items = PRESETS.get(key, [])
    for i, (_label, tpl) in enumerate(items):
        if tpl == (template or ""):
            return i
    return len(items)
