"""Draw the presets in a scenes file as screen thumbnails (SVG). Dev-only.

    python3 tools/render_preview.py examples/symposium-4k.json docs/images/preview.svg
    rsvg-convert -w 1600 docs/images/preview.svg -o docs/images/preview.png

Screen sizes come from "preview_sizes" in the scenes file (role -> [width, height]).
"""
import json
import os
import sys
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import pfpreset  # noqa: E402

BG, FG, MUTED, LINE = "#0F1012", "#F2F0EA", "#8A8F98", "#2A2D32"
PALETTE = ["#FFB21E", "#7FC8B8", "#D9D4C7", "#5E6670", "#3E454E", "#9A7FD1", "#C9706B", "#6F94C9", "#B9C46F"]
DARK_TEXT = {"#FFB21E", "#7FC8B8", "#D9D4C7", "#B9C46F"}


def resolve(spec, preset, role):
    val = preset.get(role, spec.get("defaults", {}).get(role))
    while isinstance(val, str) and val.startswith("same:"):
        role = val[5:]
        val = preset.get(role, spec.get("defaults", {}).get(role))
    return val, role


def thumb(x, y, tw, size, items, colors, labels):
    W, H = size
    th = tw * H / W
    s = tw / W
    out = [f'<rect x="{x}" y="{y}" width="{tw}" height="{th:.1f}" fill="#000" stroke="{LINE}" stroke-width="2"/>']
    texts = []
    for n, it in enumerate(items):
        rx, ry, rw, rh = it["rect"]
        k = it["source"]
        col = colors[k]
        X, Y, Wd, Hd = x + rx * s, y + ry * s, rw * s, rh * s
        out.append(f'<rect x="{X:.1f}" y="{Y:.1f}" width="{Wd:.1f}" height="{Hd:.1f}" fill="{col}" '
                   f'stroke="#000" stroke-width="1.5"/>')
        if Wd > 46:
            fs = 14 if Wd > 110 else 11
            tc = "#141414" if col in DARK_TEXT else FG
            covered = n == 0 and len(items) > 1 and (rw, rh) == (W, H)
            ty = Y + Hd - 7 if covered else Y + fs + 5  # a full-screen background is labelled bottom left
            texts.append(f'<text x="{X + 7:.1f}" y="{ty:.1f}" font-family="Inter" font-weight="600" '
                         f'font-size="{fs}" fill="{tc}">{escape(labels.get(k, k))}</text>')
    out += texts
    return "\n".join(out), th


def main(src, dst):
    with open(src, encoding="utf-8") as f:
        spec = json.load(f)
    roles = list(spec["screens"])
    sizes = {r: tuple(spec.get("preview_sizes", {}).get(r, (1920, 1080))) for r in roles}
    keys = list(spec.get("sources", {}))
    colors = {k: PALETTE[i % len(PALETTE)] for i, k in enumerate(keys)}
    labels = {k: k.replace("_", " ").title().replace("Pc", "Slides").replace("Ars", "Voting") for k in keys}
    W, gap, gutter, th = 1600, 24, 110, 169
    if len(roles) == 1:
        th = 214
    widths = {r: th * sizes[r][0] / sizes[r][1] for r in roles}
    block = sum(widths.values()) + (len(roles) - 1) * gap
    if block > W - 112:  # many screens: shrink the thumbnails so one preset fits on a row
        th *= (W - 112 - (len(roles) - 1) * gap) / (block - (len(roles) - 1) * gap)
        widths = {r: th * sizes[r][0] / sizes[r][1] for r in roles}
        block = sum(widths.values()) + (len(roles) - 1) * gap
    cols = max(1, int((W - 112 + gutter) // (block + gutter)))
    margin = (W - cols * block - (cols - 1) * gutter) / 2
    rowh = th + 74
    n = len(spec["presets"])
    rows = (n + cols - 1) // cols
    top = 130
    H = top + rows * rowh + 30
    roles_txt = " / ".join(f"{r.capitalize()} {sizes[r][0]}x{sizes[r][1]}" for r in roles)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H:.0f}" width="{W}" height="{H:.0f}">',
         f'<rect width="{W}" height="{H:.0f}" fill="{BG}"/>',
         f'<text x="{margin:.0f}" y="64" font-family="Inter Display" font-weight="600" font-size="30" fill="{FG}">'
         f'{escape(spec.get("event", "Presets"))}</text>',
         f'<text x="{margin:.0f}" y="98" font-family="Inter" font-size="17" fill="{MUTED}">'
         f'{n} presets in {escape(os.path.basename(src))} · {escape(roles_txt)}</text>']
    for i, p in enumerate(spec["presets"]):
        cx = margin + (i % cols) * (block + gutter)
        cy = top + (i // cols) * rowh
        o.append(f'<text x="{cx:.0f}" y="{cy + 22}" font-family="Inter" font-weight="600" font-size="18" '
                 f'fill="{FG}">{escape(p["name"])}</text>')
        tx = cx
        for j, role in enumerate(roles):
            val, src_role = resolve(spec, p, role)
            w, h = sizes[role]
            scr = {"name": role, "width": w, "height": h}
            src = {"width": sizes[src_role][0], "height": sizes[src_role][1]}
            items = []
            layers = pfpreset.expand(val, scr, p["name"])
            if isinstance(val, list):
                layers = pfpreset._scale_pixels(layers, src, scr)
            for it in layers:
                items.append({"source": it["source"], "rect": pfpreset._rect(it.get("rect", "full"), scr, p["name"])})
            label = role.upper() + ("" if src_role == role else "  =  " + src_role.upper())
            o.append(f'<text x="{tx:.0f}" y="{cy + 46}" font-family="Inter" font-size="13" fill="{MUTED}" '
                     f'letter-spacing="1">{escape(label)}</text>')
            o.append(thumb(tx, cy + 54, widths[role], sizes[role], items, colors, labels)[0])
            tx += widths[role] + gap
    o.append("</svg>")
    with open(dst, "w", encoding="utf-8") as f:
        f.write("\n".join(o) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
