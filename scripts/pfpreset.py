#!/usr/bin/env python3
"""pfpreset - read, write and check presets in a PixelFlow project file (.uprj).

Unofficial tool. Not affiliated with Pixelhue Technology Ltd.
PIXELHUE is a trademark of Pixelhue Technology Ltd.

Standard library only. Python 3.11 or newer.

Commands
  inspect <file>                         print screens, inputs and presets as JSON
  apply   <file> <scenes.json> -o <out>  write the presets described in scenes.json
  verify  <original> <out>               check a written file against its original
  resync  <file> -o <out>                re-align presets after a re-save in PixelFlow
  layouts [--size WxH]                   list the named layouts

The input file is never modified. Every write goes to a new file.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import os
import sqlite3
import struct
import sys
import tempfile
import uuid
import zipfile
from dataclasses import dataclass
from typing import Any

__version__ = "0.2.0"

MAGIC = b"NovaProject"
DB_NAME = "2\\Userver.db"
SCREEN_MAIN = 2      # t_logic_screen_general.screen_type of a main screen
SCREEN_AUX = 4
LAYER_NORMAL = 2     # layer type of a normal layer
LAYER_BACKGROUND = 16
SOURCE_INPUT = 2     # sourceType of a physical input
SCENE_PRESET = 4     # scene type used by preset layers
RATIO = 100000       # mask and crop ratios are stored as parts of 100000 (seen in real files)


class PfError(Exception):
    """A problem the user can act on. Printed without a traceback."""


def _j(obj: Any) -> bytes:
    """Compact JSON, the way PixelFlow stores it."""
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode()


# --------------------------------------------------------------------------
# Container: NovaProject header + JSON chunks + zip
# --------------------------------------------------------------------------

@dataclass
class Container:
    head: dict
    head_len: int
    chunk1: bytes          # type-1 chunk, raw, including its 4-byte header
    zip: zipfile.ZipFile

    @classmethod
    def read(cls, path: str) -> "Container":
        try:
            with open(path, "rb") as f:
                d = f.read()
        except FileNotFoundError:
            raise PfError(f"{path}: file not found") from None
        if not d.startswith(MAGIC):
            raise PfError(f"{path}: not a PixelFlow project file (missing NovaProject header)")
        p = len(MAGIC)
        t0, l0 = struct.unpack("<HH", d[p:p + 4])
        if t0 != 0:
            raise PfError(f"{path}: unexpected header chunk type {t0}")
        head = json.loads(d[p + 4:p + 4 + l0])
        p1 = p + 4 + l0
        if hashlib.md5(d[p1:]).hexdigest() != head.get("md5"):
            raise PfError(f"{path}: checksum does not match; the file may be damaged")
        t1, l1 = struct.unpack("<HH", d[p1:p1 + 4])
        if t1 != 1:
            raise PfError(f"{path}: unexpected chunk type {t1}")
        p2 = p1 + 4 + l1
        t2, l2 = struct.unpack("<HI", d[p2:p2 + 6])
        if t2 != 2 or p2 + 6 + l2 != len(d):
            raise PfError(f"{path}: unexpected file layout")
        zf = zipfile.ZipFile(io.BytesIO(d[p2 + 6:]))
        if DB_NAME not in zf.namelist():
            raise PfError(f"{path}: project database not found inside the file")
        return cls(head, l0, d[p1:p2], zf)

    def node_info(self) -> dict:
        return json.loads(self.chunk1[4:])

    def write(self, path: str, new_db: bytes) -> None:
        """Write a copy with the database replaced. Everything else is kept as it was."""

        class _Stream(io.RawIOBase):  # non-seekable, so entries use data descriptors like the original
            def __init__(self) -> None:
                self.b = bytearray()

            def writable(self) -> bool:
                return True

            def seekable(self) -> bool:
                return False

            def write(self, x) -> int:
                self.b += bytes(x)
                return len(x)

        out = _Stream()
        with zipfile.ZipFile(out, "w") as zw:
            for info in self.zip.infolist():
                data = new_db if info.filename == DB_NAME else self.zip.read(info)
                zi = zipfile.ZipInfo(info.filename, info.date_time)
                zi.compress_type = info.compress_type
                zi.create_system = info.create_system
                zi.create_version = info.create_version
                zi.extract_version = info.extract_version
                zw.writestr(zi, data)
                zi.external_attr = info.external_attr  # writestr sets its own; restore before the central directory
        z = bytes(out.b)
        body = self.chunk1 + struct.pack("<HI", 2, len(z)) + z
        head = _j({**self.head, "md5": hashlib.md5(body).hexdigest()})
        if len(head) != self.head_len:
            raise PfError("internal: header length changed")
        if os.path.exists(path):
            raise PfError(f"{path}: already exists; choose another output name")
        with open(path, "xb") as f:
            f.write(MAGIC + struct.pack("<HH", 0, len(head)) + head + body)


class Database:
    """A temporary, writable copy of the project database."""

    def __init__(self, data: bytes) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._dir.name, "u.db")
        with open(self.path, "wb") as f:
            f.write(data)
        self.con = sqlite3.connect(self.path)
        self.con.isolation_level = None
        self.con.row_factory = sqlite3.Row
        if self.con.execute("pragma journal_mode").fetchone()[0] != "delete":
            raise PfError("unexpected database journal mode")

    def q(self, sql: str, *args) -> list[sqlite3.Row]:
        return self.con.execute(sql, args).fetchall()

    def bytes(self) -> bytes:
        if self.con.execute("pragma integrity_check").fetchone()[0] != "ok":
            raise PfError("database integrity check failed")
        self.con.close()
        with open(self.path, "rb") as f:
            return f.read()

    def close(self) -> None:
        try:
            self.con.close()
        finally:
            self._dir.cleanup()


# --------------------------------------------------------------------------
# Reading the project
# --------------------------------------------------------------------------

def screens(db: Database) -> dict[str, dict]:
    rows = db.q(
        "select s.screen_pk, s.screen_id, s.screen_type, s.name, s.guid, s.enable, s.width, s.height,"
        " m.x, m.y, m.width as mw, m.height as mh, m.global_x, m.global_y, m.global_width, m.global_height,"
        " m.row as mrow, m.column as mcol"
        " from t_logic_screen_general s left join t_logic_screen_mosic m on m.mosic_pk = s.mosic_pk"
        " order by s.screen_pk")
    out: dict[str, dict] = {}
    for r in rows:
        outs = db.q(
            "select o.interface_pk, b.name, o.pos_x, o.pos_y, o.crop_x, o.crop_y, o.crop_width, o.crop_height"
            " from t_logic_screen_outputs o"
            " join t_interface_baseinfo b on b.interface_pk = o.interface_pk where o.screen_pk = ?"
            " order by o.output_pk", r["screen_pk"])
        out[r["name"]] = {
            "pk": r["screen_pk"], "id": r["screen_id"], "type": r["screen_type"], "name": r["name"],
            "guid": r["guid"], "enabled": bool(r["enable"]), "width": r["width"], "height": r["height"],
            "canvas": {"x": r["x"] or 0, "y": r["y"] or 0},
            "global": {"x": r["global_x"] or 0, "y": r["global_y"] or 0,
                       "width": r["global_width"] or 0, "height": r["global_height"] or 0},
            "splice": {"row": r["mrow"] or 1, "column": r["mcol"] or 1},
            "outputs": [{"interfaceId": o["interface_pk"], "name": o["name"],
                         "pos": {"x": o["pos_x"], "y": o["pos_y"]},
                         "crop": {"x": o["crop_x"], "y": o["crop_y"],
                                  "width": o["crop_width"], "height": o["crop_height"]}} for o in outs],
        }
    return out


def inputs(db: Database) -> dict[str, dict]:
    rows = db.q(
        "select b.interface_pk, b.name, c.type as ctype, c.capacity_mode from t_interface_baseinfo b"
        " left join t_video_interface v on v.interface_pk = b.interface_pk"
        " left join t_connector c on c.connector_pk = v.connector_pk"
        " where b.type = 2 order by b.interface_pk")
    return {r["name"]: {"id": r["interface_pk"], "name": r["name"],
                        "connectorType": r["ctype"], "capacity": r["capacity_mode"]} for r in rows}


def presets(db: Database) -> list[dict]:
    out = []
    for r in db.q("select * from t_preset order by serial"):
        d = dict(r)
        d["screen_ids"] = json.loads(d["screen_ids"]) if d["screen_ids"] else []
        d["layer_param"] = json.loads(d["layer_param"]) if d["layer_param"] else []
        d["screen_param"] = json.loads(d["screen_param"]) if d["screen_param"] else []
        out.append(d)
    return out


def layer_handle(screen_pk: int, index: int) -> int:
    """Handle of the index-th normal preset layer on a screen.

    Observed pattern (not documented by the vendor): screen_pk in bits 24+,
    scene flag 0x8 in bits 20-23, layer kind 0x1 in bits 16-19, index below.
    """
    return (screen_pk << 24) | (0x8 << 20) | (0x1 << 16) | index


def background_handle(db: Database, screen_pk: int) -> int:
    rows = db.q("select layer_pk from t_layer_general where screen_pk = ? and layer_type = ? and scene_type = ?",
                screen_pk, LAYER_BACKGROUND, SCENE_PRESET)
    if len(rows) != 1:
        raise PfError(f"screen {screen_pk}: background layer not found; open and re-save the project in PixelFlow")
    h = rows[0][0]
    if h != (screen_pk << 24) | (0x8 << 20) | (0x4 << 16):
        raise PfError(f"screen {screen_pk}: background layer handle {h} does not follow the known pattern")
    return h


# --------------------------------------------------------------------------
# inspect
# --------------------------------------------------------------------------

def cmd_inspect(args) -> int:
    c = Container.read(args.file)
    db = Database(c.zip.read(DB_NAME))
    try:
        sc = screens(db)
        result = {
            "file": os.path.basename(args.file),
            "database_version": db.q("select version from t_sys_info")[0][0],
            "devices": [{"name": n.get("deviceName"), "modelId": n.get("modelId"),
                         "version": n.get("nodeVersion", {}).get("version")}
                        for n in c.node_info().get("nodeList", [])],
            "screens": [
                {"name": s["name"], "kind": {SCREEN_MAIN: "main", SCREEN_AUX: "aux"}.get(s["type"], "other"),
                 "enabled": s["enabled"], "size": [s["width"], s["height"]],
                 "canvas_origin": [s["canvas"]["x"], s["canvas"]["y"]],
                 "outputs": [o["name"] for o in s["outputs"]]}
                for s in sc.values()],
            "inputs": [{"name": i["name"], "connectorType": i["connectorType"]} for i in inputs(db).values()],
            "presets": [],
        }
        names = {i["id"]: i["name"] for i in inputs(db).values()}
        for p in presets(db):
            per = {}
            for s in p["screen_ids"]:
                per[s["name"]] = []
            for l in p["layer_param"]:
                if l["type"] != LAYER_NORMAL:
                    continue
                scr = next((s for s in sc.values() if s["pk"] == l["screenId"]), None)
                key = scr["name"] if scr else f"screen#{l['screenId']}"
                ox, oy = (scr["canvas"]["x"], scr["canvas"]["y"]) if scr else (0, 0)
                g = l["source"]["general"]
                vx, vy, vw, vh = visible_rect(l)
                item = {"source": names.get(g["sourceId"], g.get("sourceName")), "rect": [vx - ox, vy - oy, vw, vh]}
                if (l.get("mask") or {}).get("enable") or (l.get("crop") or {}).get("enable"):
                    item["cover"] = True
                per.setdefault(key, []).append(item)
            result["presets"].append({"id": p["id"], "name": p["name"], "screens": per})
        json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
        print()
    finally:
        db.close()
    return 0


# --------------------------------------------------------------------------
# apply
# --------------------------------------------------------------------------

def _template(pr: list[dict]) -> tuple[dict, dict, dict]:
    """Pick a preset saved by PixelFlow to copy the structure from."""
    for p in pr:
        normal = [l for l in p["layer_param"] if l["type"] == LAYER_NORMAL]
        bg = [l for l in p["layer_param"] if l["type"] == LAYER_BACKGROUND]
        mains = [s for s in p["screen_param"] if s.get("type") == SCREEN_MAIN and s.get("mosaic")]
        if normal and bg and mains:
            return p, normal[0], bg[0]
    raise PfError("no usable preset found: in PixelFlow, save at least one preset that has a layer on a main "
                  "screen, export the project again, and retry")


def _clean_layer(layer: dict) -> dict:
    """Template layer with effects switched off."""
    l = copy.deepcopy(layer)
    if "mask" in l:
        l["mask"] = {k: 0 for k in l["mask"]}
    for key in ("border", "crop", "effect", "cutFill", "keyFrame", "cutout"):
        if isinstance(l.get(key), dict) and "enable" in l[key]:
            l[key]["enable"] = 0
    if isinstance(l.get("shadow"), dict) and isinstance(l["shadow"].get("general"), dict):
        l["shadow"]["general"]["enable"] = 0
    if isinstance(l.get("crop"), dict):
        l["crop"].update(widthRatio=100000, heightRatio=100000, xRatio=0, yRatio=0)
    return l


# Named layouts. Each slot is a cell (x, y, w, h) as fractions of the screen, plus how
# the picture sits in it:
#   "fill"  takes the whole cell (the picture is stretched to it),
#   "fit"   keeps 16:9 and centres it inside the cell,
#   "cover" keeps 16:9, fills the cell and trims what sticks out (left and right for a
#           narrow cell, top and bottom for a flat one). This is how a camera becomes a
#           thin upright strip. The trim is written as the layer's mask (see trim_layer()).
# Cells are worked out from the real screen size, so the same layout works on HD, 4K
# and wide screens. Sources are listed background first, then left to right, top to bottom.
PIP_W, PIP_M = 0.30, 0.03          # picture-in-picture width and margin (fractions of the 16:9 area)


def _hd(x: float, y: float, w: float, h: float) -> tuple[float, float, float, float]:
    """A cell given in HD pixels (1920x1080), as fractions of the screen."""
    return x / 1920, y / 1080, w / 1920, h / 1080


LAYOUTS: dict[str, dict] = {
    "full":         {"about": "one source, whole screen",
                     "slots": [("full",)]},
    "two-up":       {"about": "two sources side by side, 16:9 each",
                     "slots": [("fit", 0, 0, .5, 1), ("fit", .5, 0, .5, 1)]},
    "three-up":     {"about": "three sources in a row, 16:9 each",
                     "slots": [("fit", 0, 0, 1 / 3, 1), ("fit", 1 / 3, 0, 1 / 3, 1), ("fit", 2 / 3, 0, 1 / 3, 1)]},
    "quad":         {"about": "four sources in a 2x2 grid",
                     "slots": [("fit", 0, 0, .5, .5), ("fit", .5, 0, .5, .5),
                               ("fit", 0, .5, .5, .5), ("fit", .5, .5, .5, .5)]},
    "main-side":    {"about": "large source on the left, smaller one on the right",
                     "slots": [("fit", 0, 0, 2 / 3, 1), ("fit", 2 / 3, 0, 1 / 3, 1)]},
    "side-main":    {"about": "smaller source on the left, large one on the right",
                     "slots": [("fit", 0, 0, 1 / 3, 1), ("fit", 1 / 3, 0, 2 / 3, 1)]},
    "pip-br":       {"about": "full-screen source with a small one bottom right",
                     "slots": [("full",), ("pip", "br")]},
    "pip-bl":       {"about": "full-screen source with a small one bottom left",
                     "slots": [("full",), ("pip", "bl")]},
    "pip-tr":       {"about": "full-screen source with a small one top right",
                     "slots": [("full",), ("pip", "tr")]},
    "pip-tl":       {"about": "full-screen source with a small one top left",
                     "slots": [("full",), ("pip", "tl")]},
    "pip-large-right": {"about": "full-screen source with a large window on the right half",
                        "slots": [("full",), ("fit", .5, .2, .45, .6)]},
    "pip-large-left":  {"about": "full-screen source with a large window on the left half",
                        "slots": [("full",), ("fit", .05, .2, .45, .6)]},
    "two-cams-over": {"about": "full-screen background with two windows side by side over it",
                      "slots": [("full",), ("fit", .04, .25, .44, .5), ("fit", .52, .25, .44, .5)]},
    "small-top":    {"about": "one source at 75%, top centre (keeps the lower screen clear)",
                     "slots": [("fit", .125, 0, .75, .75)]},
    "small-center": {"about": "one source at 75%, centred",
                     "slots": [("fit", .125, .125, .75, .75)]},
    # Slides with thin camera strips ("cover" cells: the camera keeps its shape and is trimmed).
    "slide-cam-strip-right": {"about": "slide at 75% on the left, thin upright camera strip on the right "
                                       "(slide, camera)",
                              "slots": [("fit", 0, .125, .75, .75), ("cover", .75, .125, .25, .75)]},
    "slide-cam-strip-left":  {"about": "thin upright camera strip on the left, slide at 75% on the right "
                                       "(camera, slide)",
                              "slots": [("cover", 0, .125, .25, .75), ("fit", .25, .125, .75, .75)]},
    "split-40-60":  {"about": "camera trimmed to 40% of the width, slide 60%, tops and bottoms lined up "
                              "(camera, slide)",
                     "slots": [("cover", 0, .2, .4, .6), ("fit", .4, .2, .6, .6)]},
    "slide-cams-2x2": {"about": "four cameras in a 2x2 block on the left (40%), slide 60% on the right "
                                "(camera 1-4 by rows, slide)",
                       "slots": [("cover", 0, .2, .2, .3), ("cover", .2, .2, .2, .3),
                                 ("cover", 0, .5, .2, .3), ("cover", .2, .5, .2, .3), ("fit", .4, .2, .6, .6)]},
    "slide-two-strips": {"about": "slide on the left, two thin camera strips on the right "
                                  "(slide, camera 1, camera 2)",
                         "slots": [("fit", *_hd(0, 175, 1290, 726)), ("cover", *_hd(1290, 175, 315, 726)),
                                   ("cover", *_hd(1605, 175, 315, 726))]},
    "l-bar":        {"about": "background with the main source at 80% in the top right corner, background "
                              "showing left and below (background, main)",
                     "slots": [("full",), ("fit", .2, 0, .8, .8)]},
    "panel-3-strips": {"about": "three thin upright cameras side by side, room for names below",
                       "slots": [("cover", *_hd(40 + 620 * i, 80, 600, 780)) for i in range(3)]},
    "panel-5-strips": {"about": "five thin upright cameras side by side",
                       "slots": [("cover", *_hd(30 + 375 * i, 140, 360, 640)) for i in range(5)]},
    "sign-side":    {"about": "slide at 75% with a sign-language interpreter strip beside it, not over it "
                              "(slide, interpreter)",
                     "slots": [("fit", 0, .125, .75, .75), ("cover", .75, .125, .25, .75)]},
    "slide-cam-strip-sign": {"about": "camera strip, slide and sign-language interpreter strip in a row "
                                      "(camera, slide, interpreter)",
                             "slots": [("cover", *_hd(0, 206, 377, 668)), ("fit", *_hd(377, 206, 1187, 668)),
                                       ("cover", *_hd(1564, 206, 356, 668))]},
    # Wide screens (wider than 16:9: LED walls, blended projectors). "Wings" are the areas
    # left and right of a full-height 16:9 picture in the middle.
    "wide-center":  {"about": "wide screen: one 16:9 source in the middle, full height", "wide": True,
                     "slots": [("center", 1)]},
    "wide-center-wings": {"about": "wide screen: left wing, 16:9 centre, right wing (wings filled)", "wide": True,
                          "slots": [("wing", "l", 1), ("center", 1), ("wing", "r", 1)]},
    "wide-center-cams": {"about": "wide screen: 16:9 centre with a 16:9 camera in each wing", "wide": True,
                         "slots": [("wing", "l", 0), ("center", 1), ("wing", "r", 0)]},
    "wide-bg-center": {"about": "wide screen: full-width background with a 16:9 window in the middle", "wide": True,
                       "slots": [("full",), ("center", .9)]},
    "wide-bg-center-cams": {"about": "wide screen: background, 16:9 centre window and a camera in each wing",
                            "wide": True,
                            "slots": [("full",), ("wing", "l", 0), ("center", .9), ("wing", "r", 0)]},
    "wide-slide-strips": {"about": "wide screen: background, 16:9 slide in the middle, a thin camera strip "
                                   "each side of it (background, camera 1, slide, camera 2)", "wide": True,
                          "slots": [("full",), ("strip", "l"), ("center", 1), ("strip", "r")]},
    "wide-panel-strips": {"about": "wide screen: 16:9 slide on the left, four camera strips across the rest "
                                   "(slide, camera 1-4)", "wide": True,
                          "slots": [("left16",)] + [("panel", i, 4) for i in range(4)]},
}
STRIP_GAP = 0.2      # wide-slide-strips: gap between strip and slide, as a fraction of the screen height
PANEL_MIN = 0.3      # wide-panel-strips: narrowest strip allowed, as a fraction of the screen height


def _fit(cx: float, cy: float, cw: float, ch: float) -> tuple[float, float, float, float]:
    """Largest 16:9 box inside a cell, centred."""
    if cw * 9 > ch * 16:
        w = ch * 16 / 9
        return cx + (cw - w) / 2, cy, w, ch
    h = cw * 9 / 16
    return cx, cy + (ch - h) / 2, cw, h


def layout_slots(name: str, width: int, height: int) -> list[tuple[tuple[int, int, int, int], bool]]:
    """Pixel rectangles of a named layout on a screen of the given size, each with its "cover" flag.

    The rectangle is the part of the screen the picture shows in. With cover=True the
    picture keeps its 16:9 shape and is trimmed to that rectangle.
    """
    if name not in LAYOUTS:
        raise PfError(f"unknown layout \"{name}\" (have: {', '.join(LAYOUTS)})")
    centre_w = height * 16 / 9                 # a full-height 16:9 picture
    wing_w = (width - centre_w) / 2
    if LAYOUTS[name].get("wide") and wing_w < width * 0.05:
        raise PfError(f"layout \"{name}\" needs a screen wider than 16:9 (this one is {width}x{height})")
    out = []
    for slot in LAYOUTS[name]["slots"]:
        cover = False
        if slot[0] == "full":
            x, y, w, h = 0, 0, width, height
        elif slot[0] == "center":
            h = height * slot[1]
            w = h * 16 / 9
            x, y = (width - w) / 2, (height - h) / 2
        elif slot[0] == "wing":
            cx = 0 if slot[1] == "l" else width - wing_w
            if slot[2]:  # fill the whole wing
                x, y, w, h = cx, 0, wing_w, height
            else:        # 16:9 picture inside the wing, with a little room around it
                x, y, w, h = _fit(cx + wing_w * .06, height * .06, wing_w * .88, height * .88)
        elif slot[0] == "strip":  # upright 9:16 strip beside the full-height centre picture
            w, h, gap = height * 9 / 16, height, height * STRIP_GAP
            if wing_w < w + gap:
                raise PfError(f"layout \"{name}\" needs a wider screen (this one is {width}x{height})")
            x = wing_w - gap - w if slot[1] == "l" else width - wing_w + gap
            y, cover = 0, True
        elif slot[0] == "left16":
            x, y, w, h = 0, 0, centre_w, height
        elif slot[0] == "panel":  # equal strips across the area right of a left 16:9 picture
            m = height * .05
            cell = (width - centre_w - m) / slot[2]
            w, h = cell - m, height * .8
            if w < height * PANEL_MIN:
                raise PfError(f"layout \"{name}\" needs a wider screen (this one is {width}x{height})")
            x, y, cover = centre_w + m + slot[1] * cell, height * .1, True
        elif slot[0] == "fit":
            x, y, w, h = _fit(slot[1] * width, slot[2] * height, slot[3] * width, slot[4] * height)
        elif slot[0] in ("cover", "fill"):
            x, y, w, h = slot[1] * width, slot[2] * height, slot[3] * width, slot[4] * height
            cover = slot[0] == "cover"
        else:  # pip: sized from the largest 16:9 area of the screen, so wide screens stay in bounds
            base = min(width, height * 16 / 9)
            w = PIP_W * base
            h = w * 9 / 16
            m = PIP_M * base
            x = width - w - m if "r" in slot[1] else m
            y = height - h - m if "b" in slot[1] else m
        x, y = round(x), round(y)
        out.append(((x, y, min(round(w), width - x), min(round(h), height - y)), cover))
    return out


def layout_rects(name: str, width: int, height: int) -> list[tuple[int, int, int, int]]:
    """Pixel rectangles of a named layout on a screen of the given size (the part each picture shows in)."""
    return [r for r, _ in layout_slots(name, width, height)]


def trim_layer(x: int, y: int, w: int, h: int, scr_x: int, scr_y: int) -> dict:
    """How to show a 16:9 picture in the rectangle (x, y, w, h) without changing its shape.

    The picture is scaled until it covers the rectangle, centred on it, and the parts that
    stick out are cut off. Returns the layer's own position and size and how it is cut:

    - "mask": the layer is the whole scaled picture and the mask hides the edges. This is
      the setting PixelFlow saves when a layer's edges are masked by hand (seen in a real
      project file). Used whenever the whole picture stays right of and below the screen's
      top-left corner (scr_x, scr_y); going past the right or bottom edge is allowed, as in
      that real file.
    - "crop": the layer is just the rectangle and the source is cropped to its centre. Used
      when a masked layer would start left of or above the screen. Not yet seen in a real
      project file; see references/FILE_FORMAT.md.
    """
    if w * 9 == h * 16:
        return {"pos": (x, y), "size": (w, h)}
    if w * 9 < h * 16:          # narrow: trim left and right
        lw, lh = round(h * 16 / 9), h
    else:                       # flat: trim top and bottom
        lw, lh = w, round(w * 9 / 16)
    left = (lw - w) // 2
    top = (lh - h) // 2
    right, bottom = lw - w - left, lh - h - top
    lx, ly = x - left, y - top
    if lx >= scr_x and ly >= scr_y:
        return {"pos": (lx, ly), "size": (lw, lh),
                "mask": {"left": left, "right": right, "top": top, "bottom": bottom}}
    return {"pos": (x, y), "size": (w, h),
            "crop": {"x": left / lw, "y": top / lh, "w": w / lw, "h": h / lh}}


def _ratio(part: float, whole: float) -> int:
    return round(part / whole * RATIO) if whole else 0


def apply_trim(layer: dict, t: dict) -> None:
    """Write the mask or crop of trim_layer() into a layer record."""
    w, h = t["size"]
    if "mask" in t:
        m = t["mask"]
        layer["mask"] = {"enable": 1,
                         "left": m["left"], "leftRatio": _ratio(m["left"], w),
                         "right": m["right"], "rightRatio": _ratio(m["right"], w),
                         "top": m["top"], "topRatio": _ratio(m["top"], h),
                         "buttom": m["bottom"], "buttomRatio": _ratio(m["bottom"], h)}
    if "crop" in t:
        c = t["crop"]
        layer["crop"] = {**layer.get("crop", {}), "enable": 1,
                         "widthRatio": round(c["w"] * RATIO), "heightRatio": round(c["h"] * RATIO),
                         "xRatio": round(c["x"] * RATIO), "yRatio": round(c["y"] * RATIO)}


def visible_rect(layer: dict) -> tuple[int, int, int, int]:
    """The part of the canvas a layer shows in, after its mask (canvas coordinates)."""
    x, y = layer["position"]["x"], layer["position"]["y"]
    w, h = layer["size"]["width"], layer["size"]["height"]
    m = layer.get("mask") or {}
    if m.get("enable"):
        l, r, t, b = (m.get(k, 0) or 0 for k in ("left", "right", "top", "buttom"))
        return x + l, y + t, w - l - r, h - t - b
    return x, y, w, h


def _rect(spec, scr: dict, where: str) -> tuple[int, int, int, int]:
    """A layer rectangle from "full", [x, y, w, h] in pixels, or {"box": [x, y, w, h]} in percent."""
    w, h = scr["width"], scr["height"]
    if spec == "full":
        return 0, 0, w, h
    if isinstance(spec, dict) and set(spec) == {"box"}:
        b = spec["box"]
        if not (isinstance(b, list) and len(b) == 4 and all(isinstance(v, (int, float)) for v in b)):
            raise PfError(f"{where}: box must be [x, y, width, height] in percent of the screen")
        spec = [round(b[0] * w / 100), round(b[1] * h / 100), round(b[2] * w / 100), round(b[3] * h / 100)]
    if not (isinstance(spec, list) and len(spec) == 4 and all(isinstance(v, int) for v in spec)):
        raise PfError(f"{where}: rect must be \"full\", [x, y, width, height] in whole pixels, "
                      f"or {{\"box\": [x, y, width, height]}} in percent")
    x, y, rw, rh = spec
    if rw <= 0 or rh <= 0 or x < 0 or y < 0 or x + rw > w or y + rh > h:
        raise PfError(f"{where}: rect {spec} does not fit inside {scr['name']} ({w}x{h})")
    return x, y, rw, rh


def _scale_pixels(layers: list[dict], src: dict, dst: dict) -> list[dict]:
    """Pixel rects copied with "same:" from a screen of another size are scaled to fit."""
    if (src["width"], src["height"]) == (dst["width"], dst["height"]):
        return layers
    fx, fy = dst["width"] / src["width"], dst["height"] / src["height"]
    out = []
    for it in layers:
        r = it.get("rect", "full")
        if isinstance(r, list) and len(r) == 4:
            x, y = round(r[0] * fx), round(r[1] * fy)
            w = min(round(r[2] * fx), dst["width"] - x)
            h = min(round(r[3] * fy), dst["height"] - y)
            it = {**it, "rect": [x, y, w, h]}
        out.append(it)
    return out


def expand(val, scr: dict, where: str) -> list[dict]:
    """A screen's layers: a list of {source, rect[, cover]} or {"layout": name, "sources": [...]}."""
    if isinstance(val, dict):
        if "layout" not in val or "sources" not in val:
            raise PfError(f"{where}: use {{\"layout\": name, \"sources\": [...]}} or a list of layers")
        slots = layout_slots(val["layout"], scr["width"], scr["height"])
        srcs = val["sources"]
        if not isinstance(srcs, list) or len(srcs) != len(slots):
            raise PfError(f"{where}: layout \"{val['layout']}\" needs {len(slots)} sources, got "
                          f"{len(srcs) if isinstance(srcs, list) else 'none'}")
        return [{"source": s, "rect": list(r), **({"cover": True} if c else {})}
                for s, (r, c) in zip(srcs, slots)]
    if isinstance(val, list):
        return val
    raise PfError(f"{where}: must be a list of layers or a layout")


