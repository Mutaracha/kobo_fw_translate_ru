#!/usr/bin/env python3
"""Create Avenir Next aliases from Jost and align Cyrillic lowercase и/й.

Requires fontTools for development-time preparation only. The KoboRoot packager
uses the checked-in outputs under patch/fonts/jost_as_avenir.
"""
from pathlib import Path

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / 'patch/fonts'
OUTPUT_DIR = SOURCE_DIR / 'jost_as_avenir'
LOWERCASE_X_HEIGHT = 460
FACES = (
    ('Jost-Regular.ttf', 'Avenir.ttf'),
    ('Jost-Bold.ttf', 'Avenir-Bold.ttf'),
    ('Jost-Italic.ttf', 'Avenir-Italic.ttf'),
    ('Jost-BoldItalic.ttf', 'Avenir-BoldItalic.ttf'),
)


def rename_jost_family(font):
    for record in list(font['name'].names):
        if record.nameID not in (1, 3, 4, 6):
            continue
        old_name = record.toUnicode()
        if 'Jost' not in old_name:
            continue
        family = 'Avenir Next' if record.nameID in (1, 4) else 'AvenirNext'
        font['name'].setName(old_name.replace('Jost', family), record.nameID,
                             record.platformID, record.platEncID, record.langID)


def fit_to_x_height(glyph, glyph_order, contours):
    if glyph.isComposite():
        raise ValueError(f'{glyph_order}: expected simple glyph outline')
    coords = glyph.coordinates
    ends = glyph.endPtsOfContours
    start, end = 0, ends[contours - 1]
    body_points = range(start, end + 1)
    body_y = [coords[i][1] for i in body_points]
    lower, upper = min(body_y), max(body_y)
    if upper <= lower:
        raise ValueError(f'{glyph_order}: invalid vertical bounds {lower}..{upper}')
    for i in body_points:
        x, y = coords[i]
        y = round((y - lower) * LOWERCASE_X_HEIGHT / (upper - lower))
        coords[i] = (x, y)
    glyph.recalcBounds(None)
    return upper - LOWERCASE_X_HEIGHT


def align_cyrillic_i_and_short_i(font):
    glyf = font['glyf']
    i_glyph = glyf['uni0438']
    fit_to_x_height(i_glyph, 'uni0438', len(i_glyph.endPtsOfContours))

    short_i = glyf['uni0439']
    if short_i.isComposite() or len(short_i.endPtsOfContours) != 4:
        raise ValueError('uni0439: expected three body contours and one breve contour')
    delta = fit_to_x_height(short_i, 'uni0439', 3)
    breve_start = short_i.endPtsOfContours[2] + 1
    for i in range(breve_start, len(short_i.coordinates)):
        x, y = short_i.coordinates[i]
        short_i.coordinates[i] = (x, y - delta)
    short_i.recalcBounds(None)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for source, output in FACES:
        font = TTFont(SOURCE_DIR / source)
        rename_jost_family(font)
        align_cyrillic_i_and_short_i(font)
        font.save(OUTPUT_DIR / output)
        font.close()


if __name__ == '__main__':
    main()
