#!/usr/bin/env python3
"""
Generate all Cubicle logomarks and wordmarks in SVG (outlined vector paths)
and high-resolution transparent PNG across all four brand colorways:
  - brand-light  (for light backgrounds: warm paper / white)
  - brand-dark   (for dark backgrounds: charcoal / black)
  - mono-light   (monochrome deep ink for light backgrounds)
  - mono-dark    (monochrome white for dark backgrounds)

Requires:
  - Python 3 with fonttools & brotli (e.g. `uvx --with fonttools --with brotli python scripts/generate.py`)
  - Inkscape CLI (`inkscape`) for crisp PNG rasterization
  - Chakra Petch (600) & IBM Plex Mono (500) woff2/ttf files
"""

import argparse
import os
import re
import subprocess
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.boundsPen import BoundsPen

DEFAULT_MEDIA_DIR = "/Users/rosco/repos/work/website/out/_next/static/media"

FONT_REL = {
    "cp600": "0ae4ea64f35ab5f6-s.p.1d4mg4yt567i3.woff2",
    "mono500": "9f5be66613d9c872-s.p.27korwsf9c79u.woff2",
}

# One quarter of the Cubicle mark (top-left), traced from the 256px app icon.
# Visual bounds: x in [20, 122] (w=102), y in [20, 126] (h=106).
CUBICLE_QUARTER = (
    "M24 20H118a4 4 0 0 1 4 4V122a4 4 0 0 1-4 4H25a3 3 0 0 1-3-3V118"
    "a3 3 0 0 1 3-3H78V75A16 16 0 0 0 62 59H24a4 4 0 0 1-4-4V24a4 4 0 0 1 4-4Z"
)

COLORWAYS = {
    "brand-light": {"mark": "#b05930", "text": "#1b1714", "accent": "#b05930"},
    "brand-dark":  {"mark": "#d47342", "text": "#f2eee8", "accent": "#d47342"},
    "mono-light":  {"mark": "#1b1714", "text": "#1b1714", "accent": "#1b1714"},
    "mono-dark":   {"mark": "#ffffff", "text": "#ffffff", "accent": "#ffffff"},
}


def fmt_num(n: float, decimals: int = 2) -> str:
    s = f"{n:.{decimals}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def clean_path(d: str) -> str:
    return re.sub(r"-?\d+\.\d+", lambda m: fmt_num(float(m.group(0)), 2), d)


def build_kern_map(font: TTFont) -> dict:
    kerns = {}
    if "GPOS" not in font:
        return kerns
    gpos = font["GPOS"].table
    for lookup in gpos.LookupList.Lookup:
        if lookup.LookupType != 2:
            continue
        for st in lookup.SubTable:
            if st.Format == 1:
                for g1, pset in zip(st.Coverage.glyphs, st.PairSet):
                    for pvr in pset.PairValueRecord:
                        if pvr.Value1 and pvr.Value1.XAdvance:
                            kerns[(g1, pvr.SecondGlyph)] = kerns.get((g1, pvr.SecondGlyph), 0) + pvr.Value1.XAdvance
            elif st.Format == 2:
                c1 = st.ClassDef1.classDefs
                c2 = st.ClassDef2.classDefs
                cov = set(st.Coverage.glyphs)
                g2_all = set(c2.keys()) | set(font.getGlyphOrder())
                for g1 in cov:
                    k1 = c1.get(g1, 0)
                    row = st.Class1Record[k1].Class2Record
                    for g2 in g2_all:
                        k2 = c2.get(g2, 0)
                        if k2 < len(row):
                            vr = row[k2].Value1
                            if vr and vr.XAdvance:
                                kerns[(g1, g2)] = kerns.get((g1, g2), 0) + vr.XAdvance
    return kerns


