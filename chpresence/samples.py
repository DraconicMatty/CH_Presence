"""Sample data and Test Mode. Qt-free.

* `sample()` feeds the settings preview: a song that ships with Clone Hero
  (the one picked under Test Mode) played by a generic "Player 1".
* `TestRun` is Test Mode: a scripted session (browsing -> a built-in song ->
  a 100% full-combo result) fed through the real Tracker and activity builder,
  so your actual Discord profile shows exactly what a real run would, without
  Clone Hero running. Metadata for the built-in songs is as Clone Hero's own
  song cache records it.
* `BUILTIN_ART`: the built-in songs' official album covers. Clone Hero packs
  its own copies inside encrypted .srb files, so these are the releases'
  covers on the Deezer / Apple Music CDNs (public URLs Discord can show),
  each checked by hand against its album. Five songs have no release on
  either catalogue; they end up with the Clone Hero icon.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from .chdata import CHProcess, PlayerResult, ScoreStats, SongInfo
from .presence import CH_ICON_URL, Extras, Tracker, TrackerState, fmt_length


def _song(song, artist, album, year, genre, charter, length_ms) -> SongInfo:
    return SongInfo(song=song, artist=artist, album=album, year=year, genre=genre, charter=charter,
                    playlist="Clone Hero", length_ms=length_ms, icon="ch")


# Songs that ship with Clone Hero 1.1 (those with a recorded length).
BUILTIN_SONGS: list[SongInfo] = [
    _song("Biology", "Fox Vibes", "Mantra", "2017", "Math Rock", "Inventor, 3-UP, TheGuitarHeroNerd", 196_905),
    _song("Chopin Waltz Op64 No.2", "Bumblefoot", "...Returns!", "2024", "Heavy Metal", "Clone Hero Charting Team", 211_793),
    _song("Coalescence & Segmentation", "ExileLord", "Neural Noise", "2021", "Suffering", "ExileLord", 1_200_000),
    _song("Combat Mosh", "Lich King", "Born of the Bomb", "2012", "Thrash Metal", "Miscellany, OrangeHat", 281_966),
    _song("Crumbling Castle", "King Gizzard & the Lizard Wizard", "Polygondwanaland", "2017", "Progressive Rock", "XEntombmentX, Eva", 646_401),
    _song("Discovery", "?ternity", "Discovery", "2024", "Synthetic Metal", "Clone Hero Charting Team", 249_177),
    _song("Embrace", "APG", "This Brutal Addiction", "2007", "Alternative Metal", "XEntombmentX, Miscellany", 201_333),
    _song("Enact the Ending (2023 Redux)", "Thousand Sun Sky", "Passenger", "2023", "Progressive Metal", "Eva", 269_128),
    _song("Flamewall", "Camellia", "Tera I/O", "2020", "Symphonic Speed Metal", "Mintorment, Miscellany", 409_200),
    _song("Fool Around", "3-UP", "Winter Chip XVII", "2022", "Chiptune", "Clone Hero Charting Team", 168_569),
    _song("Galaxies in Harmony", "Jarod Fedele", "A Collection of Color", "2018", "Progressive Metal", "Clone Hero Charting Team", 553_000),
    _song("Gone (feat. Rasmus Bom Andersen)", "Jacob Rabin", "Crimson Epoch", "2020", "Progressive Metal", "JRabes", 313_715),
    _song("Good Grief Retreat", "Belvedere", "Hindsight Is the Sixth Sense", "2021", "Punk Rock", "XEntombmentX, JRabes, 3-UP", 153_413),
    _song("i ws nvr yr grlfrnd", "begin again", "Everything is changing", "2015", "Pop Punk", "Jaded, Miscellany", 231_027),
    _song("Moonhunter", "Echoflesh", "Moonhunter (Single)", "2020", "Progressive Rock", "Drihscol", 421_517),
    _song("No Known Suspects", "Synovial", "Songs of Silver", "2020", "Progressive Metalcore", "Clone Hero Team", 294_184),
    _song("Old Climb", "Coma Hole", "Coma Hole", "2022", "Stoner Metal", "Clone Hero Charting Team", 270_110),
    _song("Power On (feat. Charlie N Thompson & Nic Zayas)", "Alice Kane Wolf", "The Story So Far...", "2020", "Djent", "Clone Hero Charting Team", 174_413),
    _song("Pressure", "Cory Hotline", "Cory Hotline", "2020", "Future Funk", "Clone Hero Charting Team", 273_467),
    _song("Resurrection", "Pete Mathers", "Resurrection (Single)", "2024", "Metalcore", "Clone Hero Charting Team", 315_125),
    _song("Revenge", "Adrenalized", "Operation Exodus", "2019", "Hardcore Punk", "Miscellany, JRabes", 122_255),
    _song("Saurian King", "Shadow of Intent", "Elegy", "2022", "Symphonic Death Metal", "Clone Hero Charting Team", 326_368),
    _song("Stigma", "Thousand Thoughts", "Stigma (Single)", "2020", "Alternative Metal", "Miscellany", 203_210),
    _song("Stop Saying We Sound Like Dragonforce", "Fraser Edwards", "The Architect", "2020", "Power Metal", "Clone Hero Team", 283_800),
    _song("The Garden", "FOXCULT", "The Garden (Single)", "2023", "Post-Hardcore", "Clone Hero Charting Team", 246_193),
    _song("The Palace of the Kantus", "Hammer of Dawn", "Ketor", "2021", "Technical Death Metal", "Miscellany, ShadeGH, 3-UP", 307_717),
    _song("The Paranoia", "Sorrowfuse", "Up From Here", "2023", "Alternative", "Clone Hero Charting Team", 234_179),
    _song("Troopers of the Stars", "DragonForce", "Extreme Power Metal", "2019", "Power Metal", "Clone Hero Team", 304_000),
]

_DZ = "https://cdn-images.dzcdn.net/images/cover/{}/512x512-000000-80-0-0.jpg"
_AM = "https://is1-ssl.mzstatic.com/image/thumb/{}/512x512bb.jpg"
BUILTIN_ART: dict[str, str] = {
    "Biology": _DZ.format("cc0ab2d65912f8614bc8a63dd09e5f99"),
    "Chopin Waltz Op64 No.2": _DZ.format("bf4646ec33be2c0307c3be5f4a1ac564"),
    "Combat Mosh": _DZ.format("b0801b9d0271fb8f5ac8eb7f4379246e"),
    "Crumbling Castle": _DZ.format("e8d007ea23a71fb8b7f87be8b2869083"),
    "Embrace": _DZ.format("7dab46f305b2d9239149fab98841139d"),
    "Enact the Ending (2023 Redux)": _DZ.format("055eaaca31433f3a2fbcf9373c0228b9"),
    "Flamewall": _DZ.format("d070b4eb30bb63bcf05ba831adff3474"),
    "Galaxies in Harmony": _DZ.format("21240f4c410ee4b946d9bee67b04adce"),
    "Gone (feat. Rasmus Bom Andersen)": _DZ.format("06a021097a63525e5f9db352cc4a4234"),
    "Good Grief Retreat": _DZ.format("72cedc2923c3e8a2ece103abb91037b2"),
    "i ws nvr yr grlfrnd": _DZ.format("7eb2baba346c4675f3477c95481398b0"),
    "Moonhunter": _DZ.format("0f8a1b0f25092e46d785079e5bda15e7"),
    "No Known Suspects": _AM.format("Music123/v4/34/a8/e9/34a8e9f2-63c2-2785-8e1f-80c41fb88031/195269002978.jpg"),
    "Old Climb": _DZ.format("c7a757847057fd8830a9dbc59df4178d"),
    "Power On (feat. Charlie N Thompson & Nic Zayas)":
        _AM.format("Music112/v4/34/bb/0a/34bb0af2-f7c8-0c9c-2027-5e870b35f036/artwork.jpg"),
    "Pressure": _AM.format("Music124/v4/a0/3f/34/a03f348b-12ee-8424-83b0-ea0264b1bcd2/13655.jpg"),
    "Revenge": _DZ.format("dbd52098f70402042738e3c530ce5181"),
    "Saurian King": _DZ.format("310272f545cc249697e05fd5792b3e01"),
    "Stigma": _DZ.format("35bddcc675e33816b681bddd8fb5e70d"),
    "Stop Saying We Sound Like Dragonforce": _DZ.format("4764bc351288b79d16ae0dd79ac7c3cf"),
    "The Garden": _DZ.format("4c7e58516b2a99d307dcb579821d7b7e"),
    "The Palace of the Kantus": _DZ.format("6b070c2846610888aab503fff4b0c007"),
    "Troopers of the Stars": _DZ.format("3d09b648f790825d01b291074868af46"),
}

# The fallback when a song isn't named; the settings preview passes Test Mode's.
SAMPLE_SONG = next(s for s in BUILTIN_SONGS if s.song == "Troopers of the Stars")
SAMPLE_ELAPSED = 462            # seconds into the sample song, at most 40% of its length
SAMPLE_PREV_BEST = 388_120


def _norm(s: str) -> str:
    return "".join(c for c in (s or "").lower() if c.isalnum())


_ART_BY_KEY = {(_norm(s.artist), _norm(s.song)): BUILTIN_ART[s.song]
               for s in BUILTIN_SONGS if s.song in BUILTIN_ART}


def builtin_art(artist: str, title: str) -> str:
    """Cover URL if this is one of Clone Hero's built-in songs, else "".
    Artist AND title must match, so a custom chart that happens to be called
    "Embrace" or "Revenge" isn't given the built-in song's cover."""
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
    the sample player played; the settings window passes Test Mode's part."""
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
    elapsed = min(SAMPLE_ELAPSED, song.length_ms / 1000 * 0.4)
    return TrackerState(phase="song", proc=proc, song=song, song_started=now - elapsed,
                        last=r, session_songs=5), ex


