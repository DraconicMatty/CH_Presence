# Description

Summarise what this change does and why. Reference any related issue.

Related issue:

# Test Plan

How was this change tested? Cite the test scripts, and any real Clone Hero
version or Discord client the change was verified against.

- [ ]

# Checklist

- [ ] Conventions in `CONTRIBUTING.md` followed
- [ ] App launches; `tools/test_core.py`, `tools/test_ipc.py` and `tools/e2e.py`
      pass; `python -m ruff check .` is clean
- [ ] Changes to Clone Hero file parsing have a matching fixture and assertion
      under `tools/`
- [ ] Settings changes go through `chpresence/config.py` (no registry use)
- [ ] Any new third-party code, asset or dependency is MIT-compatible and
      listed in `chpresence/licenses.py`, `LICENSES/` and the README
- [ ] AI assistance, if used, is mentioned above
