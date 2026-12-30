<div align="center">

# CH Presence

Discord Rich Presence for [Clone Hero](https://clonehero.net/), on a card you design.

[![Version](https://img.shields.io/badge/version-v0.1.28-success)](#)
[![Python](https://img.shields.io/badge/python-%E2%89%A53.10-informational)](#)
[![Qt](https://img.shields.io/badge/GUI-PySide6%20%2F%20Qt6-41cd52)](#)
[![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)](#)
[![License](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

<img src="images/presence_cards.png" width="780" alt="Four example Discord cards: playing a song with a timer, the same song with a progress bar, a results screen, and the menus">

</div>

---

## Features

- **Live Song Card.** Song, artist, album art and progress.
- **Your Part and Scores.** Instrument, difficulty, modifiers, saved best and results.
- **Your Design.** Ready-made choices for every line, or build your own from 39 fields.
- **Live Preview.** See the card as Discord draws it.
- **Demo Mode.** Try your card on Discord without Clone Hero running.
- **Set and Forget.** Runs in the tray and clears your status when the game closes.
- **Read-Only.** No mods, no memory reading.

---

## Screenshots

| Status and Demo Mode | Card: Type and Style |
|---|---|
| ![Status page with Demo Mode and the preview cards](images/status.png) | ![Card page with the Playing and Listening choices](images/card.png) |
| **Card: Text** | **Discord Setup** |
| ![Card page text section with a dropdown for each line](images/card_text.png) | ![Discord page with the Application ID and setup steps](images/discord.png) |
| **Clone Hero** | **About** |
| ![Clone Hero page](images/clone_hero.png) | ![About page](images/about.png) |
| **Open-Source Licenses** | **Tray Menu** |
| ![Open-Source Licenses dialog](images/licenses.png) | ![Tray menu](images/tray_menu.png) |

<div align="center">
<img src="images/badges.png" width="520" alt="Ten round instrument badges">
</div>

---

## Download

Get the build for your platform from
[Releases](https://github.com/DraconicMatty/CH_Presence/releases).
Python isn't needed.

The builds aren't code-signed:

- **Windows:** SmartScreen may warn on first run. Click **More info → Run anyway**.
- **macOS** (Apple silicon): open the app once, then allow it under
  **System Settings → Privacy & Security → Open Anyway**.
- **Linux:** run `chmod +x` on the file first. It uses your desktop's own
  libraries. If it won't start, install `libxcb-cursor0` (Debian, Ubuntu) or
  `xcb-util-cursor` (Fedora, Arch).

Windows is the tested platform. The macOS and Linux builds are only checked to
start.

Each release lists SHA-256 checksums. To check a download, run
`Get-FileHash <file>` (Windows), `shasum -a 256 <file>` (macOS) or
`sha256sum <file>` (Linux) and compare the result.

---

## Getting Started

> [!IMPORTANT]
> CH Presence requires you to create a Discord application for it to bind to.
> A Discord application belongs to your account, and Discord holds you
> responsible for how it's used. Any program you give its ID to can put text,
> images and links on your profile in its name. Only do this with software
> you trust, and never share a Client Secret or Bot Token: those let others
> act as your application.
>
> Always download software from trusted sources. This GitHub repository is the
> only official source for CH Presence.

1. In the [Discord Developer Portal](https://discord.com/developers/applications),
   create an application named **Clone Hero** and copy its **Application ID**.
2. Run CH Presence and paste the ID on the **Discord** page.
3. In Clone Hero, turn on **Export Current Song** (Streamer Settings).
4. With Clone Hero closed, click **Use Enhanced Format** on the **Clone Hero**
   page. Album, Year and Length rely on it: without it they are only filled
   for songs found in your song library.

To try your card without the game, use **Demo Mode** on the **Status** page.
Its status reads **CH Presence Test**.
Right-click the tray icon for **Settings**, **Pause Sharing** and **Quit**.

For instrument badges, click **Save Badges…** on the Discord page and upload
the images under **Rich Presence → Art Assets** in the Developer Portal.

---

## Custom Lines

Each card line has nine ready-made choices. Pick **Custom…** to write your own:

- `{field}` inserts a value.
- `[ ... ]` hides when a field inside it is empty: `{song}[ ({year})]`.
- Fields joined by ` · `, ` - `, `, ` or ` | ` skip the empty ones.

<details>
<summary>All 39 Fields</summary>

| Group | Fields |
|---|---|
| Song | `{song}` `{artist}` `{album}` `{year}` `{genre}` `{charter}` `{playlist}` `{source}` `{length}` |
| Progress | `{time}` `{progress}` `{elapsed}` `{remaining}` |
| Your Part | `{instrument}` `{difficulty}` `{modifiers}` `{speed}` `{profile}` |
| Previous Best | `{best_accuracy}` `{best_score}` `{best_stars}` `{plays}` |
| Results | `{accuracy}` `{score}` `{stars}` `{stars_n}` `{fc}` `{new_best}` `{best_delta}` `{notes}` `{streak}` `{mode}` |
| Session | `{last_song}` `{last_artist}` `{last_accuracy}` `{last_score}` `{session_songs}` `{session_time}` `{library}` |

</details>

---

## Limits

Clone Hero only reports your part and score when a song **ends**, so:

- During a song, the card shows the part you played last, or one you choose.
- There is no live score. Your saved best can be shown instead.
- Pausing isn't detected.
- The song list's sort and section aren't available.

Discord can't show image files from your PC. Album art is looked up online; an
experimental option on the Discord page shows covers from your song folders.

---

## Privacy

- Clone Hero's files are only read. `settings.ini` changes only when you click
  a button, and the original is backed up.
- Album art lookups send the artist, song title and album to MusicBrainz.
- Discord and the app's previews load covers from the Cover Art Archive and
  icons from Clone Hero's server.
- Local Album Art, off by default, posts covers from your song folders to a
  Discord channel you choose.
- Pause Sharing stops the lookups and uploads too.
- There are no analytics and no update checks.
- A log file is written next to the settings. Turn it off on the **General**
  page.
- Settings are stored in `CHPresence_settings.json`, next to the app when that
  folder can be written to.

---

## Building

```bash
pip install -r requirements.txt
python run.py --show          # run from source (Python 3.10+)

build.bat                     # Windows      ->  dist\chpresence.exe
bash build.sh                 # macOS, Linux ->  dist/
```

Tests and conventions are in [`CONTRIBUTING.md`](CONTRIBUTING.md); the
architecture is in [`DEVELOPER_NOTES.txt`](DEVELOPER_NOTES.txt).

---

## AI Disclosure

CH Presence was made with AI coding assistance, and directed and tested by the
project's maintainer.

---

## License

[MIT](LICENSE). The builds bundle these components under their own licenses,
with full texts in [`LICENSES/`](LICENSES) and in the app under
**About → Open-Source Licenses**.

| Component | License |
|---|---|
| Qt 6 / Qt for Python (PySide6, Shiboken6) | [LGPL-3.0-only](LICENSES/LGPL-3.0.txt) ([GPL-3.0](LICENSES/GPL-3.0.txt)) |
| Python, incl. OpenSSL and libffi | [PSF-2.0](LICENSES/Python.txt) |
| psutil | [BSD-3-Clause](LICENSES/psutil.txt) |
| PyInstaller bootloader | [GPL-2.0-or-later with Bootloader Exception](LICENSES/PyInstaller.txt) |

Qt is used unmodified and loaded as separate libraries, so you can rebuild the
app against your own Qt.
[Qt source](https://download.qt.io/official_releases/QtForPython/)

Qt and Python contain other projects' code, such as FreeType, libpng and
PCRE2. Their notices are in [`LICENSES/third_party/`](LICENSES/third_party)
and in the same dialog.

### Icons and Album Covers

The Clone Hero icon and source icons on the card are loaded from Clone Hero's
server at run time. Album covers are found through
[MusicBrainz](https://musicbrainz.org), whose core data is released under
[CC0](https://creativecommons.org/publicdomain/zero/1.0/), and loaded from the
[Cover Art Archive](https://coverartarchive.org). They belong to their owners,
and none are included in this repository or the builds. As of December 2026 we
found no Clone Hero terms that prohibit linking to its icons. Rights holders
who want something changed or removed can
[open an issue](https://github.com/DraconicMatty/CH_Presence/issues).

CH Presence and its developers have no affiliation with or endorsement by Clone
Hero, Discord, MusicBrainz, the Cover Art Archive, YouTube or Spotify. Their
names and logos belong to their owners.