def _screen_entries(tpl: dict, scr: dict) -> tuple[dict, dict]:
    """screen_ids / screen_param entries for a screen, built from the template preset."""
    si_src = next((s for s in tpl["screen_ids"] if s.get("screenIdObj", {}).get("type") == SCREEN_MAIN), None)
    sp_src = next((s for s in tpl["screen_param"] if s.get("type") == SCREEN_MAIN and s.get("mosaic")), None)
    if si_src is None or sp_src is None:
        raise PfError("template preset has no main screen entry")
    si = copy.deepcopy(si_src)
    si.update(guid=scr["guid"], name=scr["name"], screenIdObj={"id": scr["id"], "type": scr["type"]},
              window={"width": scr["width"], "height": scr["height"],
                      "x": scr["canvas"]["x"], "y": scr["canvas"]["y"]})
    si["layers"] = [w for w in si.get("layers", []) if w.get("type") == LAYER_BACKGROUND][:1] or \
                   [{"serial": 0, "type": LAYER_BACKGROUND,
                     "window": {"width": 3840, "height": 2160, "x": 0, "y": 0}, "enable": 0}]
    sp = copy.deepcopy(sp_src)
    sp.update(guid=scr["guid"], screenId=scr["id"], screenObjID={"id": scr["id"], "type": scr["type"]})
    sp["screenBaseInfo"]["screenName"] = scr["name"]
    _fit_mosaic(sp, scr)
    return si, sp


