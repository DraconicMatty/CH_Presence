# Security Policy

## Reporting a Vulnerability

Report security problems privately through GitHub's
[private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability),
not in a public issue.

## Scope

- **Files.** Writing files it has no reason to, changing a Clone Hero file
  other than `settings.ini`, or a crafted song or data file the app mishandles.
- **Discord IPC.** The local pipe and socket client.
- **Network.** Album art lookups, preview images and the webhook upload:
  anything that sends more than an artist, song title and album, or exposes
  the webhook URL.
- **Links.** Any way to make the card's buttons open something other than the
  two built-in searches.
- **Text injection.** Song metadata shown on a Discord profile.

Report problems in Qt, Python, psutil, Discord or the operating system to
those projects.
