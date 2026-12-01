# scenes.json

A scenes file describes the presets to write. It is plain JSON.

```json
{
  "screens":  { "projector": "Screen 1", "return": "Screen 2" },
  "sources":  { "PC": "In 1-HDMI", "CAM": "CAM" },
  "defaults": { "return": "same:projector" },
  "presets": [
    { "name": "01 Title",  "projector": { "layout": "full",   "sources": ["PC"] } },
    { "name": "02 Slides + speaker",
      "projector": { "layout": "pip-br", "sources": ["PC", "CAM"] },
      "return":    { "layout": "full",   "sources": ["PC"] } }
  ]
}
```

| Key | Meaning |
|---|---|
| `screens` | Your own names for the screens (roles), each mapped to a main screen name from `inspect`. Every preset covers every role. |
| `sources` | Optional short names for inputs. A source may also be an input name from `inspect` directly. |
| `defaults` | What a role shows when a preset does not say. Same forms as below. |
| `presets` | In recall order. `name` must be unique. Other keys are roles. |

Other top-level keys (such as `event`, `_note`, `preview_sizes`) are ignored.

## What a role can be

1. **A layout** – `{ "layout": "<name>", "sources": [ ... ] }`. The number of
   sources must match the layout. Rectangles are worked out from the screen's
   real size.
2. **A list of layers** – bottom layer first:
   ```json
   [ { "source": "TITLE", "rect": "full" },
     { "source": "CAM",   "rect": { "box": [52, 28, 44, 44] } },
     { "source": "PC",    "rect": [100, 80, 960, 540] } ]
   ```
   `rect` is `"full"`, `{"box": [x, y, w, h]}` in percent of the screen, or
   `[x, y, w, h]` in whole pixels from the screen's top left.
   Add `"cover": true` to keep the picture's 16:9 shape inside a rectangle of
   another shape: it fills the rectangle and the parts that stick out are cut
   off (the sides of a narrow rectangle, the top and bottom of a flat one).
   Without it the picture is stretched to the rectangle.
3. **`"same:<role>"`** – the layers of another role. A layout is worked out
   again for this screen; pixel rectangles are scaled to it.

A rectangle must fit inside its screen. A preset needs at least one layer per
role.

## Layouts

![Layouts](../docs/images/layouts.png)

| Layout | Sources | Picture |
|---|---|---|
| `full` | 1 | whole screen |
| `two-up` | 2 | side by side, 16:9 each |
| `three-up` | 3 | in a row, 16:9 each |
| `quad` | 4 | 2x2 grid |
| `main-side` | 2 | large left, smaller right |
| `side-main` | 2 | smaller left, large right |
| `pip-br` `pip-bl` `pip-tr` `pip-tl` | 2 | full screen with a small window in a corner |
| `pip-large-right` `pip-large-left` | 2 | full screen with a large window on one half |
| `two-cams-over` | 3 | full-screen background with two windows over it |
| `small-top` | 1 | 75%, top centre (keeps the lower screen clear for a panel on stage) |
| `small-center` | 1 | 75%, centred |

### Camera strips and accessibility

A camera strip keeps the camera's 16:9 shape and cuts off its sides
(`cover`). Sources go background first, then left to right, top to bottom.

| Layout | Sources | Picture |
|---|---|---|
| `slide-cam-strip-right` | 2 | slide 75% left, camera strip right |
| `slide-cam-strip-left` | 2 | camera strip left, slide 75% right |
| `split-40-60` | 2 | camera strip 40%, slide 60% |
| `slide-cams-2x2` | 5 | four camera strips 2x2 on the left 40%, slide 60% |
| `slide-two-strips` | 3 | slide, then two camera strips on the right |
| `l-bar` | 2 | background, main picture at 80% top right |
| `panel-3-strips` | 3 | three upright strips, room for names below |
| `panel-5-strips` | 5 | five upright strips |
| `sign-side` | 2 | slide 75%, sign-language interpreter strip beside it |
| `slide-cam-strip-sign` | 3 | camera strip, slide, interpreter strip |

Which one to use when: [PATTERNS.md](PATTERNS.md).

### Wide screens (wider than 16:9)

| Layout | Sources | Picture |
|---|---|---|
| `wide-center` | 1 | one 16:9 picture in the middle, full height |
| `wide-center-wings` | 3 | left wing, 16:9 centre, right wing (wings filled) |
| `wide-center-cams` | 3 | 16:9 centre with a 16:9 camera in each wing |
| `wide-bg-center` | 2 | full-width background with a 16:9 window in the middle |
| `wide-bg-center-cams` | 4 | background, centre window and a camera in each wing |
| `wide-slide-strips` | 4 | background, camera strip, 16:9 slide in the middle, camera strip |
| `wide-panel-strips` | 5 | 16:9 slide on the left, four camera strips across the rest |

Wide layouts are refused on screens that are not wider than 16:9. The two
strip layouts need about 32:9 (`wide-slide-strips`, `wide-panel-strips`
refuse 21:9).
`python3 scripts/pfpreset.py layouts --size WxH` prints every rectangle for a
screen size.

## Examples

All fictional:

- [`examples/symposium-4k.json`](../examples/symposium-4k.json) – 4K projector, HD return monitors, 14 scenes
- [`examples/panel-discussion.json`](../examples/panel-discussion.json) – four cameras
- [`examples/wide-led-wall.json`](../examples/wide-led-wall.json) – 48:9 LED wall
- [`examples/seminar-single-screen.json`](../examples/seminar-single-screen.json) – one screen, pixels and percent
- [`examples/talk-strips.json`](../examples/talk-strips.json) – camera strips, panels, interpreter, L-bar
- [`examples/five-returns.json`](../examples/five-returns.json) – projector and five return monitors, each with its own job
