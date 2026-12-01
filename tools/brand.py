"""Generate the brand SVGs (icon and outlined wordmarks). Dev-only; needs fontTools.

    python3 tools/brand.py
"""
import os
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
FONT = os.environ.get("WORDMARK_FONT", "/usr/share/fonts/opentype/inter/InterDisplay-SemiBold.otf")
BG, FG, AMBER, GREY = "#0F1012", "#F2F0EA", "#FFB21E", "#4A4E55"


def outline(text, size, font=FONT, tracking=0.0):
    f = TTFont(font)
    gs, cmap, upm = f.getGlyphSet(), f.getBestCmap(), f["head"].unitsPerEm
    s = size / upm
    x, parts = 0.0, []
    for ch in text:
        g = cmap[ord(ch)]
        pen = SVGPathPen(gs)
        gs[g].draw(TransformPen(pen, (s, 0, 0, -s, x, 0)))
        parts.append(pen.getCommands())
        x += gs[g].width * s + tracking * size
    asc = f["hhea"].ascent * s
    desc = -f["hhea"].descent * s
    return " ".join(p for p in parts if p), x - tracking * size, asc, desc


def wordmark(color):
    d, w, asc, desc = outline("pixelflow-preset-skill", 100, tracking=-0.01)
    h = asc + desc
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 {-asc:.1f} {w:.1f} {h:.1f}" '
            f'width="{w:.0f}" height="{h:.0f}" role="img" aria-label="pixelflow-preset-skill">'
            f'<path fill="{color}" d="{d}"/></svg>\n')


def icon():
    keys = "".join(
        f'<rect x="{252 + i * 140}" y="712" width="100" height="100" rx="22" '
        + (f'fill="{AMBER}"/>' if i == 1 else f'fill="none" stroke="{GREY}" stroke-width="20"/>')
        for i in range(4))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024" role="img" aria-label="pixelflow-preset-skill icon">
<rect width="1024" height="1024" rx="228" fill="{BG}"/>
<rect x="182" y="196" width="660" height="400" rx="28" fill="none" stroke="{FG}" stroke-width="36"/>
<rect x="236" y="290" width="270" height="212" rx="10" fill="{AMBER}"/>
<rect x="530" y="290" width="258" height="212" rx="10" fill="none" stroke="{FG}" stroke-width="22"/>
{keys}
</svg>
'''


def main():
    with open(os.path.join(ROOT, "brand", "app-icon.svg"), "w") as f:
        f.write(icon())
    for name, color in (("black", "#111111"), ("white", "#FFFFFF")):
        with open(os.path.join(ROOT, "brand", "logo", f"pixelflow-preset-skill-wordmark-{name}.svg"), "w") as f:
            f.write(wordmark(color))
    print("brand assets written")


if __name__ == "__main__":
    main()
