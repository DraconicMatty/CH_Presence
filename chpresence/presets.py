"""Ready-made choices for each line of the card. Qt-free.

The Card page's Text tabs show each line as a dropdown of nine presets plus "Custom…",
which reveals the template editor (templates.py syntax). Presets ARE templates,
so settings keep storing a plain template string: picking a preset writes its
template, and a saved template that matches a preset shows as that preset.

The first preset of each line is that line's default (config.DEFAULTS). When a
preset's template changes, add the old text to config's upgrade tables so
settings that used it follow along.
"""
from __future__ import annotations

CUSTOM = "Custom…"

PART = "[{difficulty} · {instrument} · {modifiers}]"        # Expert · Pro Drums · 2x Kick
# Last Played: Stigma · 96.4% (Expert · Pro Drums · 2x Kick). The part is its
# own group, so hiding the part doesn't take the whole line with it.
LAST_PLAYED = "[Last Played: {last_song} · {last_accuracy}[ ({difficulty} · {instrument} · {modifiers})]]"
# Played 12 times. Best result: 93% · ★★★★★ · 388,120. Each half hides on its
# own, so a first play shows nothing instead of an empty sentence. Discord
# wraps a hover this long, and without brackets the break falls after the colon.
SONG_HOVER = "[Played {plays} times.][ Best result: {best_accuracy} · {best_stars} · {best_score}]"
RESULTS_HOVER = "[Full stats: {accuracy} · {stars} · {score}]"      # Full stats: 96.4% · ★★★★★ · 423,240

# The Status Line's default: the game's name. The app always sends a name,
# since the setup steps have the user call their Discord application
# "CH Presence", and a card without a name would show that.
GAME_NAME = "Clone Hero"
GAME_NAME_CHOICE = (GAME_NAME, GAME_NAME)

