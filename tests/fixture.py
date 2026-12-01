"""Build a small, fictional PixelFlow-style project file for tests.

Everything here is made up: device serials, addresses, names and IDs.
Only the parts of the format that pfpreset reads or writes are modelled.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import pathlib
import sqlite3
import struct
import tempfile
import zipfile

J = lambda o: json.dumps(o, separators=(",", ":"), ensure_ascii=False).encode()  # noqa: E731

PRESET_COLS = ["id", "guid", "name", "type", "serial", "load_type", "effect_type", "effect_time", "device_mode",
               "source_region", "play_region", "params", "screen_ids", "interface_param", "layer_param",
               "screen_param", "cabinet_param", "create_at", "update_at"]

SCREENS = [  # pk, id, type, name, guid, enable, w, h, canvas x, canvas y, output interface pks
    (1, 0, 2, "Screen 1", "00000000-0000-4000-8000-000000000001", 1, 3840, 2160, 0, 0, (9,)),
    (2, 1, 2, "Screen 2", "00000000-0000-4000-8000-000000000002", 1, 1920, 1080, 4000, 900, (11,)),
    (3, 0, 4, "AUX Screen 1", "00000000-0000-4000-8000-000000000003", 1, 1920, 1080, 0, 0, (42,)),
    (4, 2, 2, "Screen 3", "00000000-0000-4000-8000-000000000004", 0, 0, 0, 0, 0, ()),
    (5, 3, 2, "LED Wall", "00000000-0000-4000-8000-000000000005", 1, 3840, 1080, 0, 2400, (13, 15)),
] + [  # five stage return monitors, side by side below the LED wall
    (6 + i, 4 + i, 2, f"Return {i + 1}", f"00000000-0000-4000-8000-00000000001{i}", 1, 1920, 1080,
     i * 2000, 3600, (50 + i,)) for i in range(5)
]
INTERFACES = [  # pk, name, type, connector type, capacity
    (9, "OUTPUT 1-1", 4, 4, 1), (11, "OUTPUT 2-3", 4, 4, 1), (13, "OUTPUT 3-5", 4, 4, 1),
    (15, "OUTPUT 4-7", 4, 4, 1), (42, "AUX -1", 8, 4, 1),
    (34, "In 1-HDMI", 2, 6, 2), (36, "In 2-HDMI", 2, 6, 2), (40, "In 4-HDMI", 2, 6, 2), (33, "In 1-DP 1.2", 2, 8, 2),
    *[(50 + i, f"OUTPUT {5 + i}-{9 + i}", 4, 4, 1) for i in range(5)],
    (35, "In 3-HDMI", 2, 6, 2), (37, "In 5-HDMI", 2, 6, 2), (38, "In 6-HDMI", 2, 6, 2),
    (17, "CAM", 2, 13, 2), (18, "In 10-SDI", 2, 13, 2), (19, "In 11-SDI", 2, 13, 2), (20, "In 12-SDI", 2, 13, 2),
]


def template_layer() -> dict:
    return {
        "serial": 1, "type": 2, "obj": 0, "screenObjID": {"id": 0, "type": 2}, "screenId": 1, "attScreenType": 0,
        "screenMode": 0, "displayMode": 0, "layerForm": 0, "sceneType": 4, "valid": True, "deviceWorkMode": 4,
        "handle": 25231360, "name": "Layer 1", "aspectRatio": {"aspectRatio": 5, "locked": 1}, "scale": {"mode": 0},
        "ZOrder": 1, "transparency": 0, "enable": 1,
        "source": {"general": {"sourceType": 2, "sourceId": 17, "relationId": 0, "connectorType": 13,
                               "sourceName": "CAM", "connectCapacityNum": 2},
                   "primary": {"sourceType": 2, "sourceId": 17}},
        "position": {"x": 3700, "y": 2100}, "size": {"width": 451, "height": 253}, "flip": 0,
        "border": {"enable": 1, "type": 1}, "shadow": {"general": {"enable": 1, "feather": 5}},
        "mask": {"enable": 1, "left": 78, "leftRatio": 17295, "right": 0, "rightRatio": 0},
        "crop": {"enable": 1, "widthRatio": 50000, "heightRatio": 100000, "xRatio": 0, "yRatio": 0},
        "effect": {"enable": 0}, "cutFill": {"enable": 0}, "keyFrame": {"enable": 0}, "cutout": {"enable": 0},
        "extend": {"crops": [{"sourceType": 2, "sourceId": 17}], "cutouts": [{"sourceType": 2, "sourceId": 17}]},
    }


def template_preset() -> dict:
    bg = {**template_layer(), "type": 16, "handle": 25427968, "name": "", "valid": False, "serial": 0, "ZOrder": 0}
    layer = template_layer()
    screen_ids = [
        {"guid": SCREENS[2][4], "name": "AUX Screen 1", "screenIdObj": {"id": 0, "type": 4}, "exist": 0,
         "window": {"width": 1920, "height": 1080, "x": 0, "y": 0}, "layers": []},
        {"guid": SCREENS[0][4], "name": "Screen 1", "screenIdObj": {"id": 0, "type": 2}, "exist": 0,
         "window": {"width": 1920, "height": 1080, "x": 0, "y": 0},
         "layers": [{"serial": 1, "type": 2, "window": {"width": 451, "height": 253, "x": 3700, "y": 2100},
                     "enable": 1},
                    {"serial": 0, "type": 16, "window": {"width": 3840, "height": 2160, "x": 0, "y": 0}, "enable": 0}]},
    ]
    mosaic = {"type": 0, "splice": {"row": 1, "column": 1}, "window": {"x": 0, "y": 0, "width": 1920, "height": 1080},
              "outputs": [{"interfaceId": 9, "interfaceOnline": 1, "name": "OUTPUT 1-1",
                           "pos": {"x": 0, "y": 0, "width": 1920, "height": 1080}}],
              "isShowRect": 0, "globalWindow": {"x": 0, "y": 0, "width": 0, "height": 0}}
    screen_param = [
        {"guid": SCREENS[2][4], "screenId": 0, "screenObjID": {"id": 0, "type": 4},
         "screenBaseInfo": {"screenName": "AUX Screen 1", "screenType": 4}, "type": 4, "mosaic": None},
        {"guid": SCREENS[0][4], "screenId": 0, "screenObjID": {"id": 0, "type": 2},
         "screenBaseInfo": {"screenName": "Screen 1", "screenType": 2}, "type": 2, "mosaic": mosaic},
    ]
    return {"id": 1, "guid": "00000000-0000-4000-8000-0000000000aa", "name": "Saved by hand", "type": 1, "serial": 1,
            "load_type": 1, "effect_type": 0, "effect_time": 0, "device_mode": 4, "source_region": 4,
            "play_region": 0, "params": "3", "screen_ids": J(screen_ids), "interface_param": None,
            "layer_param": J([layer, bg]), "screen_param": J(screen_param), "cabinet_param": None,
            "create_at": "0001-01-01 00:00:00+00:00", "update_at": "0001-01-01 00:00:00+00:00"}


def make_db(path: str, with_template: bool = True, screens=SCREENS) -> None:
    c = sqlite3.connect(path)
    c.executescript("""
        create table t_sys_info(version text);
        create table t_logic_screen_general(screen_pk integer primary key, screen_id int, screen_type int, name text,
            guid text, enable int, width int, height int, mosic_pk int);
        create table t_logic_screen_mosic(mosic_pk integer primary key, x int, y int, width int, height int,
            global_x int, global_y int, global_width int, global_height int, row int, column int);
        create table t_logic_screen_outputs(output_pk integer primary key, interface_pk int, screen_pk int,
            pos_x int, pos_y int, crop_x int, crop_y int, crop_width int, crop_height int);
        create table t_interface_baseinfo(interface_pk integer primary key, name text, type int);
        create table t_video_interface(interface_detail_pk integer primary key, interface_pk int, connector_pk int);
        create table t_connector(connector_pk integer primary key, type int, capacity_mode int);
        create table t_layer_general(layer_pk integer primary key, screen_pk int, layer_type int, scene_type int);
    """)
    c.execute("create table t_preset (%s, primary key(`id`))" % ",".join("`%s`" % k for k in PRESET_COLS))
    c.execute("insert into t_sys_info values ('1.0.22')")
    for pk, sid, st, name, guid, en, w, h, x, y, outs in screens:
        moved = bool(x or y)
        c.execute("insert into t_logic_screen_mosic values (?,?,?,?,?,?,?,?,?,?,?)",
                  (pk, x, y, w, h, x if moved else 0, y if moved else 0, w if moved else 0, h if moved else 0,
                   1, max(len(outs), 1)))
        c.execute("insert into t_logic_screen_general values (?,?,?,?,?,?,?,?,?)", (pk, sid, st, name, guid, en, w, h, pk))
        part = w // max(len(outs), 1)
        for i, out in enumerate(outs):  # outputs side by side, each showing its share of the screen
            c.execute("insert into t_logic_screen_outputs values (null,?,?,?,?,?,?,?,?)",
                      (out, pk, x + i * part, y, 0, 0, part, h))
        c.execute("insert into t_layer_general values (?,?,16,4)", ((pk << 24) | 0x840000, pk))
    for pk, name, t, ct, cap in INTERFACES:
        c.execute("insert into t_interface_baseinfo values (?,?,?)", (pk, name, t))
        c.execute("insert into t_connector values (?,?,?)", (pk, ct, cap))
        c.execute("insert into t_video_interface values (null,?,?)", (pk, pk))
    if with_template:
        row = template_preset()
        c.execute("insert into t_preset values (%s)" % ",".join("?" * len(PRESET_COLS)), [row[k] for k in PRESET_COLS])
    c.commit()
    c.close()


def make_uprj(path: str, with_template: bool = True, screens=SCREENS) -> None:
    with tempfile.TemporaryDirectory() as td:
        dbp = os.path.join(td, "u.db")
        make_db(dbp, with_template, screens)
        db = pathlib.Path(dbp).read_bytes()

    class S(io.RawIOBase):
        def __init__(self):
            self.b = bytearray()

        def writable(self):
            return True

        def seekable(self):
            return False

        def write(self, x):
            self.b += bytes(x)
            return len(x)

    s = S()
    with zipfile.ZipFile(s, "w") as z:
        for name, data in (("2\\Userver.db", db), ("2\\Userver_Bak.db", db), ("2\\subcard.json", b"[]")):
            zi = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 0
            z.writestr(zi, data)
            zi.external_attr = 0
    zbytes = bytes(s.b)
    node = J({"projectId": "fictional-project", "projectName": "Fictional Project",
              "nodeList": [{"modelId": 28944, "sn": "virtual0000000000", "ip": "192.0.2.10",
                            "deviceName": "Device1", "nodeVersion": {"version": "V2.0.0"}}]})
    chunk1 = struct.pack("<HH", 1, len(node)) + node
    body = chunk1 + struct.pack("<HI", 2, len(zbytes)) + zbytes
    head = J({"version": "1.0.0", "md5": hashlib.md5(body).hexdigest()})
    with open(path, "wb") as f:
        f.write(b"NovaProject" + struct.pack("<HH", 0, len(head)) + head + body)
