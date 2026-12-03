#!/usr/bin/env python3
"""Build Avenir Next-named NV Jost faces, borrowing only Cyrillic и/й outlines.

The borrowed Avenir Next outlines are fitted to NV Jost's lowercase baseline and
x-height; the breve on й keeps its NV Jost gap and height relative to that x-height.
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
    target_bounds = (target_i.xMin, target_i.yMin, target_i.xMax, target_i.yMax)
    source_bounds = (source_i.xMin, source_i.yMin, source_i.xMax, source_i.yMax)
    target_y_coords, target_y_ends, _ = target_short_i.getCoordinates(target_glyf)
    if len(target_y_ends) < 2:
        raise ValueError('NV Jost й must have a separate breve contour')
    target_breve_points = target_y_coords[target_y_ends[-2] + 1:target_y_ends[-1] + 1]
    target_breve_min = min(y for _, y in target_breve_points)
    target_breve_max = max(y for _, y in target_breve_points)
    target_width = target_bounds[2] - target_bounds[0]
    source_width = source_bounds[2] - source_bounds[0]
    target_height = target_bounds[3] - target_bounds[1]
    source_height = source_bounds[3] - source_bounds[1]
    if min(target_width, source_width, target_height, source_height) <= 0:
        raise ValueError('Invalid и bounds in source/target font')

    for glyph_name in ('uni0438', 'uni0439'):
        coords, end_points, flags = get_expanded(source, glyph_name)
        if glyph_name == 'uni0439' and len(end_points) < 2:
            raise ValueError('Avenir Next й must have a separate breve contour')
        body_contours = len(source_glyf['uni0438'].getCoordinates(source_glyf)[1])
        if glyph_name == 'uni0439' and len(end_points) <= body_contours:
            raise ValueError('Avenir Next й must have a separate breve contour')
        source_breve_points = coords[end_points[body_contours - 1] + 1:end_points[body_contours] + 1] if glyph_name == 'uni0439' else []
        source_breve_min = min(y for _, y in source_breve_points) if source_breve_points else 0
        source_breve_max = max(y for _, y in source_breve_points) if source_breve_points else 0
        result = Glyph()
        result.numberOfContours = len(end_points)
        result.coordinates = deepcopy(coords)
        result.endPtsOfContours = end_points
        result.flags = deepcopy(flags)
        result.program = Program()

        point_start = 0
        for contour_index, point_end in enumerate(end_points):
            for point_index in range(point_start, point_end + 1):
                x, y = coords[point_index]
                x = target_bounds[0] + round((x - source_bounds[0]) * target_width / source_width)
                if contour_index < body_contours or y <= source_bounds[3]:
                    # Match the body to NV Jost's ordinary lowercase baseline/x-height
                    # (0..460), rather than the taller overshoot bounds of и itself.
                    y = LOWERCASE_BASELINE + round((y - source_bounds[1]) * LOWERCASE_X_HEIGHT / source_height)
                else:
                    # Keep the NV Jost breve's gap and height relative to the x-height.
                    breve_height = source_breve_max - source_breve_min
                    target_breve_height = target_breve_max - target_breve_min
                    if breve_height <= 0:
                        raise ValueError('Avenir Next й breve has invalid height')
                    normalized_breve_min = LOWERCASE_X_HEIGHT + (target_breve_min - target_bounds[3])
                    y = normalized_breve_min + round((y - source_breve_min) * target_breve_height / breve_height)
                result.coordinates[point_index] = (x, y)
            point_start = point_end + 1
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
