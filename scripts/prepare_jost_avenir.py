#!/usr/bin/env python3
"""Build Avenir Next-named NV Jost faces, borrowing only Cyrillic и/й outlines.

Lowercase и/й use angular NV Jost uppercase И outlines fitted to the lowercase
baseline and x-height; й retains its original NV Jost breve.
NV Jost advances, side bearings, weights, and every other glyph remain unchanged.
Requires fontTools only for this development-time generation step.
"""
from copy import deepcopy
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph
from fontTools.ttLib.tables.ttProgram import Program

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / 'patch/fonts'
OUTPUT_DIR = SOURCE_DIR / 'jost_as_avenir'
LOWERCASE_BASELINE = 0
LOWERCASE_X_HEIGHT = 460
FACES = (
    ('NV_Jost-Regular.ttf', 'Avenir.ttf', 'Avenir.ttf'),
    ('NV_Jost-Bold.ttf', 'Avenir-Bold.ttf', 'Avenir-Bold.ttf'),
    ('NV_Jost-Italic.ttf', 'Avenir-Italic.ttf', 'Avenir-Italic.ttf'),
    ('NV_Jost-BoldItalic.ttf', 'Avenir-BoldItalic.ttf', 'Avenir-BoldItalic.ttf'),
)


def rename_nv_jost(font):
    for record in list(font['name'].names):
        if record.nameID not in (1, 3, 4, 6):
            continue
        old_name = record.toUnicode()
        if 'NV Jost' not in old_name and 'NV_Jost' not in old_name:
            continue
        new_name = old_name.replace('NV Jost', 'Avenir Next').replace('NV_Jost', 'AvenirNext')
        font['name'].setName(new_name, record.nameID, record.platformID,
                             record.platEncID, record.langID)


def get_expanded(font, glyph_name):
    glyf = font['glyf']
    glyph = glyf[glyph_name]
    coordinates, end_points, flags = glyph.getCoordinates(glyf)
    if not end_points:
        raise ValueError(f'{glyph_name}: empty outline')
    return coordinates, list(end_points), flags


def replace_i_and_short_i(target, source):
    target_glyf = target['glyf']
    source_glyf = source['glyf']
    target_i = target_glyf['uni0438']
    target_short_i = target_glyf['uni0439']
    source_i = source_glyf['uni0438']
    source_cap_i = source_glyf['uni0418']
    target_bounds = (target_i.xMin, target_i.yMin, target_i.xMax, target_i.yMax)
    source_bounds = (source_i.xMin, source_i.yMin, source_i.xMax, source_i.yMax)
    cap_bounds = (source_cap_i.xMin, source_cap_i.yMin, source_cap_i.xMax, source_cap_i.yMax)
    target_width = target_bounds[2] - target_bounds[0]
    source_width = source_bounds[2] - source_bounds[0]
    target_height = target_bounds[3] - target_bounds[1]
    source_height = source_bounds[3] - source_bounds[1]
    if min(target_width, source_width, target_height, source_height) <= 0:
        raise ValueError('Invalid и bounds in source/target font')

    cap_coords, cap_ends, cap_flags = get_expanded(source, 'uni0418')
    short_coords, short_ends, short_flags = get_expanded(target, 'uni0439')
    for glyph_name in ('uni0438', 'uni0439'):
        coords, end_points, flags = cap_coords, cap_ends, cap_flags
        body_contours = len(cap_ends)
        result = Glyph()
        result.numberOfContours = len(end_points) + (1 if glyph_name == 'uni0439' else 0)
        result.coordinates = deepcopy(coords)
        result.endPtsOfContours = list(end_points)
        result.flags = deepcopy(flags)
        result.program = Program()

        point_start = 0
        for contour_index, point_end in enumerate(end_points):
            for point_index in range(point_start, point_end + 1):
                x, y = coords[point_index]
                x = target_bounds[0] + round((x - cap_bounds[0]) * target_width / (cap_bounds[2] - cap_bounds[0]))
                # Use the uppercase И's angular diagonal, scaled to the lowercase
                # bounds so both vertical stems terminate at the same height.
                y = LOWERCASE_BASELINE + round((y - cap_bounds[1]) * LOWERCASE_X_HEIGHT / (cap_bounds[3] - cap_bounds[1]))
                result.coordinates[point_index] = (x, y)
            point_start = point_end + 1
        if glyph_name == 'uni0439':
            breve_start = short_ends[-2] + 1
            result.coordinates.extend(deepcopy(short_coords[breve_start:short_ends[-1] + 1]))
            result.flags.extend(deepcopy(short_flags[breve_start:short_ends[-1] + 1]))
            result.endPtsOfContours.append(len(result.coordinates) - 1)
        result.recalcBounds(target_glyf)
        target_glyf[glyph_name] = result


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for nv_name, avenir_name, output_name in FACES:
        nv = TTFont(SOURCE_DIR / nv_name)
        avenir = TTFont(SOURCE_DIR / avenir_name)
        rename_nv_jost(nv)
        replace_i_and_short_i(nv, avenir)
        nv.save(OUTPUT_DIR / output_name)
        nv.close()
        avenir.close()


if __name__ == '__main__':
    main()
