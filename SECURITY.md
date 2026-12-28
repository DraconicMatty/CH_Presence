# Security Policy

## Reporting a Vulnerability

If you believe you have found a security vulnerability in this project, please
report it privately using GitHub's
[Private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
feature, which is enabled on this repository. This sends the report directly to
the maintainers without making it public.

Please do not file public issues for security-sensitive problems.

For non-security bugs, file a regular issue using the templates under the Issues
tab.

## Scope

This policy covers the application source under `chpresence/`, `run.py`, and
the packaging specs. Reports in these areas are in scope and welcome:

- **File handling**: anything that makes the app write outside its own folder,
  or touch a Clone Hero file other than `settings.ini` (and that only on an
  explicit button press), or that a crafted song name / chart file / Clone Hero
  data file could exploit.
- **Discord IPC**: the local pipe/socket client in `chpresence/discord_ipc.py`.
- **Network**: the album art lookups (iTunes / Deezer search APIs), image
  fetching for the preview, and the optional webhook upload of song-folder
  album art (`chpresence/localart.py`); anything that leaks more than an
  artist and song title, exposes the webhook URL, or fetches from somewhere
  unexpected.
- **Text injection**: song metadata ends up on a public Discord profile;
  markup is stripped (`chpresence/markup.py`) and fields are length-limited.

Vulnerabilities in PySide6 / Qt, Python, psutil, the Discord client, or the
operating system should be reported to those projects' own security channels.
