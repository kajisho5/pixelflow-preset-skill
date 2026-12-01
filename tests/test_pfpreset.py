import contextlib
import io
import json
import os
import pathlib
import sqlite3
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, HERE)

import pfpreset  # noqa: E402
import fixture  # noqa: E402

SPEC = {
    "screens": {"projector": "Screen 1", "return": "Screen 2"},
    "sources": {"PC": "In 1-HDMI", "ARS": "In 2-HDMI", "CAM": "CAM"},
    "defaults": {"return": "same:projector"},
    "presets": [
        {"name": "01 Title", "projector": [{"source": "PC", "rect": "full"}]},
        {"name": "02 Two up", "projector": [{"source": "PC", "rect": [0, 270, 960, 540]},
                                           {"source": "ARS", "rect": [960, 270, 960, 540]}],
         "return": [{"source": "ARS", "rect": "full"}]},
        {"name": "03 Small", "projector": [{"source": "CAM", "rect": [240, 0, 1440, 810]}],
         "return": [{"source": "CAM"}]},
    ],
}


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = pfpreset.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.src = self.p("in.uprj")
        fixture.make_uprj(self.src)
        self.spec = self.p("scenes.json")
        self.write_spec(SPEC)

    def tearDown(self):
        self.tmp.cleanup()

    def p(self, name):
        return os.path.join(self.d, name)

    def write_spec(self, spec, name="scenes.json"):
        with open(self.p(name), "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False)
        return self.p(name)

    def inspect(self, path):
        code, out, err = run("inspect", path)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def layouts(self, path):
        return {p["name"]: p["screens"] for p in self.inspect(path)["presets"]}


class TestInspect(Base):
    def test_lists_screens_inputs_and_presets(self):
        info = self.inspect(self.src)
        names = [s["name"] for s in info["screens"]]
        self.assertIn("Screen 2", names)
        s2 = next(s for s in info["screens"] if s["name"] == "Screen 2")
        self.assertEqual(s2["canvas_origin"], [4000, 900])
        s1 = next(s for s in info["screens"] if s["name"] == "Screen 1")
        self.assertEqual(s1["size"], [3840, 2160])
        self.assertEqual(s2["outputs"], ["OUTPUT 2-3"])
        self.assertIn({"name": "CAM", "connectorType": 13}, info["inputs"])
        self.assertEqual(info["database_version"], "1.0.22")
        self.assertEqual(len(info["presets"]), 1)

    def test_rejects_non_project_files(self):
        bad = self.p("bad.uprj")
        pathlib.Path(bad).write_bytes(b"hello")
        code, _, err = run("inspect", bad)
        self.assertEqual(code, 2)
        self.assertIn("not a PixelFlow project file", err)

    def test_rejects_damaged_checksum(self):
        data = bytearray(pathlib.Path(self.src).read_bytes())
        data[-10] ^= 0xFF
        bad = self.p("damaged.uprj")
        pathlib.Path(bad).write_bytes(bytes(data))
        code, _, err = run("inspect", bad)
        self.assertEqual(code, 2)
        self.assertIn("checksum", err)


class TestApply(Base):
    def test_writes_presets_that_pass_verify(self):
        out = self.p("out.uprj")
        code, msg, err = run("apply", self.src, self.spec, "-o", out)
        self.assertEqual(code, 0, err)
        self.assertIn("3 presets", msg)
        code, report, _ = run("verify", self.src, out)
        self.assertEqual(code, 0, report)
        self.assertNotIn("FAIL", report)

    def test_layout_is_relative_to_each_screen(self):
        out = self.p("out.uprj")
        run("apply", self.src, self.spec, "-o", out)
        lay = self.layouts(out)
        self.assertEqual(lay["01 Title"]["Screen 1"], [{"source": "In 1-HDMI", "rect": [0, 0, 3840, 2160]}])
        self.assertEqual(lay["01 Title"]["Screen 2"], [{"source": "In 1-HDMI", "rect": [0, 0, 1920, 1080]}])
        self.assertEqual([x["rect"] for x in lay["02 Two up"]["Screen 1"]], [[0, 270, 960, 540], [960, 270, 960, 540]])
        self.assertEqual(lay["02 Two up"]["Screen 2"], [{"source": "In 2-HDMI", "rect": [0, 0, 1920, 1080]}])
        self.assertEqual(lay["03 Small"]["Screen 1"], [{"source": "CAM", "rect": [240, 0, 1440, 810]}])

    def test_stored_positions_include_canvas_offset(self):
        out = self.p("out.uprj")
        run("apply", self.src, self.spec, "-o", out)
        c = pfpreset.Container.read(out)
        db = pfpreset.Database(c.zip.read(pfpreset.DB_NAME))
        try:
            p = next(x for x in pfpreset.presets(db) if x["name"] == "01 Title")
            s2 = [l for l in p["layer_param"] if l["type"] == 2 and l["screenId"] == 2]
            self.assertEqual(s2[0]["position"], {"x": 4000, "y": 900})
            self.assertEqual(s2[0]["size"], {"width": 1920, "height": 1080})
            self.assertEqual(s2[0]["handle"], (2 << 24) | 0x810000)
            self.assertEqual(s2[0]["source"]["general"]["connectorType"], 6)
            self.assertEqual(s2[0]["mask"]["enable"], 0)  # effects copied from the template are switched off
            self.assertEqual(s2[0]["crop"]["widthRatio"], 100000)
            names = [s["name"] for s in p["screen_ids"]]
            self.assertEqual(names, ["Screen 1", "Screen 2"])  # no AUX screens
            sp2 = next(s for s in p["screen_param"] if s["screenBaseInfo"]["screenName"] == "Screen 2")
            self.assertEqual(sp2["mosaic"]["outputs"][0]["name"], "OUTPUT 2-3")
            self.assertEqual(sp2["guid"], fixture.SCREENS[1][4])
        finally:
            db.close()

    def test_keeps_everything_else_byte_for_byte(self):
        out = self.p("out.uprj")
        run("apply", self.src, self.spec, "-o", out)
        a = zipfile.ZipFile(io.BytesIO(pathlib.Path(self.src).read_bytes()[self.zip_offset(self.src):]))
        b = zipfile.ZipFile(io.BytesIO(pathlib.Path(out).read_bytes()[self.zip_offset(out):]))
        for i in a.infolist():
            if i.filename != pfpreset.DB_NAME:
                self.assertEqual(a.read(i), b.read(i.filename))

    def zip_offset(self, path):
        return pathlib.Path(path).read_bytes().index(b"PK\x03\x04")

    def test_never_overwrites(self):
        code, _, err = run("apply", self.src, self.spec, "-o", self.src)
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)

    def test_same_name_needs_replace(self):
        out1, out2, out3 = self.p("a.uprj"), self.p("b.uprj"), self.p("c.uprj")
        run("apply", self.src, self.spec, "-o", out1)
        code, _, err = run("apply", out1, self.spec, "-o", out2)
        self.assertEqual(code, 2)
        self.assertIn("--replace", err)
        code, _, err = run("apply", out1, self.spec, "-o", out3, "--replace")
        self.assertEqual(code, 0, err)
        self.assertEqual(len(self.inspect(out3)["presets"]), 4)

    def test_refuses_bad_specs(self):
        cases = [
            ({**SPEC, "screens": {"projector": "Screen 9"}}, "not found"),
            ({**SPEC, "screens": {"projector": "AUX Screen 1"}}, "AUX"),
            ({**SPEC, "screens": {"projector": "Screen 3"}}, "not enabled"),
            ({**SPEC, "presets": [{"name": "x", "projector": [{"source": "NOPE"}]}]}, "not found"),
            ({**SPEC, "presets": [{"name": "x", "projector": [{"source": "PC", "rect": [3000, 0, 1920, 1080]}]}]},
             "does not fit"),
            ({**SPEC, "presets": [{"name": "x", "projector": [{"source": "PC", "rect": [0, 0, 10.5, 10]}]}]},
             "whole pixels"),
            ({**SPEC, "presets": [{"name": "x", "projector": []}]}, "no layers"),
            ({**SPEC, "presets": [{"name": "x", "projector": [{"source": "PC"}]},
                                  {"name": "x", "projector": [{"source": "PC"}]}]}, "duplicate"),
            ({**SPEC, "defaults": {"return": "same:return"}}, "circular"),
            ({**SPEC, "defaults": {}}, "nothing set for return"),
        ]
        for i, (spec, msg) in enumerate(cases):
            path = self.write_spec(spec, f"bad{i}.json")
            code, _, err = run("apply", self.src, path, "-o", self.p(f"o{i}.uprj"))
            self.assertEqual(code, 2, (i, err))
            self.assertIn(msg, err, i)
            self.assertFalse(os.path.exists(self.p(f"o{i}.uprj")))

    def test_broken_json_is_reported_clearly(self):
        path = self.p("broken.json")
        pathlib.Path(path).write_text("{ not json")
        code, _, err = run("apply", self.src, path, "-o", self.p("o.uprj"))
        self.assertEqual(code, 2)
        self.assertIn("not valid JSON", err)

    def test_needs_a_saved_preset(self):
        bare = self.p("bare.uprj")
        fixture.make_uprj(bare, with_template=False)
        code, _, err = run("apply", bare, self.spec, "-o", self.p("o.uprj"))
        self.assertEqual(code, 2)
        self.assertIn("save at least one preset", err)


