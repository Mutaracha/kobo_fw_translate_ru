#!/usr/bin/env python3
"""Prepare Montserrat faces for Kobo's Avenir Next slots.

kobo-font-fix is applied without changing line metrics, kerning, outlines, or
prefixes. Lowercase Cyrillic и/й get the angular diagonal design of uppercase И;
й keeps the original Montserrat breve. fontTools and kobo-font-fix are development
requirements only; generated faces are checked in for patch packaging.
"""
from copy import deepcopy
from pathlib import Path
import os
import subprocess
import sys

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph
from fontTools.ttLib.tables.ttProgram import Program

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = ROOT / 'patch/fonts'
OUTPUT_DIR = FONT_DIR / 'montserrat_as_avenir'
KOBOfix = Path(os.environ.get('KOBO_FONT_FIX', ROOT.parent / 'kobo-font-fix' / 'kobofix.py'))
FACES = (
    ('Montserrat-Regular.ttf', 'Avenir-Regular.ttf', 'Avenir.ttf'),
    ('Montserrat-Bold.ttf', 'Avenir-Bold.ttf', 'Avenir-Bold.ttf'),
    ('Montserrat-Italic.ttf', 'Avenir-Italic.ttf', 'Avenir-Italic.ttf'),
    ('Montserrat-BoldItalic.ttf', 'Avenir-BoldItalic.ttf', 'Avenir-BoldItalic.ttf'),
)
LOWERCASE_X_HEIGHT = 460


def expanded(font, name):
    glyph = font['glyf'][name]
    coords, ends, flags = glyph.getCoordinates(font['glyf'])
    return deepcopy(coords), list(ends), deepcopy(flags)


def replace_lowercase_i(font):
    glyf = font['glyf']
    old_i = glyf['uni0438']
    old_y = glyf['uni0439']
    lower_bounds = (old_i.xMin, old_i.yMin, old_i.xMax, old_i.yMax)
    y_coords, y_ends, y_flags = expanded(font, 'uni0439')
    i_coords, i_ends, i_flags = expanded(font, 'uni0418')
    upper = glyf['uni0418']
    upper_bounds = (upper.xMin, upper.yMin, upper.xMax, upper.yMax)
    width = lower_bounds[2] - lower_bounds[0]
    height = upper_bounds[3] - upper_bounds[1]
    if width <= 0 or height <= 0 or lower_bounds[3] <= lower_bounds[1]:
        raise ValueError('Invalid glyph bounds for Cyrillic и/й')
    body_contours = len(i_ends)

    for name in ('uni0438', 'uni0439'):
        new = Glyph()
        new.numberOfContours = body_contours
        new.coordinates = deepcopy(i_coords)
        new.endPtsOfContours = list(i_ends)
        new.flags = deepcopy(i_flags)
        new.program = Program()
        start = 0
        for end in i_ends:
            for idx in range(start, end + 1):
                x, y = i_coords[idx]
                x = lower_bounds[0] + round((x - upper_bounds[0]) * width / (upper_bounds[2] - upper_bounds[0]))
                y = round((y - upper_bounds[1]) * LOWERCASE_X_HEIGHT / height)
                new.coordinates[idx] = (x, y)
            start = end + 1
        if name == 'uni0439':
            # Preserve all accent contours from the original breve-bearing glyph.
            accents_start = i_ends[-1] + 1
            if len(y_ends) <= body_contours:
                raise ValueError('Montserrat й must have at least one breve contour')
            new.coordinates.extend(y_coords[accents_start:])
            new.flags.extend(y_flags[accents_start:])
            new.endPtsOfContours.extend(y_ends[body_contours:])
            new.numberOfContours += len(y_ends) - body_contours
        new.recalcBounds(glyf)
        glyf[name] = new


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    sources = []
    output_names = {}
    for source_name, process_name, output_name in FACES:
        source = FONT_DIR / source_name
        if not source.is_file():
            raise FileNotFoundError(source)
        output = OUTPUT_DIR / process_name
        output.write_bytes(source.read_bytes())
        sources.append(output)
        output_names[output] = OUTPUT_DIR / output_name

    if not KOBOfix.is_file():
        raise FileNotFoundError(f'Expected upstream kobo-font-fix at {KOBOfix}')
    subprocess.run([
        sys.executable, str(KOBOfix), *(str(p) for p in sources),
        '--prefix', '', '--line-percent', '0', '--kern', 'skip',
        '--outline', 'skip', '--name', 'Avenir Next',
    ], check=True)

    for path in sources:
        font = TTFont(path)
        replace_lowercase_i(font)
        final_path = output_names[path]
        font.save(final_path)
        font.close()
        if path != final_path:
            path.unlink()


if __name__ == '__main__':
    main()
