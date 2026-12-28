# Contributing

Thank you for considering a contribution to CH Presence.

## Filing Issues

Use the issue templates under the Issues tab. Reports about what the presence
shows are easier to triage when they include the OS, the Clone Hero version
(standalone or installed), whether "Export Current Song" is on, your Card
templates, and the relevant lines of `CHPresence.log` (Settings → General →
Open log).

## Pull Requests

Open a pull request against `main` and complete the pull request template.

- Describe the change and link the related issue
- Note how the change was tested (the test scripts, a real Clone Hero session,
  a real Discord client, or all three)
- Keep one logical change per pull request

Verify the app launches and the test scripts pass before submitting:

```bash
pip install -r requirements.txt
python tools/test_core.py     # parsing, templates, phase tracking, payloads
python tools/test_ipc.py      # Discord pipe protocol (Windows)
python tools/e2e.py           # fake Clone Hero + mock Discord + engine (Windows)
```

For changes that affect parsing a Clone Hero file, add or extend a fixture and a
matching assertion in `tools/test_core.py` so the behaviour is covered.

## Licensing

CH Presence is MIT licensed, and contributions are accepted under the same
license (by opening a pull request you agree your change is licensed as MIT).

- Only add code, assets or dependencies whose license is compatible with MIT,
  and credit them: an entry in `chpresence/licenses.py`, the license text in
  `LICENSES/`, and a row in the README's "Third-party licenses" section.
- Don't commit anything copied from Clone Hero, Discord, or a website without a
  compatible license: no logos, icons, album art, fonts or code snippets.
- Don't commit personal data: settings files, Clone Hero save files
  (`*.bin`, `scorestats.json`, `profiles.ini`), logs, or screenshots showing a
  real Discord account. Screenshots for the README use the generated sample
  data (`tools/readme_shots.py`).

## House Conventions

- **Only use what Clone Hero writes to disk.** The app reads `currentsong.txt`,
  `scorestats.json`, `songcache.bin`, `scoredata.bin` and CH's `sources.txt`;
  it never reads game memory or injects into the game. Verify file behaviour
  against a real Clone Hero build before relying on it, and document findings
  in the module docstring (see `chpresence/chdata.py`).
- **Clone Hero's files are read-only**, except `settings.ini`, which is edited
  only when the user presses a button on the Clone Hero page, only while
  Clone Hero is closed, and with a backup (`chdata.write_settings_ini`).
- **The core stays Qt-free.** `chdata`, `songcache`, `scoredata`, `presence`,
  `templates`, `discord_ipc` and `artwork` import no Qt, which is what keeps
  them testable in isolation. Qt glue lives in `engine`, `app` and `ui/`.
- **Settings are human-readable JSON only** (`chpresence/config.py`,
  `CHPresence_settings.json` next to the app); the registry is never used.
- **Artwork is drawn in code.** Icons and badges are QPainter vector art in
  `chpresence/icons.py`; don't pull in emoji/font glyphs or image files.
- **Respect Discord's limits**: at most 5 activity updates per 20 s (the worker
  enforces one per 4 s), text fields 2–128 characters, two buttons.

See [`README.md`](README.md) for the feature tour and the build workflow.
