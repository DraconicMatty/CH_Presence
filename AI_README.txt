================================================================================
CH PRESENCE - HANDOFF NOTES FOR AI CODING TOOLS
================================================================================

Read this first. README.md is the user-facing document; this file is the
engineering briefing for whoever picks the project up next.


--------------------------------------------------------------------------------
1. WHAT THIS IS
--------------------------------------------------------------------------------

A system-tray app (Python + PySide6 / Qt 6) that turns what Clone Hero is doing
into a Discord Rich Presence activity. If it's running, it's active. It reads
the files Clone Hero writes and talks to the Discord desktop client over its
local IPC socket. Do not rewrite it in another stack.

State at v0.0.1: everything below is implemented and tested on Windows against
a fake Clone Hero process and a mock Discord pipe. NOT yet verified against a
real Discord client (none in the dev VM) or real gameplay (the dev VM has no
audio device, so Clone Hero's song scene can't start). First real-world use is
the true test; watch especially how Discord renders a Playing activity that
has an end timestamp, and status_display_type.


--------------------------------------------------------------------------------
2. HOW TO RUN AND TEST
--------------------------------------------------------------------------------

    pip install -r requirements.txt
    python run.py --show

    python tools/test_core.py   pure-Python: parsing, templates, tracker,
                                payloads, fixture round-trips; real-data checks
                                run when a CH install path is given as argv[1]
    python tools/test_ipc.py    PresenceWorker vs tools/mock_discord.py
    python tools/e2e.py         ping.exe copied as "Clone Hero.exe" + mock
                                Discord + the real Engine, scripted file writes
    python tools/shot.py out/   screenshots of the settings window
    python tools/readme_shots.py  regenerates images/ (all staged/generated)
    python -m ruff check .      lint; must stay clean (settings in ruff.toml)

On Windows dev boxes Python may not be on PATH (winget install lands in
%LOCALAPPDATA%\Programs\Python\Python312). git may be MinGit, also off PATH.


