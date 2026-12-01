"""Build docs/images/social-preview.svg (1280x640). Dev-only.

    python3 tools/brand.py && python3 tools/social_preview.py
    rsvg-convert -w 1280 docs/images/social-preview.svg -o docs/images/social-preview.png
"""
import os
import re

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
BG, FG, MUTED, AMBER, TEAL, LINE = "#0F1012", "#F2F0EA", "#8A8F98", "#FFB21E", "#7FC8B8", "#2A2D32"


def inner(path):
    s = open(path, encoding="utf-8").read()
    vb = [float(v) for v in re.search(r'viewBox="([^"]+)"', s).group(1).split()]
    body = re.search(r"<svg[^>]*>(.*)</svg>", s, re.S).group(1)
    return vb, body


def main():
    ivb, icon = inner(os.path.join(ROOT, "brand", "app-icon.svg"))
    wvb, word = inner(os.path.join(ROOT, "brand", "logo", "pixelflow-preset-skill-wordmark-white.svg"))
    wm_w = 640
    sc = wm_w / wvb[2]
    thumb = lambda x, y, w, label, parts: (  # noqa: E731
        f'<text x="{x}" y="{y - 12}" font-family="Inter" font-size="15" letter-spacing="1.5" fill="{MUTED}">{label}</text>'
        f'<rect x="{x}" y="{y}" width="{w}" height="{w * 9 / 16:.1f}" fill="#000" stroke="{LINE}" stroke-width="2"/>'
        + "".join(f'<rect x="{x + a * w:.1f}" y="{y + b * w * 9 / 16:.1f}" width="{c * w:.1f}" '
                  f'height="{d * w * 9 / 16:.1f}" fill="{col}" stroke="#000" stroke-width="1.5"/>'
                  for a, b, c, d, col in parts))
    top = 226  # top edge of the wordmark
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 640" width="1280" height="640">
<rect width="1280" height="640" fill="{BG}"/>
<g transform="translate(64 64) scale({140 / ivb[2]:.5f})">{icon}</g>
<g transform="translate(80 {top}) scale({sc:.5f}) translate(0 {-wvb[1]:.1f})">{word}</g>
<text x="80" y="{top + wvb[3] * sc + 62:.0f}" font-family="Inter Display" font-weight="600" font-size="31" fill="{FG}">Turn a show rundown into PixelFlow presets.</text>
<text x="80" y="{top + wvb[3] * sc + 108:.0f}" font-family="Inter" font-size="22" fill="{MUTED}">An Agent Skill that writes presets into a .uprj file,</text>
<text x="80" y="{top + wvb[3] * sc + 140:.0f}" font-family="Inter" font-size="22" fill="{MUTED}">then checks every screen before you open it.</text>
<text x="80" y="566" font-family="Inter" font-size="19" fill="{MUTED}">Agent Skill  ·  Python standard library  ·  MIT  ·  Unofficial</text>
{thumb(872, 112, 328, "PROJECTOR", [(0, .25, .5, .5, AMBER), (.5, .25, .5, .5, TEAL)])}
{thumb(872, 378, 328, "RETURN", [(0, 0, 1, 1, TEAL)])}
</svg>
'''
    out = os.path.join(ROOT, "docs", "images", "social-preview.svg")
    with open(out, "w", encoding="utf-8") as f:
        f.write(svg)
    print("wrote", out)


if __name__ == "__main__":
    main()
