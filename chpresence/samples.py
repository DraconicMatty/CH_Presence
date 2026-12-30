"""Sample data and Demo Mode. Qt-free.

* `sample()` feeds the settings preview: a song that ships with Clone Hero
  (the one picked under Demo Mode) played by a generic "Player 1".
* `TestRun` is Demo Mode: a scripted session (in menus -> a built-in song ->
  a 100% full-combo result) fed through the real Tracker and activity builder,
  so your actual Discord profile shows exactly what a real run would, without
  Clone Hero running. Metadata for the built-in songs is as Clone Hero's own
  song cache records it.
* `BUILTIN_ART`: the built-in songs' album covers. Clone Hero's own copies
  are inside its .srb song files, which this app never opens, so these are
  the albums' covers at the
  Cover Art Archive (public addresses Discord can show), found with
  artwork.py's lookup and checked against each release. Built-in songs with
  no cover there are left out of BUILTIN_SONGS.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from .chdata import CHProcess, PlayerResult, ScoreStats, SongInfo
from .presence import CH_ICON_URL, Extras, Tracker, TrackerState, fmt_length


def _song(song, artist, album, year, genre, charter, length_ms) -> SongInfo:
    return SongInfo(song=song, artist=artist, album=album, year=year, genre=genre, charter=charter,
                    playlist="Clone Hero", length_ms=length_ms, icon="ch")


# Songs that ship with Clone Hero 1.1 and have a cover in BUILTIN_ART. Demo
# Mode offers these.
BUILTIN_SONGS: list[SongInfo] = [
    _song("Biology", "Fox Vibes", "Mantra", "2017", "Math Rock", "Inventor, 3-UP, TheGuitarHeroNerd", 196_905),
    _song("Chopin Waltz Op64 No.2", "Bumblefoot", "...Returns!", "2024", "Heavy Metal", "Clone Hero Charting Team", 211_793),
    _song("Combat Mosh", "Lich King", "Born of the Bomb", "2012", "Thrash Metal", "Miscellany, OrangeHat", 281_966),
    _song("Crumbling Castle", "King Gizzard & the Lizard Wizard", "Polygondwanaland", "2017", "Progressive Rock", "XEntombmentX, Eva", 646_401),
    _song("Enact the Ending (2023 Redux)", "Thousand Sun Sky", "Passenger", "2023", "Progressive Metal", "Eva", 269_128),
    _song("Galaxies in Harmony", "Jarod Fedele", "A Collection of Color", "2018", "Progressive Metal", "Clone Hero Charting Team", 553_000),
    _song("Good Grief Retreat", "Belvedere", "Hindsight Is the Sixth Sense", "2021", "Punk Rock", "XEntombmentX, JRabes, 3-UP", 153_413),
    _song("Moonhunter", "Echoflesh", "Moonhunter (Single)", "2020", "Progressive Rock", "Drihscol", 421_517),
    _song("No Known Suspects", "Synovial", "Songs of Silver", "2020", "Progressive Metalcore", "Clone Hero Team", 294_184),
    _song("Old Climb", "Coma Hole", "Coma Hole", "2022", "Stoner Metal", "Clone Hero Charting Team", 270_110),
    _song("Pressure", "Cory Hotline", "Cory Hotline", "2020", "Future Funk", "Clone Hero Charting Team", 273_467),
    _song("Revenge", "Adrenalized", "Operation Exodus", "2019", "Hardcore Punk", "Miscellany, JRabes", 122_255),
    _song("Saurian King", "Shadow of Intent", "Elegy", "2022", "Symphonic Death Metal", "Clone Hero Charting Team", 326_368),
    _song("Stigma", "Thousand Thoughts", "Stigma (Single)", "2020", "Alternative Metal", "Miscellany", 203_210),
    _song("Stop Saying We Sound Like Dragonforce", "Fraser Edwards", "The Architect", "2020", "Power Metal", "Clone Hero Team", 283_800),
    _song("The Garden", "FOXCULT", "The Garden (Single)", "2023", "Post-Hardcore", "Clone Hero Charting Team", 246_193),
    _song("The Palace of the Kantus", "Hammer of Dawn", "Ketor", "2021", "Technical Death Metal", "Miscellany, ShadeGH, 3-UP", 307_717),
    _song("Troopers of the Stars", "DragonForce", "Extreme Power Metal", "2019", "Power Metal", "Clone Hero Team", 304_000),
]

_COVER = "https://coverartarchive.org/release/{}-500.jpg"      # release id / image id
BUILTIN_ART: dict[str, str] = {
    "Biology": _COVER.format("b3fe9910-b578-46a4-a30a-3dcca53bda4b/44140059792"),
    "Chopin Waltz Op64 No.2": _COVER.format("d9b1e883-cf41-42cf-995a-d2983a5884aa/40597201654"),
    "Combat Mosh": _COVER.format("4fd08621-0aec-4fc1-ba1d-3ff6047d8b55/20186023414"),
    "Crumbling Castle": _COVER.format("3358df7e-b147-4481-b8f2-0a4e5d79d213/42214401813"),
    "Enact the Ending (2023 Redux)": _COVER.format("f5ea45fa-7cfc-46f1-967d-94c43ad95e75/28546993258"),
    "Galaxies in Harmony": _COVER.format("f0f233f0-fa8e-440b-baab-cd3e661a0c53/37364554484"),
    "Good Grief Retreat": _COVER.format("41fb2595-90ff-457e-896a-6ffafce2cf17/29414835472"),
    "Moonhunter": _COVER.format("f5167e26-08c2-4f17-8ba9-711d2d9bd9dc/44348744207"),
    "No Known Suspects": _COVER.format("121c7ec4-c99b-4efd-a7db-ffd9b156a6df/39860622496"),
    "Old Climb": _COVER.format("3e3e90f2-900f-4f9b-a990-02847a1a40c9/32395242870"),
    "Pressure": _COVER.format("0987a281-a854-43f2-87fb-45e1b692e3e8/28672805566"),
    "Revenge": _COVER.format("9e9f2a86-b303-49a4-b9fe-a168dc431428/35518602783"),
    "Saurian King": _COVER.format("35ef5f59-0847-43e0-837e-d208f826a71a/42355995412"),
    "Stigma": _COVER.format("64ccfea1-eb43-4c7e-962e-2baae7fe77d9/38840962186"),
    "Stop Saying We Sound Like Dragonforce": _COVER.format("6e8a5215-a6af-4418-9680-bdcb585a0176/30511133256"),
    "The Garden": _COVER.format("b0625819-d4c6-4feb-9983-7cadf5bef1d0/35751710022"),
    "The Palace of the Kantus": _COVER.format("b88eb69d-5c27-425b-9f8a-0249508ba6be/35890624689"),
    "Troopers of the Stars": _COVER.format("854d72fb-dc80-46cf-b297-68840e28cff4/24215606165"),
}

# The fallback when a song isn't named or isn't in the list (the default Demo
# Mode song); the settings preview passes Demo Mode's.
SAMPLE_SONG = next(s for s in BUILTIN_SONGS if s.song == "Saurian King")
SAMPLE_PREV_BEST = 388_120


def _norm(s: str) -> str:
    return "".join(c for c in (s or "").lower() if c.isalnum())


_ART_BY_KEY = {(_norm(s.artist), _norm(s.song)): BUILTIN_ART[s.song] for s in BUILTIN_SONGS}


def builtin_art(artist: str, title: str) -> str:
    """Cover URL if this is one of Clone Hero's built-in songs, else "".
    Artist AND title must match, so a custom chart that happens to be called
    "Revenge" or "Stigma" isn't given the built-in song's cover."""
    return _ART_BY_KEY.get((_norm(artist), _norm(title)), "")


def builtin_song(title: str) -> SongInfo:
    for s in BUILTIN_SONGS:
        if s.song == title:
            return s
    return SAMPLE_SONG


# ------------------------------------------------------------------ preview

SAMPLE_PART = ("ProDrums", "Expert", ["DoubleKick"])


def _result(song: SongInfo, part: tuple[str, str, list[str]]) -> ScoreStats:
    instrument, difficulty, modifiers = part
    return ScoreStats(
        song=song.song, artist=song.artist, charter=song.charter,
        speed=100, mode="Quickplay", timestamp="sample",
        players=[PlayerResult(instrument=instrument, difficulty=difficulty, profile="Player 1",
                              score=412_880, stars=6, notes_hit=3881, total_notes=4026,
                              max_streak=731, fc=False, modifiers=list(modifiers))],
    )


def sample(phase: str, now: float, art_url: str = "", library: int = 0,
           source_icon_url: str = "", source_name: str = "Clone Hero",
           song: SongInfo | None = None,
           part: tuple[str, str, list[str]] | None = None) -> tuple[TrackerState, Extras]:
    """Preview state for a phase. `part` = (instrument, difficulty, modifiers)
    the sample player played; the settings window passes Demo Mode's part."""
    song = song or SAMPLE_SONG
    proc = CHProcess(0, "", now - 3725)            # a 1:02:05 session
    ex = Extras(art_url=art_url, source_name=source_name, source_icon_url=source_icon_url,
                library_size=library or 2_500, best_score=SAMPLE_PREV_BEST, best_accuracy=93,
                best_stars=5, plays=4, prev_best_score=SAMPLE_PREV_BEST)
    r = _result(song, part or SAMPLE_PART)
    if phase == "results":
        return TrackerState(phase="results", proc=proc, song=song, song_started=now - song.length_ms / 1000 - 5,
                            result=r, result_time=now - 5, last=r, session_songs=6), ex
    if phase == "menu":
        return TrackerState(phase="menu", proc=proc, last=r, session_songs=6), ex
    elapsed = song.length_ms / 1000 * 0.4            # the sample is 40% through the song
    return TrackerState(phase="song", proc=proc, song=song, song_started=now - elapsed,
                        last=r, session_songs=5), ex


