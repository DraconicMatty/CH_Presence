<div align="center">
  
# CH Presence

Discord Rich Presence for [Clone Hero](https://clonehero.net/). Share the song you're currently playing on your Discord profile, including album art, current instrument, difficulty, modifiers, song progress and much more.

<img src="images/presence_cards.png" width="780" alt="Four example Discord cards: playing a song with a timer, the same song with a progress bar, a results screen, and the menus">
</div><br>

> [!IMPORTANT]
> CH Presence is an independent project and has no affiliation with Clone Hero, Discord or their staff. **DO NOT** send support requests or questions regarding CH Presence to the Clone Hero or Discord teams. Please open issues here to report bugs or request features, or message me directly for general discussion.

## AI Disclosure
CH Presence was made with AI coding assistance, and I respect your right to be made aware of that fact and your decision to not interact with the project for that reason if you so choose.

GUI planning and mockups for the interface were built in CorelDRAW, and business logic and design goals were written up in Notepad++ before any AI involvement. The inevitable tweaking, generated text review/replacement, testing and documentation were done manually. Like most things, you get out what you put in.

## Reason For Existing

I made this app so my friends could know exactly when I would be finished a song, reducing the number of message pings in my ear during complicated drum fills...

You can choose between either the "Listening to" or "Playing" card types. Each type has three configurable sub-types based on what you're doing in-game: Playing a song, viewing the results screen, or navigating songlists/menus. The displayed text for each sub-type is fully configurable, including hover/tooltip text for the main and sub images.

To help customize your card style more easily, there is a demo mode which emulates selecting and playing a song, then viewing the results screen, all without needing Clone Hero open.

CH Presence is, for the most part, read-only and does not modify CH or its files. The only exception is settings.ini, to turn on the currentsong.txt export option.

## Screenshots

<div align="center">
<p>
<img src="images/status.png" width="80%" alt="Status page with Demo Mode and the preview cards">
</p>
<p>
<img src="images/card_text.png" width="80%" alt="Card page with a dropdown for each line">
</p>
</div>

## Download

The current releases can be found on the [Releases](https://github.com/DraconicMatty/CH_Presence/releases) page. The builds aren't code-signed, so expect the usual OS security warnings.

Unfortunately I'm not able to test the Linux and MacOS builds myself, so **consider them experimental for now**. If you do try them and experience problems, please open an issue and I'll look into it. I am happy to entertain AI pull requests as well, as long as they have been properly vetted by a competent human before submission.

## Getting Started

> [!IMPORTANT]
> CH Presence requires you to create a personal Discord application for it to bind to. A Discord application belongs to your account, and Discord holds you responsible for how it's used. Any program you give its ID to can put text, images and links on your profile in its name.
>
> **Only do this with software you trust**, and never share a Client Secret or Bot Token: those let others act as your application and sharing them will almost certainly get you into trouble!
>
> Do not invite others to join the personal app you create, as this will allow them to change your account's rich presence.
>
> Always download software from trusted sources. This GitHub repository is currently the only official source for CH Presence source code and builds.

To make a personal application and link it to CH Presence, perform the following steps:

1. Go to the [Discord Developer Portal](https://discord.com/developers/applications) using that link, or even better, by searching for it yourself. Log in, then click the New Application button in the top right.
2. Name your application **CH Presence**, then read and agree to the Discord Developer ToS and PP.
3. You'll be taken to the app info page. Click the Copy button under **Application ID**.
4. Open CH Presence. The app opens to the Discord tab if no application ID is saved - paste your application ID there. You should see "Connected as YourUsername" in green.
5. Click the "Save Badges..." button and pick a folder on your computer - CH Presence will place all of the instrument icons there.
6. Go back to your application page on the Discord Developer Portal, then navigate to Rich Presence > Art Assets. Click the "Add Image(s)" button and select all of the instrument icons.
7. Go to the Status tab and click Start Demo. You should see your discord status change to show the emulated demo card run - 5 seconds of browsing menus, then playing the song, then 30 seconds of the results card. You can stop the test at any time. Note that to comply with Discord ToS, demo mode shows "CH Presence Test" instead of "Clone Hero" so as not to break the rule of impersonating apps. Proxying another app's status appears to be within ToS, so "Clone Hero" will show when actually playing Clone Hero.
8. On the Clone Hero tab or within Clone Hero itself, turn on **Export Current Song** (in Settings > General > Streamer Settings in CH). Once done, in CH Presence, click the **Use Enhanced Format** button.

For most people, setup is now done, and you can close the main window to collapse it to the system tray. CH Presence will detect your Clone Hero directory the first time you open Clone Hero with CH Presence running, and you'll use the default card settings. You can double-click or right-click on the app icon in the system tray to bring up the main window again.

If your Clone Hero directory is not detected or the wrong directory is detected, you can set it manually - it will be the folder where settings.ini and currentsong.txt (only when CH is running) are.

## Instrument Icons:

<div align="center">
<img src="images/badges.png" width="420" alt="Ten round instrument badges">
</div>

## Custom Lines

On the Card tab, several options are available in the dropdowns to change what text is shown on the cards. If none of them meet your needs, you can choose the **Custom…** options and construct your own. Tags can be typed manually or added through a dropdown found by clicking the **{ }** button to the right of input fields. The basic rules are:

- `{field}` inserts a value.
- `[ ... ]` hides when a field inside it is empty: `{song}[ ({year})]`.
- Fields joined by ` · `, ` - `, `, ` or ` | ` skip the empty ones.

## Limitations

Clone Hero only reports your instrument, difficulty and score when a song ends, so if you change instruments mid-session, it will report incorrectly for the next song. There is also no way to grab the live score (without modifying the Clone Hero app binary) so only the results of the last song, or your best results from your song library can be shown. Pausing also isn't detected - your song play/remaining time will keep ticking away while paused.

Discord also can't pipe image files from your PC to the rich presence app, so album art is looked up online via MusicBrainz. There is an experimental option on the Discord page to upload local artwork to a private channel on your own Discord server and then use that but there are very few cases where this would be useful.

## Privacy

It's important to know what data apps collect, how it's used and where it goes. This is what CH Presence does:

- Album art lookups send the artist, song title and album to MusicBrainz.
- Covers load from the Cover Art Archive, and the Clone Hero icons from Clone Hero's webserver.
- Local Album Art, off by default, posts covers from your song folders to a Discord channel you choose.
- There are no analytics and no update checks. The **Pause Sharing** option stops all lookups and uploads too.
- Clone Hero's files are only read, apart from `settings.ini` as noted above.
- The original settings.ini is backed up when it is changed by CH Presence, just in case.
- A log file "CHPresence.log" is written next to the settings to help debug the app.
- Logging is on by default but can be permanently disabled on the **General** page.

## Building

```bash
pip install -r requirements.txt
python run.py --show          # run from source (Python 3.10+)

build.bat                     # Windows      ->  dist\chpresence.exe
bash build.sh                 # macOS, Linux ->  dist/
```

For more details on building the app yourself, see [`CONTRIBUTING.md`](CONTRIBUTING.md), and
[`DEVELOPER_NOTES.txt`](DEVELOPER_NOTES.txt).

## Resource Disclosure

Permission has been asked for and received by the CH developers regarding use of the CH logo, only as a rich presence icon when browsing menus/songlists. It is loaded from https://sources.clonehero.net/icons/ch.png directly to Discord, and is not used anywhere in the main CH Presence app or included in the source or builds. Album art is sourced from MusicBrainz, compliant with their ToS, with matching non-commercial supporter account. Thorough research was done on the dependencies used to ensure compliance with their licenses, EULAs etc. They belong to their respective owners, and are not included in this repository or its builds. Rights holders who want something changed or removed can [open an issue](https://github.com/DraconicMatty/CH_Presence/issues).

## License

CH Presence is licensed under [MIT](LICENSE). Dependencies are listed below, with details in [`LICENSES/`](LICENSES).<br><br>
Qt is unmodified and loaded as separate libraries, so you can rebuild against your own Qt base if you like.<br>
Qt and Python have their own dependencies. Details are in [`LICENSES/third_party/`](LICENSES/third_party).

| Dependency | License |
|---|---|
| [Qt 6 / Qt for Python (PySide6, Shiboken6)](https://download.qt.io/official_releases/QtForPython/) | [LGPL-3.0-only](LICENSES/LGPL-3.0.txt) ([GPL-3.0](LICENSES/GPL-3.0.txt)) |
| Python, incl. OpenSSL and libffi | [PSF-2.0](LICENSES/Python.txt) |
| psutil | [BSD-3-Clause](LICENSES/psutil.txt) |
| PyInstaller bootloader | [GPL-2.0-or-later with Bootloader Exception](LICENSES/PyInstaller.txt) |

A list of dependencies and their licenses can also be found in the About page in the app. This project would not be possible without them - if possible, please show them some support and consider donating to them!

> [!IMPORTANT]
> CH Presence and its developers have no affiliation with or endorsement by Clone Hero, Discord, MusicBrainz, the Cover Art Archive, YouTube or Spotify. Their names and logos belong to their owners.
