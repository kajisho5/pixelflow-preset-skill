---
name: pixelflow-preset-skill
description: Writes presets for PIXELHUE switchers (P10, P20, Q8, P80) into a PixelFlow project file (.uprj) from a show rundown, cue sheet or script, then checks the result. Handles HD, 4K and wide screens, picture-in-picture, split screens, thin camera strips, panels, sign-language interpreters and several return monitors. Use when the user wants PixelFlow presets built from a rundown, wants presets in a .uprj changed or checked, or mentions PixelFlow, P20 presets, 台本からプリセット, 進行表, 返し, or プリセット作成. Unofficial; not affiliated with Pixelhue Technology Ltd.
license: MIT
compatibility: Requires Python 3.11 or newer (standard library only). Checked with PixelFlow project database 1.0.22.
metadata:
  author: kajisho5
  version: "0.2.0"
---

# PixelFlow preset skill

Unofficial tool. PIXELHUE is a trademark of Pixelhue Technology Ltd.

The script is `scripts/pfpreset.py`. Run it with `python3`. It never changes
the file it reads; every write goes to a new file.

## Before you start

You need a `.uprj` exported from PixelFlow in which a person has already:

1. created the screens and mapped their outputs,
2. saved at least one preset with a layer on a main screen (its structure is
   copied; a file without one is refused).

Ask for the rundown or script, and for the signal flow if there is one. You
need to know which source is on which input. If nothing says so, ask; do
not guess silently.

## Steps

1. **Look at the project.**
   `python3 scripts/pfpreset.py inspect project.uprj`
   Note each main screen's name, size and outputs, and the input names.
2. **Pick layouts.**
   `python3 scripts/pfpreset.py layouts --size 3840x2160` (use each screen's
   size). Layouts are listed in [references/SCENES.md](references/SCENES.md).
   For what usually works at talks, panels, hybrid events and LED walls, and
   how to give several return monitors a job each, read
   [references/PATTERNS.md](references/PATTERNS.md). Suggest presets the
   rundown is likely to need (a backup for a dropped remote feed, for
   example), but leave the decision to the user.
3. **Write `scenes.json`** from the rundown, following
   [references/SCENES.md](references/SCENES.md). One preset per scene the
   rundown needs. Use the user's house rules (for example "the return
   monitor always shows one full-screen picture") in `defaults`.
4. **Show the plan** as a table: preset name, then what each screen shows.
   Wait for the user to confirm, especially the input assignments.
5. **Write the file.**
   `python3 scripts/pfpreset.py apply project.uprj scenes.json -o project-presets.uprj`
   If a preset with the same name exists, the command stops; add `--replace`
   only when the user wants those presets overwritten.
6. **Check it.**
   `python3 scripts/pfpreset.py verify project.uprj project-presets.uprj`
   Every FAIL must be fixed before you hand the file over. WARN lines are
   layers outside the screen or layers using a source crop; tell the user and
   let them decide.
7. **Hand over** the new file. Ask the user to load it in PixelFlow and recall
   each preset. Say which parts were not checked on a device (see below).

If the user re-saves the project in PixelFlow, screen IDs and positions change.
Run `python3 scripts/pfpreset.py resync new.uprj -o new-aligned.uprj` before
editing it again, then `verify`.

## Rules that are easy to get wrong

- Positions in `scenes.json` are relative to each screen's top left. The
  script adds the screen's position on the PixelFlow canvas. Never add it
  yourself.
- Prefer layouts or `{"box": [...]}` (percent) over pixels. They follow each
  screen's size, so the same scene works on HD, 4K and wide screens.
- `"same:projector"` copies another screen's layers. Layouts are worked out
  again for the target screen; pixel rectangles are scaled to it.
- `"cover": true` keeps a picture's 16:9 shape and cuts off what does not
  fit; without it the picture is stretched to the rectangle.
- Put the camera window on the same side as the lectern, as the audience sees
  it (`-left` / `-right` layouts).
- Main screens only. AUX screens are refused.
- Do not edit the `.uprj` or its database by hand. The script keeps two copies
  of every position in step and fixes the checksum.

## What has and has not been checked on PixelFlow

Checked on a P20 simulation in PixelFlow (database 1.0.22, device V2.0.0):
adding and replacing presets on two 1920x1080 screens, layers on a screen
placed away from the canvas origin, and `resync` after a re-save.

Not yet checked on a device: 4K screens, screens made of several outputs
(LED walls, blends), wide-screen layouts, camera strips (layer mask and source
crop), other PixelFlow versions, and real hardware. Tell the user when their project uses any of these.

File format notes: [references/FILE_FORMAT.md](references/FILE_FORMAT.md).
