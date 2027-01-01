# CH Presence

Discord Rich Presence for [Clone Hero](https://clonehero.net/). Shows the song you're playing on your Discord profile, including album art, current instrument, difficulty, modifiers, song progress and much more.

<img src="images/presence_cards.png" width="780" alt="Four example Discord cards: playing a song with a timer, the same song with a progress bar, a results screen, and the menus">

## AI Disclosure

CH Presence was made with AI coding assistance, and I respect your right to be made aware of that fact.

However, it is not AI slop - significant work was done to draft full business logic, expected behaviors, illustrate concept art for the entire interface (I use CorelDRAW) and choose the best cross-platform framework before AI was involved at all. Many days were spent tweaking the results and testing for bugs and intended behavior until it was deemed release-ready by me.

## Resource Disclosure

Permission was asked for and received by the CH developers regarding use of the CH logo and name as used in the project. Album art is sourced from MusicBrainz, compliant with their ToS, with matching non-commercial supporter account. Thorough research was done on the dependencies used to ensure compliance with their licenses, EULAs etc. A list of dependencies and their licenses can be found in the About page in the app - this project would not be possible without them. If possible, please show them some support and consider donating to them!

## Details

I made this app because I wanted my friends to be able to know when I would be finished a song without getting bunch of message pings in my ear during complicated drum fills. :')

You can choose between either the "Listening to" or "Playing" card type. Each type has three configurable sub-types based on what you're doing in-game: Playing a song, viewing the results screen, or navigating songlists/menus. The displayed text for each sub-type is fully configurable, including hover/tooltip text for the main and sub images.

To help customize your card style, there is a demo mode which emulates selecting and playing a song, then viewing the results screen without Clone Hero open.

CH Presence is, for the most part, read-only and does not modify CH or its files. The only exception is settings.ini, to turn on the currentsong.txt export option.

<p>
<img src="images/status.png" width="49%" alt="Status page with Demo Mode and the preview cards">
<img src="images/card_text.png" width="49%" alt="Card page with a dropdown for each line">
</p>

## Download

The current releases can be found on the [Releases](https://github.com/DraconicMatty/CH_Presence/releases)page.

The builds aren't code-signed, so expect the usual OS security warnings.

Unfortunately I'm not able to test the Linux and MacOS builds myself, so consider them experimental for now. If you do try them and experience problems, please open an issue and I'll look into it. I am happy to entertain AI pull requests too as long as they have been properly vetted by a competent human beforehand.

## Getting Started

> [!IMPORTANT]
> CH Presence requires you to create a personal Discord application for it to bind to. A Discord application belongs to your account, and Discord holds you responsible for how it's used. Any program you give its ID to can put text, images and links on your profile in its name.
>
> Only do this with software you trust, and never share a Client Secret or Bot Token: those let others act as your application and sharing them will almost certainly get you into big trouble!
>
> Always download software from trusted sources. This GitHub repository is currently the only official source for CH Presence source code and builds.

1. In the [Discord Developer Portal](https://discord.com/developers/applications), create an application named **Clone Hero** and copy its **Application ID**. The name is what shows on your card.
2. Run CH Presence and paste the ID on the **Discord** page.
3. In Clone Hero, turn on **Export Current Song** in Streamer Settings.
4. Close Clone Hero and click **Use Enhanced Format** on the **Clone Hero** page. Album, Year and Length need it. Without it they're only filled in for songs found in your song library.

Right-click the tray icon for **Settings**, **Pause Sharing** and **Quit**.

To try the card without the game, use **Demo Mode** on the **Status** page.
While a demo runs, the status reads **CH Presence Test**.

The small instrument badges are optional. Click **Save Badges…** on the
Discord page, then upload the images under **Rich Presence → Art Assets** in
the Developer Portal.

<img src="images/badges.png" width="420" alt="Ten round instrument badges">

## Custom Lines

Pick **Custom…** in any line's dropdown to write your own. The **{ }** button
next to it lists every field.

- `{field}` inserts a value.
- `[ ... ]` hides when a field inside it is empty: `{song}[ ({year})]`.
- Fields joined by ` · `, ` - `, `, ` or ` | ` skip the empty ones.

## Limitations

Clone Hero only reports your instrument, difficulty and score when a song
ends. So during a song the card shows the part you played last (or one you
pick), and there's no live score, though your saved best can be shown. Pausing
isn't detected, and the song list's sort and section aren't available.

Discord can't show image files from your PC, so album art is looked up online.
An experimental option on the Discord page uses the covers in your song
folders instead.

## Privacy

- Album art lookups send the artist, song title and album to MusicBrainz.
  Covers load from the Cover Art Archive, and the Clone Hero icons from Clone
  Hero's server.
- Local Album Art, off by default, posts covers from your song folders to a
  Discord channel you choose.
- There are no analytics and no update checks. **Pause Sharing** stops the
  lookups and uploads too.
- Clone Hero's files are only read, apart from `settings.ini` when you click
  a button to change it. The original is backed up.
- A log file is written next to the settings. Turn it off on the **General**
  page.

## Building

```bash
pip install -r requirements.txt
python run.py --show          # run from source (Python 3.10+)

build.bat                     # Windows      ->  dist\chpresence.exe
bash build.sh                 # macOS, Linux ->  dist/
```

Tests and conventions are in [`CONTRIBUTING.md`](CONTRIBUTING.md), and
[`DEVELOPER_NOTES.txt`](DEVELOPER_NOTES.txt) explains how it all works.

## AI Disclosure

CH Presence was made with AI coding assistance, and directed and tested by the
project's maintainer.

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