def _fit_mosaic(sp: dict, scr: dict) -> None:
    """Point the preset's screen settings at the screen's current outputs.

    One output per screen has been checked on PixelFlow. Screens made of several outputs
    (LED walls, wide blends) follow the same record layout but have not been checked on a device.
    """
    m = sp.get("mosaic")
    if not m:
        return
    if not scr["outputs"]:
        raise PfError(f"{scr['name']}: no output is mapped to this screen in PixelFlow")
    if not m.get("outputs"):
        raise PfError(f"{scr['name']}: template preset has no output record to copy")
    base = m["outputs"][0]
    outs = []
    for o in scr["outputs"]:
        mo = copy.deepcopy(base)
        cw, ch = o["crop"]["width"] or scr["width"], o["crop"]["height"] or scr["height"]
        mo.update(interfaceId=o["interfaceId"], name=o["name"])
        mo["pos"] = {"x": o["pos"]["x"], "y": o["pos"]["y"], "width": cw, "height": ch}
        mo["crop"] = {"x": o["crop"]["x"] or 0, "y": o["crop"]["y"] or 0, "width": cw, "height": ch}
        if isinstance(mo.get("area"), list) and mo["area"]:
            mo["area"] = [{**mo["area"][0], "x": 0, "y": 0, "width": cw, "height": ch}]
        outs.append(mo)
    m["outputs"] = outs
    m["splice"] = dict(scr["splice"])
    m["window"] = {"x": scr["canvas"]["x"], "y": scr["canvas"]["y"], "width": scr["width"], "height": scr["height"]}
    m["globalWindow"] = dict(scr["global"])


