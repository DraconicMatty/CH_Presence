# Contributing

## Issues

Use the issue templates. Include your OS, Clone Hero version and the relevant
lines of `CHPresence.log` (**General → Open Log**), with names and folder
paths removed.

## Pull Requests

One logical change per pull request, against `main`. Say how you tested it.

```bash
pip install -r requirements.txt ruff
python tools/test_core.py     # core tests (any OS)
python tools/test_ipc.py      # Discord protocol (Windows)
python tools/e2e.py           # end to end (Windows)
python tools/test_ui.py       # the settings window and tray (Windows, 5 minutes)
python -m ruff check .        # lint
```

Close Discord before the Windows tests: they stand in for it.

Changes to Clone Hero file parsing need a fixture and an assertion in
`tools/test_core.py`. Changes to the interface need a check in `tools/ui/`.

## Licensing

Contributions are accepted under the project's MIT license.

- New code, assets and dependencies must be MIT-compatible and credited in
  `chpresence/licenses.py`, `LICENSES/` and the README.
- After changing the PySide6 or Python version of the builds, run
  `python tools/third_party_notices.py` and commit `LICENSES/third_party/`.
- Nothing copied from Clone Hero, Discord or the web: no logos, icons, album
  art, fonts or code.
- No personal data: settings files, save files, logs, or screenshots of a real
  Discord account.

## AI Assistance

AI-assisted contributions are welcome. Read and test what you submit, and say
in the pull request that AI tools were used.

## Conventions

- **Disk only.** Use what Clone Hero writes to disk. No memory reading or
  injection.
- **Read-only.** The one exception is `settings.ini`: on a button press, with
  Clone Hero closed, backed up first.
- **Qt-free core.** Qt belongs in `engine`, `app` and `ui/` only.
- **JSON settings.** No registry. When a default changes, migrate only values
  equal to the old default; never rewrite text the user typed.
- **Presets.** Each card line's default is its first preset.
- **Interface text.** Title Case for headings, buttons, labels and menu items.
  Explanations are one short sentence, or left out.
- **Artwork is drawn in code.** No emoji, font glyphs or image files.
- **Discord's limits.** 5 updates per 20 seconds, 2 to 128 characters per
  field, two buttons.

Architecture and verified file formats are in
[`DEVELOPER_NOTES.txt`](DEVELOPER_NOTES.txt).