# (setting key) -> [(label, template)], exactly nine each.
PRESETS: dict[str, list[tuple[str, str]]] = {
    # ------------------------------------------------------------ playing a song
    "song.name": [
        GAME_NAME_CHOICE,
        ("Song – Artist", "{song} – {artist}"),
        ("Song", "{song}"),
        ("Artist – Song", "{artist} – {song}"),
        ("Song by Artist", "{song} by {artist}"),
        ("Clone Hero: Song", "Clone Hero: {song}"),
        ("Clone Hero · Instrument", "Clone Hero[ · {instrument}]"),
        ("Artist", "{artist}"),
        ("Song · Difficulty · Instrument", "{song}[ · {difficulty} · {instrument}]"),
    ],
    "song.details": [
        ("Song – Artist", "{song} – {artist}"),
        ("Song", "{song}"),
        ("Artist – Song", "{artist} – {song}"),
        ("Song (Year)", "{song}[ ({year})]"),
        ("Song – Album", "{song}[ – {album}]"),
        ("Song · Difficulty · Instrument", "{song}[ · {difficulty} · {instrument}]"),
        ("Song · Progress %", "{song}[ · {progress}]"),
        ("Song · Elapsed / Total", "{song}[ · {time}]"),
        ("Song · Previous Best", "{song}[ · Best {best_accuracy}]"),
    ],
    "song.state": [
        ("Difficulty · Instrument · Modifiers", PART),
        ("Artist · Difficulty · Instrument", "{artist}[ · {difficulty} · {instrument}]"),
        ("Artist", "{artist}"),
        ("By Artist", "by {artist}"),
        ("Artist · Album", "{artist}[ · {album}]"),
        ("Difficulty · Instrument", "[{difficulty} · {instrument}]"),
        ("Artist · Progress %", "{artist}[ · {progress}]"),
        ("Elapsed / Total", "[{time}]"),
        ("Previous Best", "[Best {best_accuracy}][ · {best_score} pts]"),
    ],
    "song.large_text": [
        ("Album (Year)", "[{album}][ ({year})]"),
        ("Album", "[{album}]"),
        ("Album · Genre", "[{album}][ · {genre}]"),
        ("Charted by Charter", "[Charted by {charter}]"),
        ("Source Game or Pack", "[{source}]"),
        ("Genre · Year", "[{genre}][ · {year}]"),
        ("Song Length", "[Length {length}]"),
        ("Times Played", "[Played {plays} Times]"),
        ("Previous Best", "[Best {best_accuracy}][ · {best_stars}]"),
    ],
    "song.small_text": [
        ("Times Played. Best Result: Accuracy · Stars · Score", SONG_HOVER),
        ("Instrument · Difficulty · Modifiers · Best",
         "[{instrument}][ · {difficulty}][ · {modifiers}][ · Best {best_accuracy}]"),
        ("Instrument · Difficulty", "[{instrument}][ · {difficulty}]"),
        ("Difficulty · Instrument", "[{difficulty} · {instrument}]"),
        ("Instrument", "[{instrument}]"),
        ("Modifiers", "[{modifiers}]"),
        ("Previous Best", "[Best {best_accuracy}][ · {best_score} pts]"),
        ("Profile Name", "[{profile}]"),
        ("Source Game or Pack", "[{source}]"),
    ],
    # ------------------------------------------------------------ results
    "results.name": [
        GAME_NAME_CHOICE,
        ("Song – Artist", "{song} – {artist}"),
        ("Song", "{song}"),
        ("Artist – Song", "{artist} – {song}"),
        ("Clone Hero: Song", "Clone Hero: {song}"),
        ("Song · Accuracy", "{song}[ · {accuracy}]"),
        ("Song · Stars", "{song}[ · {stars}]"),
        ("Song · FC", "{song}[ · {fc}]"),
        ("Clone Hero · Accuracy", "Clone Hero[ · {accuracy}]"),
    ],
    "results.details": [
        ("Song – Artist", "{song} – {artist}"),
        ("Song", "{song}"),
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
        ("Accuracy · Stars · FC · New Best", "[{accuracy}][ · {stars}][ · {fc}][ · {new_best}]"),
        ("Accuracy · Stars", "[{accuracy}][ · {stars}]"),
        ("Score · Accuracy", "[{score} pts][ · {accuracy}]"),
        ("Accuracy · Notes Hit", "[{accuracy}][ · {notes} Notes]"),
        ("Stars · FC", "[{stars}][ · {fc}]"),
        ("Score · New Best (+Margin)", "[{score} pts][ · {new_best}][ {best_delta}]"),
        ("Difficulty · Instrument · Accuracy", "[{difficulty} · {instrument}][ · {accuracy}]"),
        ("Accuracy · Best Streak", "[{accuracy}][ · {streak} Streak]"),
    ],
    "results.small_text": [
        ("Full Stats: Accuracy · Stars · Score", RESULTS_HOVER),
        ("Accuracy · Stars", "[{accuracy}][ · {stars}]"),
        ("Instrument · Difficulty · Score", "[{instrument} · {difficulty}][ · {score} pts]"),
        ("Instrument · Difficulty", "[{instrument}][ · {difficulty}]"),
        ("Score", "[{score} pts]"),
        ("Notes Hit", "[{notes} Notes]"),
        ("Best Streak", "[Best Streak {streak}]"),
        ("Modifiers", "[{modifiers}]"),
        ("New Best (+Margin)", "[{new_best}][ {best_delta}]"),
    ],
    # ------------------------------------------------------------ in the menus
    "menu.name": [
        GAME_NAME_CHOICE,
        ("Clone Hero: In Menus", "Clone Hero: In Menus"),
        ("Clone Hero (Choosing a Song)", "Clone Hero (Choosing a Song)"),
        ("Clone Hero · N Songs", "Clone Hero[ · {library} Songs]"),
        ("Clone Hero · Session Time", "Clone Hero[ · {session_time}]"),
        ("Clone Hero · Songs Played", "Clone Hero[ · {session_songs} Songs Played]"),
        ("Clone Hero · Last Song", "Clone Hero[ · Last: {last_song}]"),
        ("Clone Hero · Difficulty · Instrument", "Clone Hero[ · {difficulty} · {instrument}]"),
        ("Clone Hero · Profile", "Clone Hero[ · {profile}]"),
    ],
    "menu.details": [
        ("Choosing Song (N Plays This Session)", "Choosing Song[ ({session_songs} Plays This Session)]"),
        ("Choosing Song (Previous: Song)", "Choosing Song[ (Previous: {last_song})]"),
        ("Browsing Song Library", "Browsing Song Library"),
        ("In the Menus", "In the Menus"),
        ("Picking a Song", "Picking a Song"),
        ("Browsing N Songs", "Browsing [{library} ]Songs"),
        ("In the Menus · Songs Played", "In the Menus[ · {session_songs} Songs Played]"),
        ("In the Menus · Session Time", "In the Menus[ · {session_time}]"),
        ("Last Played: Song", "[Last Played: {last_song}]"),
    ],
    "menu.state": [
        ("Difficulty · Instrument · Modifiers", PART),
        ("Last Played: Song · Accuracy", "[Last Played: {last_song}][ · {last_accuracy}]"),
        ("Last Played: Song", "[Last Played: {last_song}]"),
        ("Last: Song – Artist", "[Last: {last_song}][ – {last_artist}]"),
        ("Songs This Session", "[{session_songs} Songs This Session]"),
        ("Session Time", "[Session {session_time}]"),
        ("Library Size", "[{library} Songs in the Library]"),
        ("Last Score", "[Last Score: {last_score}]"),
        ("Nothing", ""),
    ],
    "menu.large_text": [
        ("Last Played: Song · Accuracy (Difficulty · Instrument · Modifiers)", LAST_PLAYED),
        ("Songs Played This Session", "[{session_songs} Songs Played This Session]"),
        ("Clone Hero · N Songs", "Clone Hero[ · {library} Songs]"),
        ("Clone Hero", "Clone Hero"),
        ("Time in Clone Hero", "[In Clone Hero for {session_time}]"),
        ("Last Played: Song", "[Last Played: {last_song}]"),
        ("Last Score", "[Last Score: {last_score}]"),
        ("Profile Name", "[{profile}]"),
        ("Nothing", ""),
    ],
}


def index_of(key: str, template: str) -> int:
    """Preset index for a saved template, or len(presets), meaning Custom."""
    choices = PRESETS.get(key, [])
    for index, (_label, preset) in enumerate(choices):
        if preset == (template or ""):
            return index
    return len(choices)
