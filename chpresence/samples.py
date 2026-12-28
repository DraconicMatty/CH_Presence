"""Sample data and Test mode. Qt-free.

* `sample()` feeds the settings preview: ExileLord's "Coalescence &
  Segmentation" (a song that ships with Clone Hero) played by a generic
  "Player 1".
* `TestRun` is Test mode: a scripted session (browsing -> a built-in song ->
  a 100% full-combo result) fed through the real Tracker and activity builder,
  so your actual Discord profile shows exactly what a real run would, without
  Clone Hero running. Metadata for the built-in songs is as Clone Hero's own
  song cache records it.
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

SAMPLE_SONG = next(s for s in BUILTIN_SONGS if s.song == "Coalescence & Segmentation")
SAMPLE_ELAPSED = 462            # 7:42 into the 20:00 song
SAMPLE_PREV_BEST = 388_120


def builtin_song(title: str) -> SongInfo:
    for s in BUILTIN_SONGS:
        if s.song == title:
            return s
    return SAMPLE_SONG


# ------------------------------------------------------------------ preview

def _result(score: int = 412_880) -> ScoreStats:
    return ScoreStats(
        song=SAMPLE_SONG.song, artist=SAMPLE_SONG.artist, charter=SAMPLE_SONG.charter,
        speed=100, mode="Quickplay", timestamp="sample",
        players=[PlayerResult(instrument="ProDrums", difficulty="Expert", profile="Player 1",
                              score=score, stars=6, notes_hit=3881, total_notes=4026,
                              max_streak=731, fc=False, modifiers=["DoubleKick"])],
    )


def sample(phase: str, now: float, art_url: str = "", library: int = 0,
           source_icon_url: str = "", source_name: str = "Clone Hero") -> tuple[TrackerState, Extras]:
    proc = CHProcess(0, "", now - 3725)            # a 1:02:05 session
    ex = Extras(art_url=art_url, source_name=source_name, source_icon_url=source_icon_url,
                library_size=library or 2_500, best_score=SAMPLE_PREV_BEST, best_accuracy=93,
                best_stars=5, plays=4, prev_best_score=SAMPLE_PREV_BEST)
    if phase == "results":
        r = _result()
        return TrackerState(phase="results", proc=proc, song=SAMPLE_SONG, song_started=now - 1210,
                            result=r, result_time=now - 5, last=r, session_songs=6), ex
    if phase == "menu":
        return TrackerState(phase="menu", proc=proc, last=_result(), session_songs=6), ex
    return TrackerState(phase="song", proc=proc, song=SAMPLE_SONG, song_started=now - SAMPLE_ELAPSED,
                        last=_result(), session_songs=5), ex


# ------------------------------------------------------------------ Test mode

TEST_LENGTHS: list[tuple[str, str, int | None]] = [   # (key, label, length ms or full)
    ("full", "Full song", None),
    ("60", "1 minute", 60_000),
    ("30", "30 seconds", 30_000),
]
TEST_MENU_SECONDS = 8.0          # browsing before the song starts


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
        self.tracker.prime(self.t0 - 60, self.previous)

    @classmethod
    def create(cls, title: str, instrument: str, difficulty: str, modifiers: list[str],
               length_key: str, results_secs: float, now: float) -> "TestRun":
        base = builtin_song(title)
        cap = dict((k, v) for k, _l, v in TEST_LENGTHS).get(length_key)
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