def load_spec(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            spec = json.load(f)
    except FileNotFoundError:
        raise PfError(f"{path}: file not found") from None
    except json.JSONDecodeError as e:
        raise PfError(f"{path}: not valid JSON (line {e.lineno}, column {e.colno}: {e.msg})") from None
    if not isinstance(spec, dict):
        raise PfError(f"{path}: the top level must be a JSON object")
    for key in ("screens", "presets"):
        if key not in spec:
            raise PfError(f"{path}: missing \"{key}\"")
    return spec


def build_preset_rows(db: Database, spec: dict) -> list[dict]:
    sc, ins, pr = screens(db), inputs(db), presets(db)
    tpl, tpl_layer, tpl_bg = _template(pr)
    roles: dict[str, dict] = {}
    for role, name in spec["screens"].items():
        if name not in sc:
            raise PfError(f"screens.{role}: screen \"{name}\" not found (have: {', '.join(sc)})")
        s = sc[name]
        if s["type"] != SCREEN_MAIN:
            raise PfError(f"screens.{role}: \"{name}\" is not a main screen; AUX screens are not supported")
        if not s["enabled"] or not s["width"]:
            raise PfError(f"screens.{role}: \"{name}\" is not enabled in PixelFlow")
        roles[role] = s
    aliases = spec.get("sources", {})
    defaults = spec.get("defaults", {})

    def source(key: str, where: str) -> dict:
        name = aliases.get(key, key)
        if name not in ins:
            raise PfError(f"{where}: source \"{key}\" -> input \"{name}\" not found")
        i = ins[name]
        if i["connectorType"] is None:
            raise PfError(f"{where}: cannot tell the connector type of \"{name}\"")
        return i

    rows = []
    seen = set()
    for n, p in enumerate(spec["presets"], 1):
        name = p.get("name")
        if not name:
            raise PfError(f"presets[{n}]: missing name")
        if name in seen:
            raise PfError(f"presets: duplicate name \"{name}\"")
        seen.add(name)
        layouts: dict[str, list] = {}
        pending = list(roles)
        for _ in range(len(roles) + 1):  # resolve "same:<role>" references
            for role in list(pending):
                val = p.get(role, defaults.get(role))
                if val is None:
                    raise PfError(f"preset \"{name}\": nothing set for {role}")
                if isinstance(val, str) and val.startswith("same:"):
                    ref = val[5:]
                    if ref not in roles:
                        raise PfError(f"preset \"{name}\": {role} refers to unknown screen role \"{ref}\"")
                    if ref in layouts:
                        layouts[role] = layouts[ref]  # keeps the screen the value was written for
                        pending.remove(role)
                elif isinstance(val, (list, dict)):
                    layouts[role] = (val, role)
                    pending.remove(role)
                else:
                    raise PfError(f"preset \"{name}\": {role} must be a list of layers, a layout, "
                                  f"or \"same:<role>\"")
        if pending:
            raise PfError(f"preset \"{name}\": circular \"same:\" references ({', '.join(pending)})")

        si_list, sp_list, lp = [], [], []
        for role, scr in roles.items():
            si, sp = _screen_entries(tpl, scr)
            bg = copy.deepcopy(tpl_bg)
            bg.update(handle=background_handle(db, scr["pk"]), screenId=scr["pk"],
                      screenObjID={"id": scr["id"], "type": scr["type"]}, sceneType=SCENE_PRESET)
            lp.append(bg)
            val, origin = layouts[role]
            layers = expand(val, scr, f"preset \"{name}\" {role}")
            if isinstance(val, list):  # layouts are already worked out for this screen; only pixel lists scale
                layers = _scale_pixels(layers, roles[origin], scr)
            if not layers:
                raise PfError(f"preset \"{name}\": {role} has no layers")
            for i, item in enumerate(layers):
                where = f"preset \"{name}\" {role} layer {i + 1}"
                src = source(item.get("source", ""), where)
                x, y, w, h = _rect(item.get("rect", "full"), scr, where)
                cover = item.get("cover", False)
                if not isinstance(cover, bool):
                    raise PfError(f"{where}: cover must be true or false")
                ox, oy = scr["canvas"]["x"], scr["canvas"]["y"]
                trim = trim_layer(x + ox, y + oy, w, h, ox, oy) if cover else {"pos": (x + ox, y + oy),
                                                                                  "size": (w, h)}
                (ax, ay), (w, h) = trim["pos"], trim["size"]
                L = _clean_layer(tpl_layer)
                L.update(serial=i + 1, ZOrder=i + 1, obj=i, handle=layer_handle(scr["pk"], i), name=f"Layer {i + 1}",
                         screenId=scr["pk"], screenObjID={"id": scr["id"], "type": scr["type"]},
                         sceneType=SCENE_PRESET, valid=True, enable=1)
                g = L["source"]["general"]
                g.update(sourceType=SOURCE_INPUT, sourceId=src["id"], connectorType=src["connectorType"],
                         sourceName=src["name"], connectCapacityNum=src["capacity"] or g.get("connectCapacityNum", 2))
                L["source"]["primary"] = {"sourceType": SOURCE_INPUT, "sourceId": src["id"]}
                L["position"] = {"x": ax, "y": ay}
                L["size"] = {"width": w, "height": h}
                apply_trim(L, trim)
                for e in L.get("extend", {}).get("crops", []) + L.get("extend", {}).get("cutouts", []):
                    e["sourceType"], e["sourceId"] = SOURCE_INPUT, src["id"]
                lp.append(L)
                si["layers"].append({"serial": i + 1, "type": LAYER_NORMAL,
                                     "window": {"width": w, "height": h, "x": ax, "y": ay}, "enable": 1})
            si_list.append(si)
            sp_list.append(sp)
        row = {k: tpl[k] for k in tpl if k not in ("screen_ids", "layer_param", "screen_param")}
        row.update(name=name, screen_ids=_j(si_list), layer_param=_j(lp), screen_param=_j(sp_list))
        rows.append(row)
    return rows


def cmd_apply(args) -> int:
    spec = load_spec(args.scenes)
    c = Container.read(args.file)
    db = Database(c.zip.read(DB_NAME))
    try:
        rows = build_preset_rows(db, spec)
        cols = [r[1] for r in db.q("pragma table_info(t_preset)")]
        db.con.execute("begin")
        for row in rows:
            existing = db.q("select id, serial, guid from t_preset where name = ?", row["name"])
            if existing:
                if not args.replace:
                    raise PfError(f"preset \"{row['name']}\" already exists; use --replace to overwrite it")
                db.con.execute("update t_preset set screen_ids = ?, layer_param = ?, screen_param = ? where id = ?",
                               (row["screen_ids"], row["layer_param"], row["screen_param"], existing[0]["id"]))
                continue
            nid = (db.q("select coalesce(max(id), 0) from t_preset")[0][0]) + 1
            ser = (db.q("select coalesce(max(serial), 0) from t_preset")[0][0]) + 1
            row = {**row, "id": nid, "serial": ser, "guid": str(uuid.uuid4())}
            db.con.execute(f"insert into t_preset ({','.join('`%s`' % k for k in cols)}) "
                           f"values ({','.join('?' * len(cols))})", [row.get(k) for k in cols])
        db.con.execute("commit")
        c.write(args.output, db.bytes())
    finally:
        db.close()
    print(f"wrote {args.output} ({len(rows)} presets)")
    return 0


# --------------------------------------------------------------------------
# resync
# --------------------------------------------------------------------------

def resync_rows(db: Database) -> int:
    """Match every preset to the current screen IDs, outputs and canvas positions."""
    sc = screens(db)
    by_pk = {s["pk"]: s for s in sc.values()}
    changed = 0
    for p in presets(db):
        si, lp, sp = p["screen_ids"], p["layer_param"], p["screen_param"]
        moves: dict[int, tuple[int, int]] = {}
        for s in si:
            scr = sc.get(s["name"])
            if scr is None:
                raise PfError(f"preset \"{p['name']}\": screen \"{s['name']}\" no longer exists")
            s["guid"] = scr["guid"]
            if scr["type"] == SCREEN_MAIN:
                win = s.get("window", {})
                dx, dy = scr["canvas"]["x"] - win.get("x", 0), scr["canvas"]["y"] - win.get("y", 0)
                moves[scr["pk"]] = (dx, dy)
                s["window"] = {"width": scr["width"], "height": scr["height"],
                               "x": scr["canvas"]["x"], "y": scr["canvas"]["y"]}
                for w in s.get("layers", []):
                    if w.get("type") == LAYER_NORMAL:
                        w["window"]["x"] += dx
                        w["window"]["y"] += dy
        for l in lp:
            if l["type"] == LAYER_NORMAL and l["screenId"] in moves:
                dx, dy = moves[l["screenId"]]
                l["position"]["x"] += dx
                l["position"]["y"] += dy
        for s in sp:
            name = s.get("screenBaseInfo", {}).get("screenName")
            scr = sc.get(name)
            if scr is None:
                raise PfError(f"preset \"{p['name']}\": screen \"{name}\" no longer exists")
            s["guid"] = scr["guid"]
            if scr["type"] == SCREEN_MAIN:
                _fit_mosaic(s, scr)
        for l in lp:
            if l["screenId"] not in by_pk:
                raise PfError(f"preset \"{p['name']}\": layer refers to a screen that no longer exists")
        db.con.execute("update t_preset set screen_ids = ?, layer_param = ?, screen_param = ? where id = ?",
                       (_j(si), _j(lp), _j(sp), p["id"]))
        changed += 1
    return changed


def cmd_resync(args) -> int:
    c = Container.read(args.file)
    db = Database(c.zip.read(DB_NAME))
    try:
        db.con.execute("begin")
        n = resync_rows(db)
        db.con.execute("commit")
        c.write(args.output, db.bytes())
    finally:
        db.close()
    print(f"wrote {args.output} ({n} presets re-aligned)")
    return 0


# --------------------------------------------------------------------------
# verify
# --------------------------------------------------------------------------

def check(original: str, written: str, all_presets: bool = False) -> list[tuple[str, str]]:
    """Returns (level, message) pairs. Level is OK, WARN or FAIL. Only FAIL makes the check fail."""
    res: list[tuple[str, str]] = []

    def ok(cond: bool, msg: str, soft: bool = False) -> None:
        res.append(("OK" if cond else ("WARN" if soft else "FAIL"), msg))

    a = Container.read(original)
    b = Container.read(written)  # raises on header, checksum or layout problems
    ok(True, "header, checksum and layout are valid")
    ok(a.chunk1 == b.chunk1, "device information is unchanged")
    ia, ib = a.zip.infolist(), b.zip.infolist()
    ok([i.filename for i in ia] == [i.filename for i in ib], "same files in the same order")
    ok(all((x.flag_bits, x.create_system, x.external_attr, x.date_time, x.compress_type, x.extract_version) ==
           (y.flag_bits, y.create_system, y.external_attr, y.date_time, y.compress_type, y.extract_version)
           for x, y in zip(ia, ib)), "file attributes match the original")
    diff = [i.filename for i in ia if i.filename in b.zip.namelist() and a.zip.read(i) != b.zip.read(i.filename)]
    ok(set(diff) <= {DB_NAME}, "only the project database changed")
    ok(b.zip.testzip() is None, "archive CRCs are valid")

    db = Database(b.zip.read(DB_NAME))
    try:
        ok(db.con.execute("pragma integrity_check").fetchone()[0] == "ok", "database integrity check passes")
        sc = screens(db)
        by_pk = {s["pk"]: s for s in sc.values()}
        pr = presets(db)
        ok(len({p["guid"] for p in pr}) == len(pr), "preset IDs are unique")
        ok(len({p["name"] for p in pr}) == len(pr), "preset names are unique")
        before = {}
        odb = Database(a.zip.read(DB_NAME))
        try:
            for p in presets(odb):
                before[p["id"]] = (p["screen_ids"], p["layer_param"], p["screen_param"], p["name"])
        finally:
            odb.close()
        targets = [p for p in pr if all_presets or
                   before.get(p["id"]) != (p["screen_ids"], p["layer_param"], p["screen_param"], p["name"])]
        skipped = len(pr) - len(targets)
        if skipped:
            res.append(("OK", f"{skipped} unchanged presets not checked (use --all to include them)"))
        for p in targets:
            tag = f"preset {p['id']} \"{p['name']}\""
            bad_guid = [s["name"] for s in p["screen_ids"] if sc.get(s["name"], {}).get("guid") != s["guid"]]
            bad_guid += [s["screenBaseInfo"]["screenName"] for s in p["screen_param"]
                         if sc.get(s["screenBaseInfo"]["screenName"], {}).get("guid") != s["guid"]]
            ok(not bad_guid, f"{tag}: screen IDs match the project" + (f" (stale: {bad_guid})" if bad_guid else ""))
            for s in p["screen_ids"]:
                scr = sc.get(s["name"])
                if not scr or scr["type"] != SCREEN_MAIN:
                    continue
                layers = [l for l in p["layer_param"] if l["type"] == LAYER_NORMAL and l["screenId"] == scr["pk"]]
                rec = sorted((l["serial"], l["position"]["x"], l["position"]["y"], l["size"]["width"],
                              l["size"]["height"]) for l in layers)
                win = sorted((w["serial"], w["window"]["x"], w["window"]["y"], w["window"]["width"],
                              w["window"]["height"]) for w in s.get("layers", []) if w.get("type") == LAYER_NORMAL)
                ok(rec == win, f"{tag} {scr['name']}: both position records agree")
                ox, oy = scr["canvas"]["x"], scr["canvas"]["y"]
                vis = [visible_rect(l) for l in layers]
                outside = [r for r in vis if r[0] < ox or r[1] < oy or r[0] + r[2] > ox + scr["width"]
                           or r[1] + r[3] > oy + scr["height"]]
                ok(not outside, f"{tag} {scr['name']}: all layers inside the screen"
                   + (" (some layers are placed outside the screen; check this is intended)" if outside else ""),
                   soft=True)
            bad_trim = [l["name"] for l in p["layer_param"] if l["type"] == LAYER_NORMAL and not _trim_ok(l)]
            ok(not bad_trim, f"{tag}: masks and crops are consistent" + (f" ({bad_trim})" if bad_trim else ""))
            cropped = [l["name"] for l in p["layer_param"]
                       if l["type"] == LAYER_NORMAL and (l.get("crop") or {}).get("enable")]
            if cropped:
                ok(False, f"{tag}: {len(cropped)} layer(s) use a source crop; this setting has not been checked on "
                          f"a device yet, so look at it in PixelFlow", soft=True)
            orphan = [l["handle"] for l in p["layer_param"] if l["screenId"] not in by_pk]
            ok(not orphan, f"{tag}: every layer belongs to an existing screen")
    finally:
        db.close()
    return res


def _trim_ok(l: dict) -> bool:
    """Mask pixels and ratios agree and leave something visible; crop ratios are in range."""
    w, h = l["size"]["width"], l["size"]["height"]
    m = l.get("mask") or {}
    if m.get("enable"):
        px = {k: m.get(k, 0) or 0 for k in ("left", "right", "top", "buttom")}
        if any(v < 0 for v in px.values()) or px["left"] + px["right"] >= w or px["top"] + px["buttom"] >= h:
            return False
        for k, whole in (("left", w), ("right", w), ("top", h), ("buttom", h)):
            if k + "Ratio" in m and abs(m[k + "Ratio"] - _ratio(px[k], whole)) > 1:
                return False
    c = l.get("crop") or {}
    if c.get("enable"):
        wr, hr, xr, yr = (c.get(k, 0) for k in ("widthRatio", "heightRatio", "xRatio", "yRatio"))
        if not (0 < wr <= RATIO and 0 < hr <= RATIO and 0 <= xr and 0 <= yr and xr + wr <= RATIO
                and yr + hr <= RATIO):
            return False
    return True


def cmd_verify(args) -> int:
    res = check(args.original, args.written, args.all)
    for level, msg in res:
        print(f"{level:<5}{msg}")
    failed = sum(1 for lv, _ in res if lv == "FAIL")
    warned = sum(1 for lv, _ in res if lv == "WARN")
    print(f"{len(res) - failed - warned} passed, {warned} warnings, {failed} failed")
    return 1 if failed else 0


def cmd_layouts(args) -> int:
    w, h = args.size
    out = {}
    for name, d in LAYOUTS.items():
        item = {"about": d["about"], "sources": len(d["slots"])}
        try:
            slots = layout_slots(name, w, h)
            item["rects"] = [list(r) for r, _ in slots]
            item["cover"] = [c for _, c in slots]
        except PfError:
            item["rects"] = None
            item["note"] = "needs a wider screen"
        out[name] = item
    json.dump({"screen": [w, h], "layouts": out}, sys.stdout, indent=2)
    print()
    return 0


def _size(text: str) -> tuple[int, int]:
    try:
        w, h = (int(v) for v in text.lower().split("x"))
        assert w > 0 and h > 0
        return w, h
    except Exception:
        raise argparse.ArgumentTypeError("use WIDTHxHEIGHT, for example 3840x2160") from None


# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pfpreset", description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("inspect", help="print screens, inputs and presets as JSON")
    p.add_argument("file")
    p.set_defaults(func=cmd_inspect)
    p = sub.add_parser("apply", help="write presets from a scenes file into a new project file")
    p.add_argument("file")
    p.add_argument("scenes")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--replace", action="store_true", help="overwrite presets that have the same name")
    p.set_defaults(func=cmd_apply)
    p = sub.add_parser("verify", help="check a written file against its original")
    p.add_argument("original")
    p.add_argument("written")
    p.add_argument("--all", action="store_true", help="also check presets that were not changed")
    p.set_defaults(func=cmd_verify)
    p = sub.add_parser("layouts", help="list the named layouts and their rectangles for a screen size")
    p.add_argument("--size", type=_size, default=(1920, 1080), help="screen size, e.g. 3840x2160")
    p.set_defaults(func=cmd_layouts)
    p = sub.add_parser("resync", help="re-align presets after the project was re-saved in PixelFlow")
    p.add_argument("file")
    p.add_argument("-o", "--output", required=True)
    p.set_defaults(func=cmd_resync)
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except PfError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
