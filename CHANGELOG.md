# Changelog

## 0.1.1 - 2026-12-01

- Release zip: images used by the README and references are included, Python cache files are left out.

## 0.1.0 - 2026-12-01

First release.

- `inspect`, `apply`, `verify`, `resync` and `layouts` commands (`scripts/pfpreset.py`, Python standard library only).
- Twenty named layouts, including five for screens wider than 16:9, worked out from each screen's real size.
- Rectangles in pixels or percent; `same:<role>` copies another screen and adapts it to that screen's size.
- Screens made of several outputs are written (not yet checked on a device).
- Checks: checksum and archive, database integrity, screen IDs, both copies of every layer position, layers outside a screen (warning).
- Four fictional example scenes files.
