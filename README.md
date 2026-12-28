<div align="center">

# CH Presence

Discord Rich Presence for [Clone Hero](https://clonehero.net/): show the song
you're playing, your part and your scores, on a card you design yourself.

[![Version](https://img.shields.io/badge/version-v0.0.1-success)](#)
[![Python](https://img.shields.io/badge/python-≥3.10-informational)](#)
[![Qt](https://img.shields.io/badge/GUI-PySide6%20%2F%20Qt6-41cd52)](#)
[![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)](#)
[![License](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

<img src="images/presence_cards.png" width="780" alt="Four example Discord cards: playing a song with a timer, the same song with a progress bar, a results screen with accuracy, and browsing the song library">

</div>

---

## Contents

1. [Features](#features)
2. [Screenshots](#screenshots)
3. [Download](#download)
4. [Getting Started](#getting-started)
5. [Using CH Presence](#using-ch-presence)
6. [Repository Layout](#repository-layout)
7. [Building](#building)
8. [AI Disclosure](#ai-disclosure)
9. [License](#license)

---

## Features

- **A Live Song Card.** Song, artist, album, year, album art and song progress,
  updated the moment a song starts.
- **Your Part and Your Scores.** Instrument, difficulty and modifiers, your
  saved best, and a results card with accuracy, stars and full combos.
- **A Card You Design.** Pick each line from ready-made choices, or build your
  own from 39 fields. Choose the Playing or Listening style and add link buttons.
- **Live Preview.** The settings window draws your card the way Discord will.
- **Test Mode.** Play a built-in song through your card on your real Discord
  profile, without Clone Hero running. Design your card on any PC, then go play.
- **Set and Forget.** Lives in the system tray, finds Clone Hero on its own,
  reconnects to Discord, and clears your status when the game closes.
- **Read-Only.** Uses only the files Clone Hero already writes. No mods, no
  memory reading, no registry use.

---

## Screenshots

| Status and Test Mode | Card: Activity Type and Style |
|---|---|
| ![Status page: Test Mode controls and a list of checks, with the live card and samples of each phase on the right](images/status.png) | ![Card page: the Playing and Listening choices with their trade-offs, and the image options](images/card.png) |
| **Card: What Each Line Shows** | **Discord Setup** |
| ![Card page text section: each line is a dropdown with an example under it; one line set to Custom shows the template editor](images/card_text.png) | ![Discord page: Application ID and step-by-step setup](images/discord.png) |
| **Clone Hero** | **About** |
| ![Clone Hero page: data folder, Export Current Song and the instrument and difficulty source](images/clone_hero.png) | ![About page: version, GitHub link, MIT license and AI disclosure](images/about.png) |

| Tray Menu | Instrument Badge Pack |
|---|---|
| ![Tray menu showing the Discord connection, the current song, Pause Sharing, Settings and Quit](images/tray_menu.png) | <img src="images/icon_pack.png" width="520" alt="Ten round text badges: GUITAR, BASS, RHYTHM, CO-OP, DRUMS, PRO DRUMS, KEYS, VOCALS, GHL GUITAR and GHL BASS"> |

---

## Download

Get the standalone build for your platform from the
[Releases](https://github.com/DraconicMatty/CH_Discord_Rich_Presence/releases)
page. Python isn't needed. You can also [build it yourself](#building).

> [!NOTE]
> **Windows SmartScreen** may warn the first time you run the `.exe`, because
> the builds aren't code-signed. Click **More info → Run anyway**.
>
> macOS shows a similar prompt: right-click the app, choose **Open**, then
> confirm. On Linux, run `chmod +x` on the file if it isn't executable.

**Platform Status.** Windows is the tested platform. macOS and Linux run the
same portable code but haven't been tested on real hardware yet. If Clone Hero
isn't found there, use **Clone Hero → Choose…**. Reports are welcome.

---

## Getting Started

1. **Create a Discord application.** In the
   [Discord Developer Portal](https://discord.com/developers/applications),
   click **New Application** and name it **Clone Hero**. The name is what your
   profile shows. Copy its **Application ID**.
2. **Run CH Presence** and paste the Application ID on the Discord page. Keep
   the Discord desktop app running.
3. **Turn on Export Current Song** in Clone Hero's settings (under Streamer
   Settings). With Clone Hero closed, you can also press **Turn On** on the
   Status page.

That's it. While CH Presence is in the tray, your Clone Hero activity is on your
profile. Right-click the tray icon for **Settings**, **Pause Sharing** and
**Quit**.

**Optional Extras**

- **Instrument Badges.** On the Discord page, press **Save Icon Pack…**. In the
  Developer Portal, open your application, go to **Rich Presence → Art Assets**,
  add all ten images with their names unchanged, and save. New images can take
  up to 15 minutes to appear.
- **Start With Windows.** Tick it on the General page.

---

## Using CH Presence

### Test Mode

Open **Status → Test Mode**, pick a built-in song, a part and a length, and
press **Start Test**. Your Discord profile shows a few seconds of browsing, the
song with its progress, then a 100% result, exactly as a real run would. It
stops by itself, and edits on the Card page appear on Discord within seconds.

Every instrument has its own modifiers to pick from, such as 2x Kick on drums
or All Strums on guitar. 23 of the 28 built-in songs show their album cover;
the rest are marked "No Album Art".

### Playing or Listening

Discord draws song progress differently for each activity type:

| | Playing (Default) | Listening |
|---|---|---|
| Reads as | Playing Clone Hero | Listening to Clone Hero |
| Progress | A timer counting down the song | A progress bar with the song's times |

With Playing, add `{time}` or `{progress}` to a line to show progress as text.

### Designing Your Card

On the **Card** page, each line has a dropdown of nine ready-made choices with
an example under it, for each moment: **In a Song**, **Results Screen** and
**Browsing**. The preview on the right shows the live card and all three.

Choose **Custom…** to write a line yourself:

- Insert fields with the **{ }** button.
- Wrap optional parts in `[ ]`. A group hides when a field inside it is empty,
  so `{song}[ ({year})]` drops the brackets when the year isn't known.
- Fields joined by a separator (` · `, ` - `, `, `, ` | `) work as a list. An
  empty one is skipped along with its separator, so
  `[{difficulty} · {instrument} · {modifiers}]` reads "Expert · Pro Drums" when
  you play without modifiers.
- A note appears under the line if it has a typo.

| Group | Fields |
|---|---|
| Song | `{song}` `{artist}` `{album}` `{year}` `{genre}` `{charter}` `{playlist}` `{source}` `{length}` |
| Progress (Live) | `{time}` `{progress}` `{elapsed}` `{remaining}` |
| Your Part | `{instrument}` `{difficulty}` `{modifiers}` `{speed}` `{profile}` |
| Previous Best | `{best_accuracy}` `{best_score}` `{best_stars}` `{plays}` |
| Results | `{accuracy}` `{score}` `{stars}` `{stars_n}` `{fc}` `{new_best}` `{best_delta}` `{notes}` `{streak}` `{mode}` |
| Session | `{last_song}` `{last_artist}` `{last_accuracy}` `{last_score}` `{session_songs}` `{session_time}` `{library}` |

The big image is the album cover found online, falling back to the song's
source icon and then the Clone Hero icon. The small image is your instrument
badge or the source icon. Discord shows link buttons to other people only.

### Album Art From Your Song Folders (Experimental)

Discord can only show images from the web. CH Presence can post a song's
`album.png` to a **webhook** in a private channel you own and show it from
there. Create a webhook in a server you own, paste its URL on the Discord page,
tick **Use Album Art From Song Folders**, and press **Send Test Image**.

Each new song posts one image to that channel. Songs without an album image,
and packed `.sng` songs, use the online lookup. Keep the URL private: anyone
who has it can post in that channel.

### What Clone Hero Reports

Clone Hero writes the current song when it starts, and your instrument,
difficulty, modifiers and score only when it **ends**. So:

- **Your part during a song** is the part you played last (the default) or a
  fixed choice, set on the Clone Hero page. The results card always shows the
  real values.
- **Live score** isn't available. Your score appears on the results card, and
  your saved best can be shown during the song.
- **Pausing** isn't reported, so the song timer keeps running.
- **The song list's sort and section** aren't saved anywhere, so browsing shows
  "Choosing Song" with your part and session stats.

Clone Hero 1.1 has its own small Discord integration. If it's active too,
Discord may show both activities.

### Files and Privacy

- Settings live in `CHPresence_settings.json` next to the app, with the log and
  small album art caches.
- Clone Hero's files are only read. The one exception is `settings.ini`, changed
  only when you press a button on the Clone Hero page, while Clone Hero is
  closed, and backed up first as `settings.ini.chpresence.bak`.
- Album art lookups send just the artist and song title to iTunes and Deezer.
  Pick another big-image option to turn them off.
- With song-folder album art on, each new song's cover is posted to the webhook
  you set up, and nowhere else.

---

## Repository Layout

```
.
├── run.py                  Entry point
├── requirements.txt        PySide6, psutil
├── chpresence.spec         PyInstaller spec (Windows)
├── build.bat / build.sh    One-shot standalone builds
├── ruff.toml               Lint settings
├── chpresence/
│   ├── chdata.py           Clone Hero process, folders, settings.ini, currentsong.txt, scorestats.json
│   ├── songcache.py        songcache.bin reader (album, year, length, checksum)
│   ├── scoredata.py        scoredata.bin reader (saved bests), source names and icons
│   ├── presence.py         Phase tracker and Discord activity builder
│   ├── templates.py        Card template language and field list
│   ├── presets.py          The nine ready-made choices for each card line
│   ├── samples.py          Built-in songs, preview samples and Test Mode
│   ├── discord_ipc.py      Discord IPC client (named pipe / unix socket)
│   ├── artwork.py          Online album art lookup with a disk cache
│   ├── localart.py         Song-folder album art via a Discord webhook
│   ├── engine.py           Qt glue: polling, background loads, pushing updates
│   ├── config.py           JSON settings and their migrations
│   ├── icons.py            Generated app icon and instrument badges
│   ├── licenses.py         License and attribution text shown in the app
│   ├── app.py              Tray app, single instance, logging
│   ├── assets/             App icon for the exe
│   └── ui/                 Settings window, widgets, card preview, theme
├── tools/                  Tests, mock Discord, fixtures, screenshot scripts
├── images/                 README screenshots (generated sample data)
└── LICENSES/               License texts of bundled third-party components
```

---

## Building

CH Presence runs from source with Python 3.10 or newer:

```bash
pip install -r requirements.txt
python run.py --show
```

To build a standalone binary that bundles Python and Qt:

```bash
build.bat        # Windows  ->  dist\chpresence.exe
bash build.sh    # macOS    ->  dist/chpresence.app
bash build.sh    # Linux    ->  dist/chpresence
```

The build takes a few minutes and is around 45 MB, because Qt is bundled.

Run the tests (no Clone Hero or Discord needed) and the linter:

```bash
python tools/test_core.py     # parsing, templates, phase tracking, payloads
python tools/test_ipc.py      # Discord pipe protocol against a mock Discord (Windows)
python tools/e2e.py           # fake Clone Hero + mock Discord + the real engine (Windows)
python -m ruff check .        # lint (pip install ruff)
```

`python tools/readme_shots.py` regenerates the screenshots in `images/`.

---

## AI Disclosure

CH Presence was made with AI coding assistance, and directed and tested by the
project's maintainer. The same statement appears in the app's About page.

---

## License

CH Presence is released under the [MIT License](LICENSE).

### Third-Party Licenses

The standalone builds bundle the components below, which keep their own
licenses. Their full texts are in [`LICENSES/`](LICENSES) and in the app under
**About → Open-Source Licenses**.

<img src="images/licenses.png" width="640" alt="The Open-Source Licenses dialog: a list of bundled components and the selected component's license text">

| Component | License | Text |
|---|---|---|
| Qt 6 / Qt for Python (PySide6, Shiboken6) | LGPL-3.0 | [LGPL-3.0](LICENSES/LGPL-3.0.txt), [GPL-3.0](LICENSES/GPL-3.0.txt) |
| Python, incl. OpenSSL (Apache-2.0) and libffi (MIT) | PSF-2.0 | [Python](LICENSES/Python.txt) |
| psutil | BSD-3-Clause | [psutil](LICENSES/psutil.txt) |
| PyInstaller bootloader | GPL-2.0 with Bootloader Exception | [PyInstaller](LICENSES/PyInstaller.txt) |

Qt is used unmodified under the LGPL v3 and loaded as separate libraries. This
repository contains the app's full source and build scripts, so you can rebuild
it against a modified Qt. Qt's source code is available from
[download.qt.io](https://download.qt.io/official_releases/QtForPython/), and the
libraries Qt itself includes are listed in
[Licenses Used in Qt](https://doc.qt.io/qt-6/licenses-used-in-qt.html).

All artwork in this repository (icons, badges, screenshots) is generated by the
project and covered by its MIT license. Album covers and source icons shown
while the app runs are fetched from the web and belong to their owners.

CH Presence is not affiliated with or endorsed by Clone Hero or Discord. Clone
Hero and Discord are trademarks of their respective owners.