# ------------------------------------------------------------------ Test Mode

TEST_LENGTHS: list[tuple[str, str, int | None]] = [   # (key, label, length ms or full)
    ("full", "Full Song", None),
    ("60", "1 Minute", 60_000),
    ("30", "30 Seconds", 30_000),
]
TEST_MENU_SECONDS = 8.0          # browsing before the song starts
TEST_SESSION_SONGS = 5           # songs "already played" when a test starts


def _player(instrument: str, difficulty: str, modifiers: list[str], score: int, hit: int,
            total: int, stars: int, fc: bool) -> PlayerResult:
    return PlayerResult(instrument=instrument, difficulty=difficulty, profile="Player 1", score=score,
                        stars=stars, notes_hit=hit, total_notes=total, max_streak=hit if fc else hit // 3,
                        fc=fc, modifiers=list(modifiers))


@dataclass
class TestRun:
    """A scripted session on a timeline starting at t0:

        [t0, song_start)          browsing (a previous song in history)
        [song_start, song_end)    playing the song
        [song_end, end)           results: 100%, full combo, a new best
    """
    song: SongInfo                 # length already shortened if requested
    full_length_ms: int
    instrument: str
    difficulty: str
    modifiers: list[str]
    t0: float
    results_secs: float
    result: ScoreStats
    previous: ScoreStats
    prev_best: int
    tracker: Tracker = field(init=False)

    def __post_init__(self) -> None:
        self.tracker = Tracker(results_seconds=self.results_secs)
        # Clone Hero "open for 30 minutes" (step()'s fake process, pid 0) with
        # a few songs played, so session counts show while browsing.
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
        # "Last played" while browsing: the next built-in song, same part.
        i = BUILTIN_SONGS.index(base) if base in BUILTIN_SONGS else 0
        prev_song = BUILTIN_SONGS[(i + 1) % len(BUILTIN_SONGS)]
        p_total = max(60, int(prev_song.length_ms / 1000 * 4.4))
        previous = ScoreStats(song=prev_song.song, artist=prev_song.artist, charter=prev_song.charter,
                              speed=100, mode="Quickplay", timestamp=f"test-prev-{now:.0f}",
                              players=[_player(instrument, difficulty, modifiers, p_total * 180,
                                               int(p_total * 0.964), p_total, 5, False)])
        return cls(song=song, full_length_ms=base.length_ms, instrument=instrument, difficulty=difficulty,
                   modifiers=list(modifiers), t0=now, results_secs=results_secs, result=result,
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
            return f"Browsing — song starts in {fmt_length((self.song_start - now) * 1000) or '0:00'}"
        if now < self.song_end:
            el = (now - self.song_start) * 1000
            return f"Playing {self.song.song} — {fmt_length(el) or '0:00'} / {fmt_length(self.song.length_ms)}"
        return f"Results — test ends in {fmt_length(max(0.0, self.end - now) * 1000) or '0:00'}"
