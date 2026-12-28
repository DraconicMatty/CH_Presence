"""Sample data for the settings preview: one of the songs that ships with
Clone Hero (ExileLord's "Coalescence & Segmentation", metadata as CH's own
song cache records it), played by a generic "Player 1". Qt-free."""
from __future__ import annotations

from .chdata import CHProcess, PlayerResult, ScoreStats, SongInfo
from .presence import Extras, TrackerState

SAMPLE_SONG = SongInfo(
    song="Coalescence & Segmentation", artist="ExileLord", album="Neural Noise",
    charter="ExileLord", genre="Suffering", year="2021", playlist="Clone Hero",
    length_ms=1_200_000, icon="ch",
)
SAMPLE_ELAPSED = 462            # 7:42 into the 20:00 song
SAMPLE_PREV_BEST = 388_120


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