class TestLayouts(Base):
    def spec_with(self, presets, screens=None):
        return self.write_spec({**SPEC, "screens": screens or SPEC["screens"], "presets": presets}, "lay.json")

    def test_layouts_scale_with_the_screen(self):
        hd = pfpreset.layout_rects("two-up", 1920, 1080)
        uhd = pfpreset.layout_rects("two-up", 3840, 2160)
        self.assertEqual(hd, [(0, 270, 960, 540), (960, 270, 960, 540)])
        self.assertEqual(uhd, [(0, 540, 1920, 1080), (1920, 540, 1920, 1080)])
        self.assertEqual(pfpreset.layout_rects("quad", 1920, 1080)[3], (960, 540, 960, 540))
        self.assertEqual(pfpreset.layout_rects("pip-br", 1920, 1080)[1], (1286, 698, 576, 324))
        self.assertEqual(pfpreset.layout_rects("pip-br", 5760, 1080)[1], (5126, 698, 576, 324))
        self.assertEqual(pfpreset.layout_rects("small-top", 3840, 2160), [(480, 0, 2880, 1620)])

    def test_wide_layouts(self):
        self.assertEqual(pfpreset.layout_rects("wide-center", 5760, 1080), [(1920, 0, 1920, 1080)])
        self.assertEqual(pfpreset.layout_rects("wide-center-wings", 5760, 1080),
                         [(0, 0, 1920, 1080), (1920, 0, 1920, 1080), (3840, 0, 1920, 1080)])
        self.assertEqual(pfpreset.layout_rects("wide-center-wings", 3840, 1080),
                         [(0, 0, 960, 1080), (960, 0, 1920, 1080), (2880, 0, 960, 1080)])
        with self.assertRaises(pfpreset.PfError):
            pfpreset.layout_rects("wide-center", 1920, 1080)
        code, out, _ = run("layouts", "--size", "1920x1080")
        self.assertIsNone(json.loads(out)["layouts"]["wide-center"]["rects"])

    def test_every_layout_fits_common_screens(self):
        for w, h in ((1920, 1080), (3840, 2160), (3840, 1080), (1920, 1200), (5760, 1080), (7680, 1080)):
            for name in pfpreset.LAYOUTS:
                if pfpreset.LAYOUTS[name].get("wide") and w * 9 <= h * 16 * 1.1:
                    continue
                for x, y, rw, rh in pfpreset.layout_rects(name, w, h):
                    self.assertTrue(0 <= x and 0 <= y and rw > 0 and rh > 0 and x + rw <= w and y + rh <= h,
                                    (name, w, h))

    def test_layout_in_scenes_file(self):
        path = self.spec_with([
            {"name": "quad", "projector": {"layout": "quad", "sources": ["PC", "ARS", "CAM", "PC"]},
             "return": {"layout": "full", "sources": ["PC"]}},
            {"name": "box", "projector": [{"source": "PC", "rect": {"box": [10, 10, 50, 50]}}],
             "return": "same:projector"},
        ])
        out = self.p("lay.uprj")
        code, _, err = run("apply", self.src, path, "-o", out)
        self.assertEqual(code, 0, err)
        lay = self.layouts(out)
        self.assertEqual([x["rect"] for x in lay["quad"]["Screen 1"]],
                         [[0, 0, 1920, 1080], [1920, 0, 1920, 1080], [0, 1080, 1920, 1080], [1920, 1080, 1920, 1080]])
        self.assertEqual(lay["box"]["Screen 1"][0]["rect"], [384, 216, 1920, 1080])
        self.assertEqual(lay["box"]["Screen 2"][0]["rect"], [192, 108, 960, 540])
        self.assertEqual(run("verify", self.src, out)[0], 0)

    def test_same_scales_pixel_rects_between_screen_sizes(self):
        path = self.spec_with([{"name": "px", "projector": [{"source": "PC", "rect": [1920, 1080, 1920, 1080]}],
                                "return": "same:projector"}])
        out = self.p("px.uprj")
        code, _, err = run("apply", self.src, path, "-o", out)
        self.assertEqual(code, 0, err)
        lay = self.layouts(out)["px"]
        self.assertEqual(lay["Screen 1"][0]["rect"], [1920, 1080, 1920, 1080])  # 4K projector
        self.assertEqual(lay["Screen 2"][0]["rect"], [960, 540, 960, 540])      # HD return, scaled

    def test_same_with_a_layout_is_worked_out_per_screen(self):
        path = self.spec_with([{"name": "lay", "projector": {"layout": "two-cams-over",
                                                               "sources": ["PC", "CAM", "ARS"]},
                                "return": "same:projector"}])
        out = self.p("same.uprj")
        code, _, err = run("apply", self.src, path, "-o", out)
        self.assertEqual(code, 0, err)
        lay = self.layouts(out)["lay"]
        self.assertEqual([tuple(x["rect"]) for x in lay["Screen 1"]], pfpreset.layout_rects("two-cams-over", 3840, 2160))
        self.assertEqual([tuple(x["rect"]) for x in lay["Screen 2"]], pfpreset.layout_rects("two-cams-over", 1920, 1080))

    def test_layout_needs_the_right_number_of_sources(self):
        path = self.spec_with([{"name": "x", "projector": {"layout": "two-up", "sources": ["PC"]},
                                "return": "same:projector"}])
        code, _, err = run("apply", self.src, path, "-o", self.p("x.uprj"))
        self.assertEqual(code, 2)
        self.assertIn("needs 2 sources", err)
        path = self.spec_with([{"name": "x", "projector": {"layout": "nope", "sources": ["PC"]},
                                "return": "same:projector"}])
        code, _, err = run("apply", self.src, path, "-o", self.p("y.uprj"))
        self.assertIn("unknown layout", err)

    def test_screen_with_two_outputs(self):
        path = self.spec_with([{"name": "wall", "wall": {"layout": "two-up", "sources": ["PC", "ARS"]}}],
                              screens={"wall": "LED Wall"})
        out = self.p("wall.uprj")
        code, _, err = run("apply", self.src, path, "-o", out)
        self.assertEqual(code, 0, err)
        self.assertEqual(run("verify", self.src, out)[0], 0)
        c = pfpreset.Container.read(out)
        db = pfpreset.Database(c.zip.read(pfpreset.DB_NAME))
        try:
            p = next(x for x in pfpreset.presets(db) if x["name"] == "wall")
            m = p["screen_param"][0]["mosaic"]
            self.assertEqual([o["name"] for o in m["outputs"]], ["OUTPUT 3-5", "OUTPUT 4-7"])
            self.assertEqual([o["pos"] for o in m["outputs"]],
                             [{"x": 0, "y": 2400, "width": 1920, "height": 1080},
                              {"x": 1920, "y": 2400, "width": 1920, "height": 1080}])
            self.assertEqual(m["splice"], {"row": 1, "column": 2})
            self.assertEqual(m["window"], {"x": 0, "y": 2400, "width": 3840, "height": 1080})
        finally:
            db.close()

    def test_layouts_command(self):
        code, out, _ = run("layouts", "--size", "3840x2160")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["layouts"]["full"]["rects"], [[0, 0, 3840, 2160]])
        self.assertGreaterEqual(len(data["layouts"]), 32)