def text_to_path(fonts, kerns_map, font_key, text, font_size, tracking_em=0.0, x_offset=0.0, baseline_y=0.0, extra_kerns=None):
    font = fonts[font_key]
    upm = font["head"].unitsPerEm
    scale = font_size / upm
    cmap = font.getBestCmap()
    gs = font.getGlyphSet()
    hmtx = font["hmtx"]
    kerns = kerns_map[font_key]
    extra_kerns = extra_kerns or {}

    pen = SVGPathPen(gs)
    bpen = BoundsPen(gs)

    cursor = x_offset
    prev_g = None
    prev_ch = None
    for ch in text:
        g = cmap[ord(ch)]
        if prev_g is not None:
            k = kerns.get((prev_g, g), 0) + extra_kerns.get((prev_ch, ch), 0)
            cursor += (k + tracking_em * upm) * scale
        t = (scale, 0, 0, -scale, cursor, baseline_y)
        gs[g].draw(TransformPen(pen, t))
        gs[g].draw(TransformPen(bpen, t))
        cursor += hmtx[g][0] * scale
        prev_g = g
        prev_ch = ch

    return clean_path(pen.getCommands()), bpen.bounds


def single_mark_svg(x, y, height, fill):
    s = height / 106.0
    w = 102.0 * s
    tx = x + 122.0 * s
    ty = y - 20.0 * s
    svg = (
        f'<path fill="{fill}" d="{CUBICLE_QUARTER}" '
        f'transform="matrix({fmt_num(-s, 4)} 0 0 {fmt_num(s, 4)} {fmt_num(tx, 2)} {fmt_num(ty, 2)})"/>'
    )
    return svg, (x, y, x + w, y + height)


def quad_mark_svg(x, y, size, fill):
    s = size / 216.0
    tx = x - 20.0 * s
    ty = y - 20.0 * s
    svg = (
        f'<g fill="{fill}" transform="translate({fmt_num(tx, 2)} {fmt_num(ty, 2)}) scale({fmt_num(s, 4)})">\n'
        f'    <path d="{CUBICLE_QUARTER}"/>\n'
        f'    <path d="{CUBICLE_QUARTER}" transform="matrix(-1 0 0 1 256 0)"/>\n'
        f'    <path d="{CUBICLE_QUARTER}" transform="matrix(1 0 0 -1 0 256)"/>\n'
        f'    <path d="{CUBICLE_QUARTER}" transform="matrix(-1 0 0 -1 256 256)"/>\n'
        f'  </g>'
    )
    return svg, (x, y, x + size, y + size)


def union_bounds(*bs):
    return (
        min(b[0] for b in bs),
        min(b[1] for b in bs),
        max(b[2] for b in bs),
        max(b[3] for b in bs),
    )


def build_framed_svg(render_fn, palette, pad_x=12, pad_y=12, title="Cubicle"):
    _, bounds = render_fn(0.0, 0.0, palette)
    dx = pad_x - bounds[0]
    dy = pad_y - bounds[1]
    vw = (bounds[2] - bounds[0]) + 2 * pad_x
    vh = (bounds[3] - bounds[1]) + 2 * pad_y
    inner, _ = render_fn(dx, dy, palette)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {fmt_num(vw, 2)} {fmt_num(vh, 2)}" '
        f'width="{round(vw)}" height="{round(vh)}" role="img" aria-label="{title}">\n'
        f'{inner}\n'
        f'</svg>\n'
    )


def build_mark_single(palette):
    # Centered inside a 256x256 square viewBox with 20px vertical margin
    mark_h = 216.0
    mark_w = 102.0 * (mark_h / 106.0)
    x = (256.0 - mark_w) / 2.0
    y = 20.0
    mark_el, _ = single_mark_svg(x, y, mark_h, palette["mark"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" '
        f'width="256" height="256" role="img" aria-label="Cubicle">\n'
        f'  {mark_el}\n'
        f'</svg>\n'
    )


def build_mark_grid(palette):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" '
        f'width="256" height="256" role="img" aria-label="Cubicle">\n'
        f'  <g fill="{palette["mark"]}">\n'
        f'    <path d="{CUBICLE_QUARTER}"/>\n'
        f'    <path d="{CUBICLE_QUARTER}" transform="matrix(-1 0 0 1 256 0)"/>\n'
        f'    <path d="{CUBICLE_QUARTER}" transform="matrix(1 0 0 -1 0 256)"/>\n'
        f'    <path d="{CUBICLE_QUARTER}" transform="matrix(-1 0 0 -1 256 256)"/>\n'
        f'  </g>\n'
        f'</svg>\n'
    )


