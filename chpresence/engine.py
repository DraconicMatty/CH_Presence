"""Qt glue: polls Clone Hero, keeps the tracker fed, pushes activities.

Threading: polling is a 1 s QTimer on the GUI thread (a few stat() calls and a
process scan every 2 s; cheap). Slow work (parsing the 5 MB songcache, scoredata,
album-art HTTP lookups) runs in a small thread pool and comes back through
signals, which Qt delivers on the GUI thread. The Discord pipe has its own
worker thread (discord_ipc.PresenceWorker). Nothing else touches shared state.
"""
from __future__ import annotations

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from PySide6.QtCore import QObject, QTimer, Signal

from . import chdata, localart, logfile, presence, samples, scoredata, songcache
from .artwork import ArtworkFinder
from .config import Config, state_dir
from .discord_ipc import PresenceWorker, valid_client_id
from .presence import Extras, Tracker

log = logging.getLogger(__name__)

PROCESS_CHECK_SECONDS = 2.0
ART_RETRY_SECONDS = 60.0        # before asking again for a cover that couldn't be looked up
                                # (MusicBrainz is often busy; a song lasts a few minutes)


def _mtime(path: str) -> float | None:
    try:
        return os.path.getmtime(path) if path else None
    except OSError:
        return None


class Engine(QObject):
    changed = Signal()                 # anything the UI shows changed
    discordStatus = Signal(dict)
    webhookTested = Signal(str)        # attachment URL, or "" if the test upload failed
    _loaded = Signal(str, object, object)     # (kind, key, payload) from the pool

    def __init__(self, cfg: Config, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.tracker = Tracker(results_seconds=self._results_seconds())
        self.test: samples.TestRun | None = None      # Demo Mode run, when active
        self.pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="chp")
        self.art = ArtworkFinder(os.path.join(state_dir(), "artwork_cache.json"))
        self.art_urls: dict[str, str | None] = {}
        self._art_pending: set[str] = set()
        self._art_retry_at: dict[str, float] = {}     # lookups that failed (network): try again later
        self.webart = localart.WebhookArt(os.path.join(state_dir(), "webhook_art_cache.json"))
        self._local_failed: set[str] = set()          # covers the webhook wouldn't take
        self._local_pending: set[str] = set()
        self._hook_seen = (cfg.get("local_art") or {}).get("webhook_url", "")

        self.proc: chdata.CHProcess | None = None
        self._proc_checked = 0.0
        self.data_dir = ""
        self.export = chdata.ExportSettings()
        self._ini_mtime: float | None = None

        self.index: songcache.SongIndex | None = None
        self._index_loading = ""
        self.book: scoredata.ScoreBook | None = None
        self.scores_path = ""
        self._scores_mtime: float | None = None
        self._scores_loading = ""
        self.sources = scoredata.Sources(chdata.unity_data_dir())

        self._cur_sig: tuple | None = None
        self._cur_song: chdata.SongInfo | None = None
        self._song_started_seen = 0.0
        self._prev_records: list[scoredata.Record] = []   # the song's saved scores when it started
        self._prev_known = False                          # ...taken with the scores and checksum at hand
        self._result_seen = ""
        self._pending_learn: chdata.ScoreStats | None = None

        self.extras = Extras()
        self.activity: dict | None = None
        self._live_now = 0.0
        self.discord: dict = {"state": "idle"}
        self._primed = False
        self._closing = False
        self._ui_seen: tuple | None = None

        self.worker = PresenceWorker(on_status=self.discordStatus.emit)
        self.discordStatus.connect(self._on_discord)
        self._loaded.connect(self._on_loaded)
        self.worker.set_client_id(self._client_id())
        self.worker.start()

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.poll)

    # ------------------------------------------------------------------
    def start(self) -> None:
        self.poll()
        self.timer.start()

    def shutdown(self) -> None:
        self._closing = True             # results still on their way from the pool are dropped
        self.timer.stop()
        self.worker.stop(clear=True, timeout=2.0)
        self.pool.shutdown(wait=False, cancel_futures=True)

    def _results_seconds(self) -> float:
        """How long results stay up; 0 when "Show Results After a Song" is off."""
        if not self.cfg.get("results.enabled", True):
            return 0.0
        return float(self.cfg.get("results.seconds", 30) or 0)

    def settings_changed(self) -> None:
        """Called by the UI after any setting change: re-push immediately."""
        logfile.enable(bool(self.cfg.get("log_file", True)))
        self.tracker.results_seconds = self._results_seconds()
        self.worker.set_client_id(self._client_id())
        hook = (self.cfg.get("local_art") or {}).get("webhook_url", "")
        if hook != self._hook_seen:      # a corrected webhook gets a fresh try
            self._hook_seen = hook
            self._local_failed.clear()
        self._ini_mtime = None           # data folder may have changed
        self._live_now = time.time()
        self.poll(force=True, rescan=False)

    def _client_id(self) -> str:
        """The Application ID once it looks like one. A half-typed ID isn't
        sent to Discord, which would only answer "Invalid Client ID"."""
        client_id = str(self.cfg.get("discord_client_id", "") or "").strip()
        return client_id if valid_client_id(client_id) else ""

    def _announce_state(self) -> None:
        """Tell the UI about changes that leave the Discord activity alone:
        pausing with nothing shared, Clone Hero starting or closing, its
        folder or export settings, a demo starting or ending. _publish() only
        signals when the activity itself changes."""
        seen = (bool(self.cfg.get("paused")), self.data_dir, self.export.found, self.export.enabled,
                self.export.fmt, self.proc.pid if self.proc else None, self.test is not None)
        if seen != self._ui_seen:
            self._ui_seen = seen
            self.changed.emit()

    # ------------------------------------------------------------------
    def poll(self, force: bool = False, rescan: bool | None = None) -> None:
        """One pass: read Clone Hero's state and update Discord. `force`
        re-sends even if nothing changed. `rescan` looks for the Clone Hero
        process now rather than on its interval (defaults to `force`; a
        settings edit forces without rescanning, to keep typing smooth)."""
        now = time.time()
        try:
            self._poll(now, force, force if rescan is None else rescan)
        except Exception:
            log.exception("poll failed")
        self._announce_state()

    def _poll(self, now: float, force: bool, rescan: bool) -> None:
        if self.test is not None:
            if not self.test.finished(now):
                self._poll_test(now, force)
                return
            log.info("demo finished")
            self.test = None                 # auto-off at the fake song's end
            force = rescan = True
        if rescan or now - self._proc_checked >= PROCESS_CHECK_SECONDS:
            self._proc_checked = now
            self.proc = chdata.find_process()
            if self.proc and self.proc.exe and self.proc.exe != self.cfg.get("last_ch_exe"):
                self.cfg.set("last_ch_exe", self.proc.exe)
                self._save_cfg()

        exe = (self.proc.exe if self.proc else "") or self.cfg.get("last_ch_exe", "")
        data_dir = chdata.resolve_data_dir(self.cfg.get("ch_data_dir", ""), exe,
                                           self.cfg.get("last_ch_exe", ""))
        if data_dir != self.data_dir:
            self.data_dir = data_dir
            self._ini_mtime = None
            self._cur_sig = None
        ini_m = _mtime(os.path.join(data_dir, "settings.ini")) if data_dir else None
        if ini_m != self._ini_mtime:
            self._ini_mtime = ini_m
            self.export = chdata.read_export_settings(data_dir)
            self._cur_sig = None         # format may differ; re-parse

        self._maybe_load_index(data_dir, exe)
        self._maybe_load_scores(data_dir, exe)

        cur_path = os.path.join(data_dir, "currentsong.txt") if data_dir else ""
        stats_path = os.path.join(data_dir, "scorestats.json") if data_dir else ""
        cur_m = _mtime(cur_path)
        try:
            size = os.path.getsize(cur_path) if cur_m is not None else -1
        except OSError:
            size = -1
        sig = (cur_m, size, self.export.fmt)
        if sig != self._cur_sig:
            self._cur_sig = sig
            text = chdata.read_text(cur_path) if size > 0 else ""
            self._cur_song = self._enrich(chdata.parse_currentsong(text, self.export.fmt))
        stats_m = _mtime(stats_path)

        if not self._primed:
            self._primed = True
            self.tracker.prime(stats_m, chdata.parse_scorestats(stats_path) if stats_m else None)

        changed = self.tracker.update(now, self.proc, self._cur_song, cur_m, stats_m,
                                      lambda: chdata.parse_scorestats(stats_path))
        st = self.tracker.s
        if st.song is not None and st.phase == "song" and (
                st.song_started != self._song_started_seen or not self._prev_known):
            # Scores as they stood before this run, for "New Best". Taken again
            # while the song plays if the scores or its checksum weren't in yet.
            self._song_started_seen = st.song_started
            entry = self.book.song(st.song.checksum) if self.book and st.song.checksum else None
            self._prev_records = list(entry.records) if entry else []
            self._prev_known = bool(self.book and st.song.checksum)
        if st.result is not None and st.result.timestamp != self._result_seen:
            self._result_seen = st.result.timestamp
            self._pending_learn = st.result       # calibrate once scoredata is rewritten

        self._publish(self.cfg.data, st, self._extras(), now, changed, force)

    def _publish(self, settings: dict, state: presence.TrackerState, extras: Extras, now: float,
                 changed: bool, force: bool) -> None:
        """Rebuild the activity and hand it to Discord if anything visible
        changed. Live fields ({time}, {progress}...) only advance on the
        refresh interval, so they don't cause an update every second."""
        live = presence.uses_live_fields(settings, state.phase)
        refresh = max(5.0, float(self.cfg.get("live_refresh_seconds", 5) or 5))
        if changed or force or (live and now - self._live_now >= refresh):
            self._live_now = now
        activity = presence.build_activity(settings, state, extras, self._live_now or now)
        if activity != self.activity or extras != self.extras or changed:
            self.activity = activity
            self.extras = extras
            self.worker.set_activity(activity)
            self.changed.emit()

    # ------------------------------------------------------------------ Demo Mode
    def start_test(self, title: str, instrument: str, difficulty: str, modifiers: list[str],
                   length_key: str) -> None:
        """Play a scripted run of a built-in song through the real pipeline
        (your Discord profile shows it). Ends by itself after the results."""
        secs = self._results_seconds()
        results_secs = min(max(secs, 10.0), 30.0) if secs > 0 else 0.0
        now = time.time()
        self.test = samples.TestRun.create(title, instrument, difficulty, modifiers, length_key,
                                           results_secs, now)
        log.info("demo started: %s (%s %s)", title, difficulty, instrument)
        self._live_now = now
        self.poll(force=True)

    def stop_test(self) -> None:
        if self.test is not None:
            self.test = None
            log.info("demo stopped")
            self.poll(force=True)

    def view_state(self) -> presence.TrackerState:
        """What the UI should describe: the demo while one is running."""
        return self.test.tracker.s if self.test is not None else self.tracker.s

    def _poll_test(self, now: float, force: bool) -> None:
        run = self.test
        changed = run.step(now)
        extras = run.extras(self._cover_for(run.song), self.index.count if self.index else 0)
        # Starting a demo is a deliberate "show this on Discord", so it ignores Pause.
        settings = dict(self.cfg.data, paused=False)
        for phase in ("song", "results", "menu"):       # and it is named as a demo: samples.DEMO_NAME
            settings[phase] = dict(settings[phase], name=samples.DEMO_NAME)
        self._publish(settings, run.tracker.s, extras, now, changed, force)

    # ------------------------------------------------------------------ lookups
    def _enrich(self, song: chdata.SongInfo | None) -> chdata.SongInfo | None:
        """Fill gaps from songcache (album, year, length, icon, checksum)."""
        if song is None or self.index is None:
            return song
        e = self.index.find(song.song, song.artist, song.charter, song.path)
        if e is None:
            return song
        # CH writes %f lowercased; on case-sensitive filesystems (Linux) only the
        # songcache's original-case path exists, so prefer whichever is real.
        path = song.path if song.path and os.path.exists(song.path) else (e.path or song.path)
        return replace(song,
                       album=song.album or e.album, year=song.year or e.year,
                       genre=song.genre or e.genre, playlist=song.playlist or e.playlist,
                       length_ms=song.length_ms or e.length_ms, path=path,
                       icon=song.icon or e.icon, checksum=song.checksum or e.checksum)

    def _best_for(self, song: chdata.SongInfo | None):
        """(score, accuracy, stars, plays) saved for this song + current part."""
        if song is None or self.book is None or not song.checksum:
            return 0, None, 0, 0
        entry = self.book.song(song.checksum)
        plays = entry.plays if entry else 0
        part = presence.resolve_part(self.cfg.data, replace(self.tracker.s, phase="song"))
        rec = self.book.best(song.checksum, part.instrument, part.difficulty)
        if rec is None:
            return 0, None, 0, plays
        return rec.score, rec.accuracy, rec.stars, plays

    def _extras(self) -> Extras:
        st = self.tracker.s
        song = presence.display_song(st)
        ex = Extras(library_size=self.index.count if self.index else 0)
        if song is None:
            return ex
        ex.source_name = self.sources.name(song.icon)
        ex.source_icon_url = self.sources.icon_url(song.icon)
        score, acc, stars, plays = self._best_for(song)
        if st.phase == "results":
            # scoredata may already include THIS run, so "previous" comes from
            # the song-start snapshot, for the part the result itself reports
            # (not the part guessed while the song played).
            part = presence.resolve_part(self.cfg.data, st)
            rec = self.book.best_of(self._prev_records, part.instrument, part.difficulty) if self.book else None
            score, acc, stars = (rec.score, rec.accuracy, rec.stars) if rec else (0, None, 0)
            ex.prev_best_score = score
        ex.best_score, ex.best_accuracy, ex.best_stars, ex.plays = score, acc, stars, plays
        # Paused means nothing leaves the PC: no lookup, no cover posted.
        ex.art_url = "" if self.cfg.get("paused") else self._cover_for(song)
        return ex

    def _cover_for(self, song: chdata.SongInfo) -> str:
        """Cover URL for the big image: the song folder's album art via the
        user's webhook when that's set up. The online lookup is for songs
        with no cover in their folder, or whose cover couldn't be posted."""
        if self.cfg.get("large_image", "album") != "album":
            return ""
        la = self.cfg.get("local_art") or {}
        hook = la.get("webhook_url", "")
        if la.get("enabled") and localart.valid_webhook(hook):
            path = localart.find_album_art(song.path)
            if path:
                url = self._local_art_for(path, hook)
                if url:
                    return url
                if path in self._local_pending:
                    return ""               # being posted: no online lookup in the meantime
        return self._art_for(song) or ""

    def _local_art_for(self, path: str, hook: str) -> str | None:
        hit = self.webart.cached(path)       # None once the link is too old to reuse
        if hit:
            return hit
        if path not in self._local_pending and path not in self._local_failed:
            self._local_pending.add(path)
            self._submit("localart", path, self.webart.upload, hook, path)
        return None

    def _submit(self, kind: str, key: str, job, *args) -> None:
        """Run `job` on the pool; its result (None if it raised) comes back on
        the GUI thread through _on_loaded(kind, key, result)."""
        def done(future) -> None:
            if not (self._closing or future.cancelled()):
                self._loaded.emit(kind, key, None if future.exception() else future.result())
        self.pool.submit(job, *args).add_done_callback(done)

    def test_webhook(self, hook: str, image_path: str) -> None:
        """Upload `image_path` to `hook` in the background; emits webhookTested."""
        def done(future) -> None:
            if not (self._closing or future.cancelled()):
                self.webhookTested.emit("" if future.exception() else (future.result() or ""))
        # use_cache=False: a test always really posts.
        self.pool.submit(self.webart.upload, hook, image_path, 15.0, False).add_done_callback(done)

    def _art_for(self, song: chdata.SongInfo) -> str | None:
        builtin = samples.builtin_art(song.artist, song.song)     # songs that ship with CH
        if builtin:
            return builtin
        key = ArtworkFinder.key(song.artist, song.song)
        if key in self.art_urls:
            if self.art_urls[key] or time.time() < self._art_retry_at.get(key, float("inf")):
                return self.art_urls[key]
            del self.art_urls[key]           # a failed lookup's wait is over: try again
            del self._art_retry_at[key]
        known, url = self.art.cached(song.artist, song.song)
        if known:
            self.art_urls[key] = url
            return url
        if key not in self._art_pending and song.artist:
            self._art_pending.add(key)
            self._submit("art", key, self.art.lookup, song.artist, song.song, song.album)
        return None

    def _maybe_load_index(self, data_dir: str, exe: str) -> None:
        path = chdata.find_songcache(data_dir, exe)
        if not path or path == self._index_loading:
            return
        m = _mtime(path)
        if self.index is not None and self.index.source == path and self.index.mtime == m:
            return
        self._index_loading = path
        self._submit("index", path, songcache.SongIndex.load, path)

    def _maybe_load_scores(self, data_dir: str, exe: str) -> None:
        path = scoredata.find(data_dir, exe, chdata.unity_data_dir())
        if not path or path == self._scores_loading:
            return
        m = _mtime(path)
        if path == self.scores_path and m == self._scores_mtime:
            return
        self._scores_loading = path
        self._submit("scores", path, lambda: (scoredata.parse(path), _mtime(path)))

    def _on_loaded(self, kind: str, key, payload) -> None:
        if kind == "art":
            self._art_pending.discard(key)
            self.art_urls[key] = payload
            # No cover: either the Cover Art Archive has none (the finder remembers
            # that on disk) or the lookup failed. Ask again later; a real miss
            # is then answered from the finder's cache and sticks.
            if payload is None:
                self._art_retry_at[key] = time.time() + ART_RETRY_SECONDS
        elif kind == "localart":
            # A failed upload is remembered, so a broken webhook doesn't retry
            # every second; the online cover is used instead. A posted cover
            # is in the uploader's own cache.
            self._local_pending.discard(key)
            if payload is None:
                self._local_failed.add(key)
        elif kind == "index":
            self._index_loading = ""
            if payload is not None:
                self.index = payload
                log.info("songcache: %d songs from %s", payload.count, logfile.short(key))
                self._cur_sig = None             # re-enrich the current song
            else:
                log.warning("couldn't read songcache %s", logfile.short(key))
        elif kind == "scores":
            self._scores_loading = ""
            if payload is not None:
                scores, m = payload
                self.book = scoredata.ScoreBook(scores, self.cfg.get("instrument_ids", {}))
                self.scores_path, self._scores_mtime = key, m
                log.info("scoredata: %d songs from %s", len(scores), logfile.short(key))
                self._learn()
        self.poll(force=False)
        self.changed.emit()

    def _learn(self) -> None:
        r = self._pending_learn or self.tracker.s.last
        if r is None or self.book is None:
            return
        p = r.player(self.cfg.get("profile_name", ""))
        if p and self.book.learn(r.checksum, p.instrument, p.difficulty, p.score) is not None:
            ids = dict(self.cfg.get("instrument_ids", {}) or {})
            ids[p.instrument.lower()] = self.book.ids[p.instrument.lower()]
            self.cfg.set("instrument_ids", ids)
            self._save_cfg()
            log.info("learned scoredata id for %s", p.instrument)
        if self._pending_learn is r:
            self._pending_learn = None

    # ------------------------------------------------------------------
    def _on_discord(self, st: dict) -> None:
        self.discord = st
        self.changed.emit()

    def _save_cfg(self) -> None:
        try:
            self.cfg.save()
        except OSError as exc:
            log.error("couldn't save settings: %s", exc)

    # Convenience for the UI ------------------------------------------------
    def set_paused(self, paused: bool) -> None:
        if self.cfg.set("paused", bool(paused)):
            self._save_cfg()
        self.poll(force=True)

    def can_edit_ch_settings(self) -> bool:
        return self.proc is None and bool(self.data_dir)

    def apply_ch_export(self, fmt: str | None = None) -> str:
        """Turn on Export Current Song (and optionally set the format). Returns
        an error string, or "" on success."""
        self.proc = chdata.find_process()        # checked now: a demo skips the regular scan
        if self.proc is not None:
            return "Close Clone Hero first, or it will undo this change."
        if not self.data_dir:
            return "Clone Hero's folder hasn't been found yet."
        upd = {"song_export": "1"}
        if fmt is not None:
            upd["custom_song_export"] = fmt
        try:
            chdata.write_settings_ini(os.path.join(self.data_dir, "settings.ini"), {"streamer": upd})
        except OSError as exc:
            return f"Couldn't write settings.ini: {exc}"
        self._ini_mtime = None
        self.poll(force=True)
        return ""
