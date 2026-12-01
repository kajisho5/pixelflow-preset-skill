"""Draw every named layout (SVG). Dev-only.

    python3 tools/render_layouts.py docs/images/layouts.svg
    rsvg-convert -w 1600 docs/images/layouts.svg -o docs/images/layouts.png
"""
import os
import sys
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import pfpreset  # noqa: E402

BG, FG, MUTED, LINE = "#0F1012", "#F2F0EA", "#8A8F98", "#2A2D32"
PALETTE = ["#FFB21E", "#7FC8B8", "#D9D4C7", "#6F94C9"]


def tile(o, name, x, y, tw, size):
    sw, sh = size
    th = tw * sh / sw
    s = tw / sw
    o.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{tw:.1f}" height="{th:.1f}" fill="#000" stroke="{LINE}" '
             f'stroke-width="2"/>')
    for k, (rx, ry, rw, rh) in enumerate(pfpreset.layout_rects(name, sw, sh)):
        o.append(f'<rect x="{x + rx * s:.1f}" y="{y + ry * s:.1f}" width="{rw * s:.1f}" height="{rh * s:.1f}" '
                 f'fill="{PALETTE[k % len(PALETTE)]}" stroke="#000" stroke-width="1.5"/>')
        o.append(f'<text x="{x + rx * s + 6:.1f}" y="{y + ry * s + 17:.1f}" font-family="Inter" '
                 f'font-weight="700" font-size="13" fill="#141414">{k + 1}</text>')
    o.append(f'<text x="{x:.1f}" y="{y + th + 24:.1f}" font-family="DejaVu Sans Mono" font-size="15" '
             f'fill="{FG}">{escape(name)}</text>')
    about = pfpreset.LAYOUTS[name]["about"].replace("wide screen: ", "")
    lim = int(tw / 6.6)
    o.append(f'<text x="{x:.1f}" y="{y + th + 46:.1f}" font-family="Inter" font-size="12.5" '
             f'fill="{MUTED}">{escape(about[:lim] + ("…" if len(about) > lim else ""))}</text>')
    return th


def main(dst):
    normal = [n for n, d in pfpreset.LAYOUTS.items() if not d.get("wide")]
    wide = [n for n, d in pfpreset.LAYOUTS.items() if d.get("wide")]
    W, cols, tw, gx, gy = 1600, 5, 264, 44, 92
    margin = (W - cols * tw - (cols - 1) * gx) / 2
    o = []
    y0 = 120
    th = tw * 9 / 16
    for i, name in enumerate(normal):
        tile(o, name, margin + (i % cols) * (tw + gx), y0 + (i // cols) * (th + gy), tw, (1920, 1080))
    y1 = y0 + ((len(normal) + cols - 1) // cols) * (th + gy) + 40
    o.append(f'<text x="{margin:.0f}" y="{y1:.0f}" font-family="Inter Display" font-weight="600" font-size="24" '
             f'fill="{FG}">Wide screens</text>')
    o.append(f'<text x="{margin:.0f}" y="{y1 + 28:.0f}" font-family="Inter" font-size="15" fill="{MUTED}">'
             f'Only on screens wider than 16:9. Shown at 48:9 (5760x1080).</text>')
    wcols = 2
    ww = (W - 2 * margin - gx) / wcols
    wth = ww * 1080 / 5760
    yw = y1 + 56
    for i, name in enumerate(wide):
        tile(o, name, margin + (i % wcols) * (ww + gx), yw + (i // wcols) * (wth + gy), ww, (5760, 1080))
    H = yw + ((len(wide) + wcols - 1) // wcols) * (wth + gy) + 10
    head = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H:.0f}" width="{W}" height="{H:.0f}">',
            f'<rect width="{W}" height="{H:.0f}" fill="{BG}"/>',
            f'<text x="{margin:.0f}" y="60" font-family="Inter Display" font-weight="600" font-size="30" '
            f'fill="{FG}">Layouts</text>',
            f'<text x="{margin:.0f}" y="92" font-family="Inter" font-size="17" fill="{MUTED}">'
            f'Worked out from each screen\'s real size. Numbers show the order of "sources".</text>']
    with open(dst, "w", encoding="utf-8") as f:
        f.write("\n".join(head + o + ["</svg>"]) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
