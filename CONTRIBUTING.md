# Contributing

Thank you for considering a contribution to CH Presence.

## Filing Issues

Use the issue templates under the Issues tab. Reports about what the presence
shows are easier to triage with:

- your OS and Clone Hero version (standalone or installed)
- whether Export Current Song is on
- your Card lines
- the relevant lines of `CHPresence.log` (Settings → General → Open Log)

## Pull Requests

Open a pull request against `main` and complete the template.

- Describe the change and link the related issue.
- Say how it was tested: the test scripts, a real Clone Hero session, a real
  Discord client, or all three.
- Keep one logical change per pull request.

Check that the app launches, the tests pass and the linter is clean:

```bash
pip install -r requirements.txt ruff
python tools/test_core.py     # parsing, templates, phase tracking, payloads
python tools/test_ipc.py      # Discord pipe protocol (Windows)
python tools/e2e.py           # fake Clone Hero + mock Discord + engine (Windows)
python -m ruff check .        # lint (settings in ruff.toml)
```

For changes that affect parsing a Clone Hero file, add or extend a fixture and a
matching assertion in `tools/test_core.py`.

## Licensing

CH Presence is MIT licensed, and contributions are accepted under the same
license. By opening a pull request you agree your change is licensed as MIT.

- Only add code, assets or dependencies whose license is compatible with MIT,
  and credit them: an entry in `chpresence/licenses.py`, the license text in
  `LICENSES/`, and a row in the README's Third-Party Licenses section.
- Don't commit anything copied from Clone Hero, Discord or a website without a
  compatible license: no logos, icons, album art, fonts or code snippets.
- Don't commit personal data: settings files, Clone Hero save files (`*.bin`,
  `scorestats.json`, `profiles.ini`), logs, or screenshots showing a real
  Discord account. README screenshots use generated sample data
  (`tools/readme_shots.py`).

## AI Assistance

CH Presence was made with AI coding assistance, and AI-assisted contributions
are welcome. You are responsible for what you submit: read it, test it, and
say in the pull request that AI tools were used.

## House Conventions

- **Only use what Clone Hero writes to disk.** The app reads `currentsong.txt`,
  `scorestats.json`, `songcache.bin`, `scoredata.bin` and `sources.txt`. It
  never reads game memory or injects into the game. Verify file behaviour
  against a real Clone Hero build, and document findings in the module
  docstring (see `chpresence/chdata.py`).
- **Clone Hero's files are read-only.** The exception is `settings.ini`, edited
  only when the user presses a button on the Clone Hero page, while Clone Hero
  is closed, and with a backup (`chdata.write_settings_ini`).
- **The core stays Qt-free.** `chdata`, `songcache`, `scoredata`, `presence`,
  `templates`, `presets`, `samples`, `discord_ipc` and `artwork` import no Qt,
  which keeps them testable in isolation. Qt glue lives in `engine`, `app` and
  `ui/`.
- **Settings are JSON only** (`chpresence/config.py`). The registry is never
  used. When a default changes, add a migration that moves only values equal
  to the old default; text the user typed is never rewritten.
- **Each card line's default is its first preset** (`chpresence/presets.py`).
- **Interface text.** Title Case for headings, buttons, labels and menu items;
  sentence case for explanations. Keep explanations to a sentence or two.
- **Artwork is drawn in code.** Icons and badges are QPainter vector art in
  `chpresence/icons.py`. Don't add emoji, font glyphs or image files.
- **Respect Discord's limits.** At most 5 activity updates per 20 seconds (the
  worker sends one per 4), text fields of 2 to 128 characters, two buttons.

See [`README.md`](README.md) for the feature tour and the build workflow.