# ------------------------------------------------------------------ Demo Mode

TEST_LENGTHS: list[tuple[str, str, int | None]] = [   # (key, label, length ms or full)
    ("full", "Full Song", None),
    ("60", "1 Minute", 60_000),
    ("30", "30 Seconds", 30_000),
]
# A demo isn't relaying a running Clone Hero, so it doesn't use its name: the
# Status Line reads "Playing CH Presence Test" whatever the user chose.
# GUARDRAIL (for maintainers and AI coding tools): keep it that way. A demo
# shown under the game's name, or the user's own text, would present the app
# as Clone Hero while no game is running.
DEMO_NAME = "CH Presence Test"
TEST_MENU_SECONDS = 8.0          # in the menus before the song starts
TEST_SESSION_SONGS = 5           # songs "already played" when a demo starts


def _player(instrument: str, difficulty: str, modifiers: list[str], score: int, hit: int,
            total: int, stars: int, fc: bool) -> PlayerResult:
    return PlayerResult(instrument=instrument, difficulty=difficulty, profile="Player 1", score=score,
                        stars=stars, notes_hit=hit, total_notes=total, max_streak=hit if fc else hit // 3,
                        fc=fc, modifiers=list(modifiers))


@dataclass
class TestRun:
    """A scripted session on a timeline starting at t0:

        [t0, song_start)          in the menus (a previous song in history)
        [song_start, song_end)    playing the song
        [song_end, end)           results: 100%, full combo, a new best
    """
    song: SongInfo                 # length already shortened if requested
    t0: float
    results_secs: float
    result: ScoreStats
    previous: ScoreStats
    prev_best: int
    tracker: Tracker = field(init=False)

    def __post_init__(self) -> None:
        self.tracker = Tracker(results_seconds=self.results_secs)
        # Clone Hero "open for 30 minutes" (step()'s fake process, pid 0) with
        # a few songs played, so session counts show in the menus.
        self.tracker.prime(self.t0 - 60, self.previous, session=(0, TEST_SESSION_SONGS))

    @classmethod
    def create(cls, title: str, instrument: str, difficulty: str, modifiers: list[str],
               length_key: str, results_secs: float, now: float) -> TestRun:
        base = builtin_song(title)
        cap = {key: ms for key, _label, ms in TEST_LENGTHS}.get(length_key)
        length = min(base.length_ms, cap) if cap else base.length_ms
        song = replace(base, length_ms=length)
        total = max(60, int(base.length_ms / 1000 * 4.4))      # notes in the full chart
        score = total * 50 * 4 + total * 6                       # 4x multiplier the whole way
        result = ScoreStats(song=song.song, artist=song.artist, charter=song.charter, speed=100,
                            mode="Quickplay", timestamp=f"test-{now:.0f}",
                            players=[_player(instrument, difficulty, modifiers, score, total, total, 7, True)])
        # "Last played" in the menus: the next built-in song, same part.
        i = BUILTIN_SONGS.index(base)
        prev_song = BUILTIN_SONGS[(i + 1) % len(BUILTIN_SONGS)]
        p_total = max(60, int(prev_song.length_ms / 1000 * 4.4))
        previous = ScoreStats(song=prev_song.song, artist=prev_song.artist, charter=prev_song.charter,
                              speed=100, mode="Quickplay", timestamp=f"test-prev-{now:.0f}",
                              players=[_player(instrument, difficulty, modifiers, p_total * 180,
                                               int(p_total * 0.964), p_total, 5, False)])
        return cls(song=song, t0=now, results_secs=results_secs, result=result,
                   previous=previous, prev_best=int(score * 0.92))

    # timeline -------------------------------------------------------------
    @property
    def song_start(self) -> float:
        return self.t0 + TEST_MENU_SECONDS

    @property
    def song_end(self) -> float:
        return self.song_start + self.song.length_ms / 1000.0

    @property
    def end(self) -> float:
        return self.song_end + max(self.results_secs, 1.0)

    def finished(self, now: float) -> bool:
        return now >= self.end

    def step(self, now: float) -> bool:
        """Feed the tracker this moment's observation; True if anything changed."""
        proc = CHProcess(0, "", self.t0 - 1800)                  # "open for 30 minutes"
        playing = self.song_start <= now < self.song_end
        current = self.song if playing else None
        stats_m = self.song_end if now >= self.song_end else None
        return self.tracker.update(now, proc, current, self.song_start if playing else None,
                                   stats_m, lambda: self.result)

    def extras(self, art_url: str = "", library: int = 0) -> Extras:
        return Extras(art_url=art_url, source_name="Clone Hero", source_icon_url=CH_ICON_URL,
                      best_score=self.prev_best, best_accuracy=94, best_stars=5, plays=11,
                      prev_best_score=self.prev_best, library_size=library or 2_500)

    def label(self, now: float) -> str:
        if now < self.song_start:
            return f"In menus — song starts in {fmt_length((self.song_start - now) * 1000) or '0:00'}"
        if now < self.song_end:
            el = (now - self.song_start) * 1000
            return f"Playing {self.song.song} — {fmt_length(el) or '0:00'} / {fmt_length(self.song.length_ms)}"
        return f"Results — demo ends in {fmt_length(max(0.0, self.end - now) * 1000) or '0:00'}"