class TestCover(Base):
    """Thin camera strips: the picture keeps 16:9 and is trimmed with the layer mask (or a source crop)."""

    def preset(self, path, name):
        c = pfpreset.Container.read(path)
        db = pfpreset.Database(c.zip.read(pfpreset.DB_NAME))
        try:
            return next(x for x in pfpreset.presets(db) if x["name"] == name)
        finally:
            db.close()

    def apply(self, presets, screens=None):
        self.write_spec({**SPEC, "screens": screens or {"projector": "Screen 1"}, "presets": presets}, "cov.json")
        out = self.p("cov.uprj")
        code, _, err = run("apply", self.src, self.p("cov.json"), "-o", out)
        self.assertEqual(code, 0, err)
        return out

    def test_trim_maths(self):
        # matches what PixelFlow saved for a hand-masked layer: 1225 wide, 344 px off the left = 28082
        self.assertEqual(pfpreset._ratio(344, 1225), 28082)
        self.assertEqual(pfpreset._ratio(78, 451), 17295)
        t = pfpreset.trim_layer(1440, 135, 480, 810, 0, 0)
        self.assertEqual(t, {"pos": (960, 135), "size": (1440, 810),
                             "mask": {"left": 480, "right": 480, "top": 0, "bottom": 0}})
        flat = pfpreset.trim_layer(0, 400, 1920, 400, 0, 0)  # wider than 16:9: trim top and bottom
        self.assertEqual(flat["size"], (1920, 1080))
        self.assertEqual(flat["mask"]["top"] + flat["mask"]["bottom"], 680)
        edge = pfpreset.trim_layer(0, 135, 480, 810, 0, 0)  # would start left of the screen: source crop
        self.assertEqual(edge["pos"], (0, 135))
        self.assertEqual(edge["size"], (480, 810))
        self.assertAlmostEqual(edge["crop"]["x"], 1 / 3)
        self.assertAlmostEqual(edge["crop"]["w"], 1 / 3)
        self.assertEqual(pfpreset.trim_layer(0, 0, 1920, 1080, 0, 0), {"pos": (0, 0), "size": (1920, 1080)})

    def test_strip_is_written_as_a_mask(self):
        out = self.apply([{"name": "strip", "projector": {"layout": "slide-cam-strip-right", "sources": ["PC", "CAM"]}}])
        p = self.preset(out, "strip")
        cam = [l for l in p["layer_param"] if l["type"] == pfpreset.LAYER_NORMAL][1]
        # Screen 1 is 3840x2160: strip 960 wide, 1620 high; the camera is 2880 wide and masked 960 each side
        self.assertEqual((cam["position"], cam["size"]), ({"x": 1920, "y": 270}, {"width": 2880, "height": 1620}))
        self.assertEqual(cam["mask"], {"enable": 1, "left": 960, "leftRatio": 33333, "right": 960,
                                       "rightRatio": 33333, "top": 0, "topRatio": 0, "buttom": 0, "buttomRatio": 0})
        self.assertEqual(cam["crop"]["enable"], 0)
        win = next(s for s in p["screen_ids"] if s["name"] == "Screen 1")["layers"]
        self.assertIn({"serial": 2, "type": 2, "window": {"width": 2880, "height": 1620, "x": 1920, "y": 270},
                       "enable": 1}, win)  # both records hold the whole layer, as PixelFlow does
        shown = self.layouts(out)["strip"]["Screen 1"]
        self.assertEqual(shown[1], {"source": "CAM", "rect": [2880, 270, 960, 1620], "cover": True})
        code, report, _ = run("verify", self.src, out)
        self.assertEqual(code, 0, report)
        self.assertIn("all layers inside the screen", report)
        self.assertNotIn("WARN", report)

    def test_left_edge_strip_uses_crop_and_warns(self):
        out = self.apply([{"name": "left", "projector": {"layout": "slide-cam-strip-left", "sources": ["CAM", "PC"]}}])
        cam = [l for l in self.preset(out, "left")["layer_param"] if l["type"] == pfpreset.LAYER_NORMAL][0]
        self.assertEqual((cam["position"], cam["size"]), ({"x": 0, "y": 270}, {"width": 960, "height": 1620}))
        self.assertEqual(cam["crop"], {"enable": 1, "widthRatio": 33333, "heightRatio": 100000,
                                       "xRatio": 33333, "yRatio": 0})
        self.assertEqual(cam["mask"]["enable"], 0)
        code, report, _ = run("verify", self.src, out)
        self.assertEqual(code, 0, report)
        self.assertIn("source crop", report)

    def test_cover_in_a_hand_written_layer_and_on_an_offset_screen(self):
        out = self.apply([{"name": "hand", "return": [{"source": "PC"},
                                                      {"source": "CAM", "rect": [1440, 0, 480, 1080], "cover": True}]}],
                         screens={"return": "Screen 2"})
        cam = [l for l in self.preset(out, "hand")["layer_param"] if l["type"] == pfpreset.LAYER_NORMAL][1]
        self.assertEqual(cam["position"], {"x": 4000 + 1440 - 720, "y": 900})  # canvas offset of Screen 2
        self.assertEqual(run("verify", self.src, out)[0], 0)
        self.write_spec({**SPEC, "presets": [{"name": "bad", "projector": [{"source": "CAM", "cover": "yes"}]}]},
                        "bad.json")
        code, _, err = run("apply", self.src, self.p("bad.json"), "-o", self.p("bad.uprj"))
        self.assertEqual(code, 2)
        self.assertIn("cover must be true or false", err)

    def test_verify_catches_a_broken_mask(self):
        out = self.apply([{"name": "strip", "projector": {"layout": "sign-side", "sources": ["PC", "CAM"]}}])
        c = pfpreset.Container.read(out)
        db = pfpreset.Database(c.zip.read(pfpreset.DB_NAME))
        try:
            p = next(x for x in pfpreset.presets(db) if x["name"] == "strip")
            lp = p["layer_param"]
            cam = [l for l in lp if l["type"] == pfpreset.LAYER_NORMAL][1]
            cam["mask"]["leftRatio"] = 5
            db.con.execute("update t_preset set layer_param = ? where id = ?", (pfpreset._j(lp), p["id"]))
            db.con.commit()
            bad = self.p("bad.uprj")
            c.write(bad, db.bytes())
        finally:
            db.close()
        code, report, _ = run("verify", self.src, bad)
        self.assertEqual(code, 1)
        self.assertIn("FAIL", report)
        self.assertIn("masks and crops", report)

    def test_wide_strip_layouts_need_room(self):
        self.assertEqual(pfpreset.layout_rects("wide-slide-strips", 5760, 1080)[1], (1096, 0, 608, 1080))  # ends 216 px (0.2 x height) before the slide
        self.assertTrue(all(c for _, c in pfpreset.layout_slots("wide-panel-strips", 5760, 1080)[1:]))
        for name in ("wide-slide-strips", "wide-panel-strips"):
            with self.assertRaises(pfpreset.PfError):
                pfpreset.layout_slots(name, 2560, 1080)  # 21:9 is too narrow for these

    def test_layouts_command_shows_cover(self):
        data = json.loads(run("layouts", "--size", "1920x1080")[1])["layouts"]
        self.assertEqual(data["slide-cam-strip-right"]["cover"], [False, True])
        self.assertEqual(data["slide-cam-strip-right"]["rects"], [[0, 135, 1440, 810], [1440, 135, 480, 810]])
        self.assertEqual(data["panel-5-strips"]["sources"], 5)


