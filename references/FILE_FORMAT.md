# The .uprj file

Notes from reading project files exported by PixelFlow. Nothing here comes
from vendor documentation. "Checked" means a file written this way loaded in
PixelFlow and showed the expected picture; "observed" means seen in exported
files only.

## Container (checked)

```
"NovaProject"                  11 bytes
type 0, u16 length, JSON       {"version":"1.0.0","md5":"<hex>"}
type 1, u16 length, JSON       project and device list
type 2, u32 length, zip        the project data
```

- The type and length fields are little-endian. Each chunk starts with a u16 type.
- `md5` is the MD5 of everything after the type-0 chunk (the type-1 chunk
  header and body, then the type-2 header and zip).
- The zip is written as a stream: every entry has a data descriptor (flag 0x08),
  DOS date 1980-00-00, external attributes 0. `pfpreset` keeps these as they were.
- Entries: `2\Userver.db` (SQLite, the project), `2\Userver_Bak.db`,
  `2\subcard.json`, and `1\picture\bkg\*` images. Only `2\Userver.db` is changed.

## Presets (checked)

Table `t_preset`, one row per preset. Three columns hold compact JSON:

- `screen_ids` – one entry per screen in the preset: `guid`, `name`,
  `screenIdObj {id, type}`, `window` (the screen on the canvas) and `layers`
  (serial, type, window, enable for each layer).
- `layer_param` – one object per layer: `handle`, `serial`, `ZOrder`,
  `screenId` (the screen's row id), `source`, `position`, `size` and effects.
- `screen_param` – per-screen settings, including `mosaic` (window and outputs).

Every layer's position and size are stored twice: in `layer_param` and in
the `layers` list in `screen_ids`. Both must match.

## Coordinates (checked)

All screens sit on one canvas. Layer positions are canvas coordinates, so a
layer on a screen placed at (1591, 898) has that offset added. The offset is
in `t_logic_screen_mosic` (`x`, `y`) for the screen's `mosic_pk`.

## Things that change on every save (checked)

PixelFlow gives every screen a new `guid` each time the project is saved, and
a screen's canvas position can move. Presets keep the old values until they
are re-aligned (`resync`).

## Layer handles (observed, checked for two screens)

`handle = screen_row_id << 24 | 0x8 << 20 | kind << 16 | index`, where kind 1
is a normal layer and 4 the background layer. A background layer for each
screen exists in `t_layer_general` (layer_type 16, scene_type 4).

## Inputs (observed)

`t_interface_baseinfo` (type 2 = input) joined through `t_video_interface` to
`t_connector`. `t_connector.type` is the value written as `connectorType`
(6 HDMI, 8 DisplayPort, 13 SDI in the files seen).

## Outputs (one output checked; several observed only)

`t_logic_screen_outputs` lists each output of a screen with its canvas
position (`pos_x`, `pos_y`) and the part of the screen it shows
(`crop_*`). The preset's `mosaic.outputs` mirrors these.

## Mask: trimming a layer's edges (observed)

A layer's `mask` hides part of the layer without moving or resizing the
picture. PixelFlow saved this for a layer masked by hand in a real project:

```json
"position": {"x": 906, "y": 223}, "size": {"width": 1225, "height": 689},
"mask": {"enable": 1, "left": 344, "leftRatio": 28082, "right": 366, "rightRatio": 29878,
         "top": 0, "topRatio": 0, "buttom": 0, "buttomRatio": 0}
```

- Pixel values are in the layer's own size; each ratio is pixels / layer size
  x 100000, rounded (344 / 1225 = 0.28082). The key is spelled `buttom`.
- `position` and `size` (and the window in `screen_ids`) keep the whole layer;
  only the mask says what is hidden.
- In that file the whole layer ran past the right edge of its screen, with the
  mask keeping the visible part inside. So `pfpreset` lets a masked layer go
  past the right or bottom edge of its screen, but never past the left or top.
- Community code for the Pixelhue API uses the same fields and the same ratio
  rule (mko1989/pixelhue-studio).

`cover` layers are written this way. Whether the picture on the device looks
right has not been checked yet: load the file and recall the preset.

## Source crop (not checked)

`crop` selects part of the source picture, which is then scaled to the layer:
`{"enable": 1, "widthRatio", "heightRatio", "xRatio", "yRatio"}`, all in
parts of 100000 of the source (default 100000, 100000, 0, 0). This matches the
default values in every exported file and community code for the Pixelhue API
(which also requires x + width <= 100000), but no project file with a crop
switched on has been seen yet.

`pfpreset` uses a crop only when a masked layer would have to start left of or
above its screen (a strip at the left edge, for example). `verify` warns about
every preset that uses one.
