#!/usr/bin/env python3
"""Rebuild readme/glyphs.json from the IBM Plex fonts (SIL OFL 1.1, see readme/OFL-IBM-Plex.txt).

Run this only when content.json needs a character that glyphs.json does not have.
build.py itself uses only the standard library and the outlines stored here.

  uv run --with fonttools --with uharfbuzz python3 readme/fonts.py FONT_DIR

FONT_DIR holds IBMPlexSansJP-{Regular,Medium,SemiBold}.ttf and IBMPlexMono-{Regular,Medium}.ttf
from https://github.com/google/fonts/tree/main/ofl (ibmplexsansjp, ibmplexmono).
"""
import json, os, sys

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = {
    'sans': 'IBMPlexSansJP-Regular.ttf',
    'sans-medium': 'IBMPlexSansJP-Medium.ttf',
    'sans-semibold': 'IBMPlexSansJP-SemiBold.ttf',
    'mono': 'IBMPlexMono-Regular.ttf',
    'mono-medium': 'IBMPlexMono-Medium.ttf',
}
ASCII = ''.join(chr(c) for c in range(0x20, 0x7F))
EXTRA = '·—–→←’‘“”…×é★'


IMAGE_FIELDS = {'name', 'nameJa', 'eyebrow', 'tagline', 'chips', 'title', 'note', 'category', 'label', 'desc',
                'stack', 'code'}


def content_chars():
    """Every character that content.json puts into an image (README-only text is left out)."""
    data = json.load(open(os.path.join(HERE, 'content.json'), encoding='utf-8'))
    out = set()

    def walk(v, key=None):
        if isinstance(v, str):
            if key in IMAGE_FIELDS:
                out.update(v)
        elif isinstance(v, list):
            for x in v:
                walk(x, key)
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, k)
    walk({k: data[k] for k in ('hero', 'work', 'school')})
    walk(data['stack'], 'stack')
    return out


def outline(font, gname):
    gs = font.getGlyphSet()
    pen = SVGPathPen(gs, ntos=lambda v: str(round(v)))
    gs[gname].draw(pen)
    return pen.getCommands()


def kerning(path, chars, cmap):
    blob = hb.Blob.from_file_path(path)
    face = hb.Face(blob)
    font = hb.Font(face)
    kern = {}
    latin = [c for c in chars if ord(c) < 0x2000 and ord(c) in cmap and c != ' ']
    for a in latin:
        for b in latin:
            buf = hb.Buffer()
            buf.add_str(a + b)
            buf.guess_segment_properties()
            hb.shape(font, buf, {'kern': True, 'liga': False, 'calt': False})
            pos = buf.glyph_positions
            if len(pos) != 2:
                continue
            base = font.get_glyph_h_advance(font.get_nominal_glyph(ord(a)))
            delta = pos[0].x_advance - base
            if delta:
                kern[a + b] = delta
    return kern


def main():
    src = sys.argv[1]
    chars = sorted(set(ASCII) | set(EXTRA) | content_chars())
    out = {}
    for key, name in FONTS.items():
        path = os.path.join(src, name)
        font = TTFont(path)
        cmap = font.getBestCmap()
        hmtx = font['hmtx']
        glyphs, missing = {}, []
        for ch in chars:
            g = cmap.get(ord(ch))
            if g is None:
                missing.append(ch)
                continue
            glyphs[ch] = [hmtx[g][0], outline(font, g)]
        out[key] = {
            'upm': font['head'].unitsPerEm,
            'ascender': font['hhea'].ascent,
            'descender': font['hhea'].descent,
            'glyphs': glyphs,
            'kern': kerning(path, chars, cmap),
        }
        print(f'{key}: {len(glyphs)} glyphs, {len(out[key]["kern"])} kerning pairs, missing {"".join(missing)!r}')
    with open(os.path.join(HERE, 'glyphs.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
        f.write('\n')


if __name__ == '__main__':
    main()