def export_pngs_batch(items: list[tuple[Path, Path, int]]):
    if not items:
        return
    commands = []
    for svg_path, png_path, width in items:
        png_path.parent.mkdir(parents=True, exist_ok=True)
        commands.append(
            f'file-open:{svg_path}; export-type:png; export-filename:{png_path}; '
            f'export-width:{width}; export-background-opacity:0; export-do; file-close'
        )
    commands.append("quit")
    subprocess.run(
        ["inkscape", "--shell"],
        input="\n".join(commands) + "\n",
        text=True,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def main():
    parser = argparse.ArgumentParser(description="Generate Cubicle brand assets")
    parser.add_argument("--fonts-dir", default=DEFAULT_MEDIA_DIR, help="Directory containing Chakra Petch & IBM Plex Mono woff2 files")
    parser.add_argument("--skip-png", action="store_true", help="Skip PNG rasterization")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    fonts = {k: TTFont(os.path.join(args.fonts_dir, fn)) for k, fn in FONT_REL.items()}
    kerns_map = {k: build_kern_map(f) for k, f in fonts.items()}

    # 1. Wordmark horizontal-single (Option 1: Canonical Lockup)
    def render_horizontal_single(dx, dy, pal):
        font_size = 64.0
        cap_h = 0.700 * font_size
        baseline = 60.0 + dy
        mark_h = 52.0
        mark_y = (baseline - cap_h / 2.0) - mark_h / 2.0 - 0.5
        mark_el, mb = single_mark_svg(dx, mark_y, mark_h, pal["mark"])
        gap = 18.0
        _, tb0 = text_to_path(fonts, kerns_map, "cp600", "Cubicle", font_size, tracking_em=-0.025, x_offset=0, baseline_y=baseline)
        txt_d, tb = text_to_path(fonts, kerns_map, "cp600", "Cubicle", font_size, tracking_em=-0.025, x_offset=mb[2] + gap - tb0[0], baseline_y=baseline)
        return f'  {mark_el}\n  <path fill="{pal["text"]}" d="{txt_d}"/>', union_bounds(mb, tb)

    # 2. Wordmark horizontal-grid (Option 2: Four-Bay Architectural)
    def render_horizontal_grid(dx, dy, pal):
        font_size = 64.0
        cap_h = 0.700 * font_size
        baseline = 60.0 + dy
        mark_size = 54.0
        mark_y = (baseline - cap_h / 2.0) - mark_size / 2.0 - 0.5
        mark_el, mb = quad_mark_svg(dx, mark_y, mark_size, pal["mark"])
        gap = 19.0
        _, tb0 = text_to_path(fonts, kerns_map, "cp600", "Cubicle", font_size, tracking_em=-0.02, x_offset=0, baseline_y=baseline)
        txt_d, tb = text_to_path(fonts, kerns_map, "cp600", "Cubicle", font_size, tracking_em=-0.02, x_offset=mb[2] + gap - tb0[0], baseline_y=baseline)
        return f'  {mark_el}\n  <path fill="{pal["text"]}" d="{txt_d}"/>', union_bounds(mb, tb)

    # 3. Wordmark stacked (Option 6: Stacked Emblem)
    def render_stacked(dx, dy, pal):
        mark_size = 86.0
        font_size = 40.0
        _, tb0 = text_to_path(fonts, kerns_map, "cp600", "CUBICLE", font_size, tracking_em=0.16, x_offset=0, baseline_y=0)
        txt_w = tb0[2] - tb0[0]
        txt_h = tb0[3] - tb0[1]
        center_x = dx + max(mark_size, txt_w) / 2.0
        mark_el, mb = quad_mark_svg(center_x - mark_size / 2.0, dy, mark_size, pal["mark"])
        vgap = 20.0
        baseline = mb[3] + vgap + txt_h
        txt_d, tb = text_to_path(fonts, kerns_map, "cp600", "CUBICLE", font_size, tracking_em=0.16, x_offset=center_x - txt_w / 2.0 - tb0[0], baseline_y=baseline)
        return f'  {mark_el}\n  <path fill="{pal["text"]}" d="{txt_d}"/>', union_bounds(mb, tb)

    # 4. Wordmark domain (Option 5: Developer Domain cubicle.sh)
    def render_domain(dx, dy, pal):
        font_size = 60.0
        baseline = 60.0 + dy
        mark_size = 48.0
        mark_y = (baseline - 21.5) - mark_size / 2.0
        mark_el, mb = quad_mark_svg(dx, mark_y, mark_size, pal["mark"])
        gap = 17.0
        _, tb1_0 = text_to_path(fonts, kerns_map, "cp600", "cubicle", font_size, tracking_em=-0.02, x_offset=0, baseline_y=baseline)
        txt1_d, tb1 = text_to_path(fonts, kerns_map, "cp600", "cubicle", font_size, tracking_em=-0.02, x_offset=mb[2] + gap - tb1_0[0], baseline_y=baseline)
        mono_size = 54.0
        extra = {(".", "s"): -195, ("s", "h"): -35}
        _, tb2_0 = text_to_path(fonts, kerns_map, "mono500", ".sh", mono_size, tracking_em=0.0, x_offset=0, baseline_y=baseline, extra_kerns=extra)
        txt2_d, tb2 = text_to_path(fonts, kerns_map, "mono500", ".sh", mono_size, tracking_em=0.0, x_offset=tb1[2] + 4.5 - tb2_0[0], baseline_y=baseline, extra_kerns=extra)
        inner = (
            f'  {mark_el}\n'
            f'  <path fill="{pal["text"]}" d="{txt1_d}"/>\n'
            f'  <path fill="{pal["accent"]}" d="{txt2_d}"/>'
        )
        return inner, union_bounds(mb, tb1, tb2)

    jobs = [
        # (relative_folder, filename_prefix, png_width, builder_fn)
        ("logomarks/single", "cubicle-mark-single", 1024, lambda pal: build_mark_single(pal)),
        ("logomarks/grid",   "cubicle-mark-grid",   1024, lambda pal: build_mark_grid(pal)),
        ("wordmarks/horizontal-single", "cubicle-wordmark-horizontal-single", 1600, lambda pal: build_framed_svg(render_horizontal_single, pal, 12, 12, "Cubicle")),
        ("wordmarks/horizontal-grid",   "cubicle-wordmark-horizontal-grid",   1600, lambda pal: build_framed_svg(render_horizontal_grid, pal, 12, 12, "Cubicle")),
        ("wordmarks/stacked",           "cubicle-wordmark-stacked",           1200, lambda pal: build_framed_svg(render_stacked, pal, 20, 16, "CUBICLE")),
        ("wordmarks/domain",            "cubicle-wordmark-domain",            1600, lambda pal: build_framed_svg(render_domain, pal, 12, 12, "cubicle.sh")),
    ]

    total_svg = 0
    png_queue: list[tuple[Path, Path, int]] = []
    for folder, prefix, png_width, builder in jobs:
        svg_dir = repo_root / folder / "svg"
        png_dir = repo_root / folder / "png"
        svg_dir.mkdir(parents=True, exist_ok=True)
        for colorway, pal in COLORWAYS.items():
            svg_path = svg_dir / f"{prefix}-{colorway}.svg"
            svg_path.write_text(builder(pal), encoding="utf-8")
            total_svg += 1
            if not args.skip_png:
                png_queue.append((svg_path, png_dir / f"{prefix}-{colorway}.png", png_width))

    if png_queue:
        export_pngs_batch(png_queue)

    print(f"Generated {total_svg} SVGs and {len(png_queue)} PNGs in {repo_root}")


if __name__ == "__main__":
    main()