class TestExamples(Base):
    def test_every_example_applies_and_verifies(self):
        folder = os.path.join(HERE, "..", "examples")
        names = sorted(f for f in os.listdir(folder) if f.endswith(".json"))
        self.assertGreaterEqual(len(names), 3)
        for name in names:
            out = self.p(name + ".uprj")
            code, _, err = run("apply", self.src, os.path.join(folder, name), "-o", out)
            self.assertEqual(code, 0, (name, err))
            code, report, _ = run("verify", self.src, out)
            self.assertEqual(code, 0, (name, report))


class TestResync(Base):
    def resaved(self, path):
        """The same project after a re-save: new screen IDs, Screen 2 moved on the canvas."""
        moved = [list(s) for s in fixture.SCREENS]
        for s in moved:
            s[4] = s[4][:-1] + "f"
        moved[1][8], moved[1][9] = 4100, 950
        fresh = self.p("fresh.uprj")
        fixture.make_uprj(fresh, screens=[tuple(s) for s in moved])
        # copy the presets of `path` into the re-saved project
        src = pfpreset.Container.read(path)
        dst = pfpreset.Container.read(fresh)
        sdb = pfpreset.Database(src.zip.read(pfpreset.DB_NAME))
        ddb = pfpreset.Database(dst.zip.read(pfpreset.DB_NAME))
        rows = [tuple(r) for r in sdb.q("select * from t_preset")]
        ddb.con.execute("delete from t_preset")
        ddb.con.executemany("insert into t_preset values (%s)" % ",".join("?" * len(rows[0])), rows)
        out = self.p("resaved.uprj")
        dst.write(out, ddb.bytes())
        sdb.close()
        ddb.close()
        return out

    def test_realigns_ids_outputs_and_offsets(self):
        out = self.p("out.uprj")
        run("apply", self.src, self.spec, "-o", out)
        before = self.layouts(out)
        stale = self.resaved(out)
        code, report, _ = run("verify", self.src, stale)
        self.assertIn("FAIL", report)  # stale IDs are detected
        fixed = self.p("fixed.uprj")
        code, _, err = run("resync", stale, "-o", fixed)
        self.assertEqual(code, 0, err)
        code, report, _ = run("verify", stale, fixed)
        self.assertEqual(code, 0, report)
        self.assertIn("WARN preset 1", report)  # the hand-made preset keeps its off-screen layer
        after = self.layouts(fixed)
        for name in ("01 Title", "02 Two up", "03 Small"):
            self.assertEqual(after[name], before[name])


if __name__ == "__main__":
    unittest.main()
