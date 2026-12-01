# Changelog

## 0.2.0 - 2026-12-01

- Twelve new layouts: camera strips beside slides (`slide-cam-strip-right`, `slide-cam-strip-left`, `split-40-60`, `slide-two-strips`, `slide-cams-2x2`), panels (`panel-3-strips`, `panel-5-strips`), sign-language interpreters (`sign-side`, `slide-cam-strip-sign`), `l-bar`, and for wide screens `wide-slide-strips` and `wide-panel-strips`.
- `"cover": true` on a layer keeps the picture's 16:9 shape and trims what does not fit, written as the layer mask PixelFlow uses (or a source crop at the left or top edge of a screen).
- `inspect` shows the visible part of trimmed layers; `verify` checks masks and crops and warns about source crops, which are not yet checked on a device.
- `references/PATTERNS.md`: know-how for talks, panels, hybrid events, interpreters, return monitors and LED walls, with sources.
- Two new fictional examples: `talk-strips.json` and `five-returns.json` (a projector and five return monitors).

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