--------------------------------------------------------------------------------
3. ARCHITECTURE
--------------------------------------------------------------------------------

    run.py                    entry point -> chpresence.app.main
    chpresence/
      chdata.py               CH process (psutil), data-folder discovery,
                              settings.ini read/write, currentsong.txt parser
                              (regex built from the user's export format),
                              scorestats.json parser, instrument/mod names
      songcache.py            songcache.bin reader + SongIndex lookup
      scoredata.py            scoredata.bin reader, ScoreBook (+ id learning),
                              Sources (sources.txt / icons.json)
      presence.py             Tracker (phases: closed/menu/song/results),
                              Extras, build_context, build_activity
      templates.py            {field} / [optional group] renderer + FIELDS.
                              Groups nest; brackets are matched on the
                              template, never on substituted values.
                              "{a} · {b}" is a list: an empty item goes with
                              its separator, so a part line survives having
                              no modifiers. Forgiving output (stray braces
                              dropped) + problems() warnings in the UI
      presets.py              nine ready-made templates per card line (the
                              first is that line's default); "Custom..." in
                              the UI reveals the raw template editor
      localart.py             song-folder album art posted to the user's own
                              Discord webhook (opt-in, experimental)
      discord_ipc.py          DiscordIPC (one connection) + PresenceWorker
                              (thread: reconnect, rate limit, coalescing)
      artwork.py              iTunes -> Deezer cover lookup, JSON cache
      config.py               JSON settings next to the exe, deep-merged
                              defaults, atomic save
      engine.py               Qt glue: 1 s QTimer poll, thread-pool loads,
                              signals; owns Tracker + PresenceWorker
      icons.py                QPainter art: app icon (a rounded tile + five gem
                              colours as a ring; tray state dot; PAUSED turns
                              the whole icon greyscale + a grey pause badge),
                              instrument badges
      licenses.py             third-party license table, the MIT text and the
                              AI disclosure shown on the About page
      samples.py              preview sample data + Test mode (TestRun: a
                              scripted browsing -> built-in song -> 100% FC
                              session fed through its own Tracker; Engine
                              swaps it in for real CH polling while active).
                              BUILTIN_ART: hand-checked Deezer/Apple CDN
                              cover URLs for 23 of the 28 built-in songs
                              (CH's own copies are inside encrypted .srb
                              files: don't try to extract them)
      autostart.py            login item: Startup .lnk / LaunchAgent / XDG
      app.py                  tray icon/menu, single instance, logging
      ui/settings_window.py   the window: one method per page (Status, Card,
                              Clone Hero, Discord, General, About) + preview pane
      ui/widgets.py           small shared widgets (status rows, option cards,
                              no-wheel inputs, the { } field button)
      ui/licenses_dialog.py   About -> Open-Source Licenses
      ui/preview.py           painted Discord card fed the real payload
      ui/theme.py             palette + stylesheet + generated arrow glyphs

The core (everything above engine.py) imports no Qt. Keep it that way: it's
what makes tools/test_core.py run anywhere, including CI.

Threading: polling on the GUI thread (cheap stat() calls); songcache/scoredata
parsing and art lookups in a ThreadPoolExecutor, results back via a Qt signal;
the Discord pipe on its own thread. On Windows a synchronous pipe serialises
I/O, so ALL pipe reads and writes happen on that one thread, with
PeekNamedPipe for non-blocking checks. Don't add a reader thread.


--------------------------------------------------------------------------------
4. CLONE HERO FACTS - VERIFIED, DON'T "FIX"
--------------------------------------------------------------------------------

Verified by running Clone Hero v1.1.0.6085 (standalone) and by parsing real
save files. Details are in the module docstrings.

currentsong.txt
  - Lives in the data folder: the folder holding settings.ini. Standalone
    build = <install>\PlayerData. Installed build = Documents\Clone Hero.
  - Written only when settings.ini [streamer] song_export = 1.
  - Written when the gameplay scene loads (not in song select); TRUNCATED TO
    0 BYTES when the song is left. Empty = not in a song.
  - Format = [streamer] custom_song_export (default %s%n%a%n%c). Tokens:
    %s song, %a artist, %b album, %c charter, %g genre, %y year, %p playlist,
    %l length in ms, %f chart path (lowercased), %n newline. %v / %x are NOT
    tokens (printed literally); the wiki only lists eight.
  - A file older than the running CH process is a crash leftover: ignore it.
  - mtime = song start; a rewrite with the same content = a restart.

scorestats.json (data folder)
  - Rewritten when a song ENDS (even No-Fail runs): song, checksum, speed,
    game_mode, players[] with instrument, difficulty, modifiers, score, stars,
    notes_hit/total_notes, is_fc...
  - Instrument enum: Guitar, Bass, Rhythm, GuitarCoop, SixFret, SixFretBass,
    SixFretRhythm, SixFretGuitarCoop, Drums, ProDrums, Keys, Vocals.
  - There is NO live source for instrument/difficulty/score. That's why
    part_source exists ("last" / "fixed" / "hide").

songcache.bin (Unity data dir: %USERPROFILE%\AppData\LocalLow\srylain Inc_\
Clone Hero, even for the standalone build)
  - Version u32 + 16-byte hash, 7 interned string tables (names, artists,
    albums, genres, years, charters, playlists), then records. Full layout in
    songcache.py; verified on a 15,213-song cache (every record parsed, walk
    ended exactly at EOF, fields matched song.ini).

scoredata.bin (<install>\GameData for the standalone build)
  - Layout in scoredata.py. Keyed by the same
    16-byte checksum as songcache records and scorestats.json.
  - Instrument ids: only ProDrums = 9 confirmed (Drums = 8 likely). Unknown
    ids are LEARNED from results (ScoreBook.learn) rather than guessed.
  - No-Fail runs aren't saved here (CH's rule).

sources.txt / icons.json (Unity data dir): icon key -> source name; icons
are public at https://sources.clonehero.net/icons/<file>.

Not exposed anywhere: live score, pause state, the song list's sort/section
(sort_filter isn't saved to settings.ini even on exit), the selected song in
song select. Session logs (PlayerData\Logs) are buffered and only flushed on
exit, so they're useless live.

CH rewrites settings.ini only when its own settings change; editing it while
CH is closed is safe. Editing while CH runs gets overwritten.


--------------------------------------------------------------------------------
5. DISCORD FACTS
--------------------------------------------------------------------------------

  - IPC: \\.\pipe\discord-ipc-0..9 (Windows) or $XDG_RUNTIME_DIR etc.
    /discord-ipc-N. Frames [u32 op][u32 len][JSON]. Handshake answers READY
    (with the user) or CLOSE {code 4000, "Invalid Client ID"}.
  - SET_ACTIVITY fields used: type (0 Playing, 2 Listening), details, state,
    status_display_type (0 name, 1 state, 2 details), timestamps start/end,
    assets large/small image + text (asset keys or https URLs), buttons.
    Defaults (Playing, name) are omitted from the payload.
  - Limits: 5 updates / 20 s (worker sends at most one per 4 s, always the
    latest), text 2..128 chars (1-char values padded), 2 buttons, labels <= 32.
  - The progress bar is drawn for Listening/Watching; Playing shows a timer.
  - Buttons are only visible to OTHER users.
  - Card layout, verified against the user's screenshots of the real client
    (ui/preview.py mirrors it): a Playing card's header is just "Playing";
    the APP NAME is the bold first line beside the art, then details, state
    (each one line, ellipsised), then a green timer: hourglass + time left
    when there's an end timestamp, gamepad + elapsed otherwise (even with no
    timestamps). Listening: header "Listening to <app>", details bold, state,
    progress bar.
  - External https URLs work for large_image (seen working). small_image as a
    URL is assumed to work the same; unverified.
  - Local files can't be images. localart.py's workaround posts the cover to
    a webhook and uses the attachment URL (signed, expires ~24 h; reused for
    20 h). Not yet verified against a real client.


--------------------------------------------------------------------------------
6. CONVENTIONS
--------------------------------------------------------------------------------

  - Settings: JSON only (config.py). No registry, no QSettings. When a
    default changes, bump SETTINGS_VERSION and migrate only values that
    equal the OLD default or an old preset (config._migrate and its upgrade
    tables); never rewrite text the user typed. Each card line's default must
    be its first preset.
  - Interface text: Title Case for headings, buttons, labels, menu items and
    preset text; sentence case for explanations, kept to a sentence or two
    (owner's request). The AI disclosure lives in licenses.AI_DISCLOSURE and
    README.md; keep the two in step.
  - Not drum-specific: modifiers come from chdata.modifier_choices(instrument)
    (drums vs guitar lists from the CH manual) for the fixed part and Test
    mode; previews follow Test mode's song AND part.
  - The text defaults are the project owner's own tested choices:
    "Choosing Song (N Plays This Session)", "[{difficulty} · {instrument}
    · {modifiers}]" part lines, "Result: 96.4% (…)", Test song "Embrace" (from
    the owner's own settings file). part_source defaults to "last" (owner's call:
    a fixed Pro Drums part would mislead guitarists).
  - Clone Hero files are read-only except settings.ini via the explicit
    buttons (backup first, CH must be closed).
  - Artwork is drawn in code (icons.py). No emoji/font glyphs, no image files
    from elsewhere: everything in the repo must be MIT-compatible. New
    dependencies go in licenses.py + LICENSES/ + the README table.
  - Never put a real person's Discord or Clone Hero profile name in the UI,
    samples, tests, docs or screenshots. Generic stand-ins: "Your Name",
    "Player 1", "Test User".
  - Comments explain WHY. Several are load-bearing warnings.


--------------------------------------------------------------------------------
7. CROSS-PLATFORM STATUS
--------------------------------------------------------------------------------

Windows is the only verified platform. macOS/Linux are written for but
untested on real hardware:
  - Discord IPC: unix socket paths incl. flatpak/snap (discord_ipc._ipc_paths).
  - CH process names: "Clone Hero", "clonehero", "Clone Hero.x86_64" (guesses
    for non-Windows builds).
  - CH data folder: exe-relative PlayerData, Documents/Clone Hero, ~/.clonehero;
    Unity data dir on macOS checks both com.srylain.CloneHero and
    "srylain Inc_/Clone Hero". Manual "Choose..." is the fallback.
  - No tray (GNOME without AppIndicator): window minimises instead of hiding.
  - Fonts: platform UI font (no hard-coded Segoe UI); Bahnschrift headings
    fall back. macOS app still shows a Dock icon (LSUIElement not set: editing
    Info.plist after PyInstaller needs an ad-hoc re-sign).
  - CI (release.yml) runs tools/test_core.py on all three OSes before building.


--------------------------------------------------------------------------------
8. OPEN WORK, ROUGHLY IN PRIORITY ORDER
--------------------------------------------------------------------------------

1. Verify against a real Discord client + real Clone Hero session; adjust the
   preview if Discord's Playing-with-end rendering differs. Test mode
   (Status page) exercises the real Discord path without Clone Hero.
2. Pause detection (idea: watch Clone Hero's audio session peak meter via
   Windows Core Audio; silence for >1.5 s mid-song = paused). Ship behind a
   setting.
3. Verify macOS / Linux: data-folder discovery, tray behaviour, IPC socket
   paths, a no-dock-icon option on macOS.
4. Live score would need reading game memory; out of scope unless Clone Hero
   adds an export for it.
