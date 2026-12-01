<p align="center"><img src="brand/app-icon.svg" width="128" alt="pixelflow-preset-skill app icon"></p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/logo/pixelflow-preset-skill-wordmark-white.svg">
    <img src="brand/logo/pixelflow-preset-skill-wordmark-black.svg" height="48" alt="pixelflow-preset-skill">
  </picture>
</p>

<p align="center"><b>Turn a show rundown into PixelFlow presets.</b><br>
An Agent Skill for PIXELHUE switchers (P10, P20, Q8, P80). It writes presets into a PixelFlow project file, then checks every screen before you open it.</p>

<p align="center">
  <a href="#install"><b>Install</b></a> ·
  <a href="references/SCENES.md">Scenes format</a> ·
  <a href="#layouts">Layouts</a> ·
  <a href="#faq">FAQ</a> ·
  <a href="README.ja.md">日本語</a>
</p>

<p align="center">
  <a href="https://github.com/kajisho5/pixelflow-preset-skill/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/kajisho5/pixelflow-preset-skill/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-blue.svg">
</p>

![Fourteen presets for a fictional symposium: a 4K projector and HD return monitors](docs/images/example-symposium-4k.png)

> **Unofficial.** Not affiliated with or endorsed by Pixelhue Technology Ltd.
> PIXELHUE is a trademark of Pixelhue Technology Ltd.

## What it does

Building presets is the slow part of setting up a switcher. You read the
rundown, work out what each screen shows in each scene, and click it all in.

With this skill, an AI agent (Claude Code or any agent that reads Agent Skills)
does that part:

1. You set up the screens and outputs in PixelFlow, save one preset, and export the project (`.uprj`).
2. The agent reads the project and your rundown, and drafts a **scenes file**: for every scene, what each screen shows.
3. You check the plan. The agent writes the presets into a **new** project file and runs the checks.
4. You open the file in PixelFlow and recall the presets.

The original file is never changed.

## Install

Copy the folder into your skills directory. For Claude Code:

```sh
git clone https://github.com/kajisho5/pixelflow-preset-skill ~/.claude/skills/pixelflow-preset-skill
```

Use `.claude/skills/pixelflow-preset-skill` inside a project instead to share it
with that project only. Other agents that support Agent Skills: see their
documentation for the skills folder.

Needs Python 3.11 or newer. No other packages.

Then ask, for example: *"Make PixelFlow presets for this rundown. Screen 1 is
the projector, Screen 2 the return monitors."* and attach the `.uprj` and the
rundown.

## Use it without an agent

```sh
python3 scripts/pfpreset.py inspect  show.uprj                       # screens, inputs, presets
python3 scripts/pfpreset.py layouts  --size 3840x2160                # layout rectangles for a screen
python3 scripts/pfpreset.py apply    show.uprj scenes.json -o out.uprj
python3 scripts/pfpreset.py verify   show.uprj out.uprj              # checks; exit code 1 on failure
python3 scripts/pfpreset.py resync   resaved.uprj -o aligned.uprj    # after a re-save in PixelFlow
```

A scenes file looks like this ([full format](references/SCENES.md)):

```json
{
  "screens":  { "projector": "Screen 1", "return": "Screen 2" },
  "sources":  { "PC": "In 1-HDMI", "ARS": "In 2-HDMI", "CAM": "CAM" },
  "defaults": { "return": "same:projector" },
  "presets": [
    { "name": "01 Slides",          "projector": { "layout": "full",   "sources": ["PC"] } },
    { "name": "02 Slides + camera", "projector": { "layout": "pip-br", "sources": ["PC", "CAM"] },
                                    "return":    { "layout": "full",   "sources": ["PC"] } },
    { "name": "03 Voting",          "projector": { "layout": "two-up", "sources": ["PC", "ARS"] },
                                    "return":    { "layout": "full",   "sources": ["ARS"] } }
  ]
}
```

## Layouts

Thirty-two named layouts, worked out from each screen's real size, so one
scenes file works on HD, 4K and wide screens. You can also give exact
rectangles in pixels or percent.

Camera strips keep the camera's 16:9 shape and trim its sides, so a speaker
next to the slides is not squashed. There are layouts for panels of three and
five, and for sign-language interpreters beside the slides.

![All layouts](docs/images/layouts.png)

Wide screens (LED walls, blended projectors) get their own layouts:

![Presets for a fictional launch on a 48:9 LED wall](docs/images/example-wide-led-wall.png)

Thin camera strips, panels and an interpreter:

![Ten presets for a fictional seminar: camera strips, panels, interpreter and an L-bar](docs/images/example-talk-strips.png)

A projector and five return monitors, each with its own job:

![Seven presets for a fictional keynote with five stage returns](docs/images/example-five-returns.png)

More examples, all fictional, are in [`examples/`](examples).

## Know-how for live events

[references/PATTERNS.md](references/PATTERNS.md) collects what usually works at
talks, panels, hybrid events and on LED walls, with sources: which side the
camera window goes, how large an interpreter should be, what each return
monitor is for, and what to plan in case a remote feed drops. The agent reads
it to suggest presets your rundown does not spell out.

## What the checks cover

`verify` compares the new file with the original:

- the header checksum, layout and archive are valid, and only the project database changed
- the database passes SQLite's integrity check
- every new or changed preset points at the project's current screens
- both stored copies of every layer position agree
- every layer belongs to an existing screen
- masks and crops are consistent
- layers outside their screen, and layers that use a source crop, are reported as warnings

## What has been checked on PixelFlow

Checked on a P20 simulation in PixelFlow (project database 1.0.22, device
V2.0.0): adding and replacing presets on two 1920x1080 screens, a screen
placed away from the canvas origin, and re-aligning after a re-save.

**Not yet checked on a device:** 4K screens, screens made of several outputs,
wide-screen layouts, camera strips (layer mask and source crop), other
PixelFlow versions, and real hardware. Please load
the result in PixelFlow and look at every preset before a show. Reports are
welcome in [Issues](https://github.com/kajisho5/pixelflow-preset-skill/issues).

## Limits

- Main screens only. AUX screens are refused.
- Screens, outputs and inputs are set up in PixelFlow, not by this tool.
- Layer effects (masks, crops, keys, borders) are switched off on written layers.
- It edits files only. It does not talk to the switcher.

## FAQ

**Does it change my project file?** No. It writes a new file and refuses to overwrite an existing one.

**Why does it need one saved preset?** The preset record has many fields. The tool copies the structure of a preset PixelFlow wrote, and changes only what it understands.

**I re-saved the project and the presets look wrong.** PixelFlow renumbers screens on every save. Run `resync` on the new file.

**Is the file format documented?** Not by the vendor. What is known is in [references/FILE_FORMAT.md](references/FILE_FORMAT.md).

## Development

```sh
python3 -m unittest discover -s tests     # tests use a small, fictional project file
python3 tools/brand.py                    # icon and wordmarks (needs fontTools)
python3 tools/render_layouts.py docs/images/layouts.svg
python3 tools/render_preview.py examples/symposium-4k.json docs/images/example-symposium-4k.svg
python3 tools/social_preview.py
```

Images are converted with `rsvg-convert`. Never commit real project files or
real rundowns: `.uprj` files are ignored by git.

## License

[MIT](LICENSE). PIXELHUE and PixelFlow are names of Pixelhue Technology Ltd.
products; they are used here only to say what this tool works with.
