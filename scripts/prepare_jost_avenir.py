#!/usr/bin/env python3
"""Use Avenir's Cyrillic и/й outlines in Jost faces, preserving Jost metrics.

Requires fontTools for development-time preparation only. The KoboRoot packager
uses the checked-in outputs under patch/fonts/jost_as_avenir.
"""
from copy import deepcopy
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph
from fontTools.ttLib.tables.ttProgram import Program

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / 'patch/fonts'
OUTPUT_DIR = SOURCE_DIR / 'jost_as_avenir'
LOWERCASE_X_HEIGHT = 460
FACES = (
    ('Jost-Regular.ttf', 'Avenir.ttf', 'Avenir.ttf'),
    ('Jost-Bold.ttf', 'Avenir-Bold.ttf', 'Avenir-Bold.ttf'),
    ('Jost-Italic.ttf', 'Avenir-Italic.ttf', 'Avenir-Italic.ttf'),
    ('Jost-BoldItalic.ttf', 'Avenir-BoldItalic.ttf', 'Avenir-BoldItalic.ttf'),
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


def expanded_outline(font, glyph_name):
    glyf = font['glyf']
    glyph = glyf[glyph_name]
    coordinates, end_points, flags = glyph.getCoordinates(glyf)
    if not end_points:
        raise ValueError(f'{glyph_name}: empty outline')
    return coordinates, list(end_points), flags


def copy_avenir_i_glyphs(jost, avenir):
    jost_glyf = jost['glyf']
    avenir_glyf = avenir['glyf']
    source_i = avenir_glyf['uni0438']
    source_i_coords, source_i_ends, source_i_flags = expanded_outline(avenir, 'uni0438')
    source_i_bounds = (source_i.xMin, source_i.yMin, source_i.xMax, source_i.yMax)
    source_width = source_i_bounds[2] - source_i_bounds[0]
    source_height = source_i_bounds[3] - source_i_bounds[1]
    if source_width <= 0 or source_height <= 0:
        raise ValueError('Avenir uni0438 has invalid bounds')

    for glyph_name in ('uni0438', 'uni0439'):
        target = jost_glyf[glyph_name]
        target_x_min, target_x_max = target.xMin, target.xMax
        target_width = target_x_max - target_x_min
        if target_width <= 0:
            raise ValueError(f'Jost {glyph_name} has invalid horizontal bounds')

        if glyph_name == 'uni0438':
            source_coords, end_points, flags = source_i_coords, source_i_ends, source_i_flags
            source_y_bounds = source_i_bounds
            body_contour_count = len(end_points)
        else:
            source_coords, end_points, flags = expanded_outline(avenir, 'uni0439')
            if len(end_points) < 2:
                raise ValueError('Avenir uni0439 must contain a separate breve contour')
            source_y_bounds = source_i_bounds
            body_contour_count = len(end_points) - 1

        # Keep Jost's glyph advance and side bearings: only replace the outlines.
        replacement = Glyph()
        replacement.numberOfContours = len(end_points)
        replacement.coordinates = deepcopy(source_coords)
        replacement.endPtsOfContours = end_points
        replacement.flags = deepcopy(flags)
        replacement.program = Program()

        point_start = 0
        for contour_index, point_end in enumerate(end_points):
            for point_index in range(point_start, point_end + 1):
                x, y = source_coords[point_index]
                x = target_x_min + round((x - source_i_bounds[0]) * target_width / source_width)
                if contour_index < body_contour_count:
                    y = round((y - source_y_bounds[1]) * LOWERCASE_X_HEIGHT / source_height)
                else:
                    # Keep the breve's Avenir shape and gap above the body.
                    y = LOWERCASE_X_HEIGHT + round((y - source_y_bounds[3]) * LOWERCASE_X_HEIGHT / source_height)
                replacement.coordinates[point_index] = (x, y)
            point_start = point_end + 1

        replacement.recalcBounds(jost_glyf)
        jost_glyf[glyph_name] = replacement


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for jost_source, avenir_source, output in FACES:
        jost = TTFont(SOURCE_DIR / jost_source)
        avenir = TTFont(SOURCE_DIR / avenir_source)
        rename_jost_family(jost)
        copy_avenir_i_glyphs(jost, avenir)
        jost.save(OUTPUT_DIR / output)
        jost.close()
        avenir.close()


if __name__ == '__main__':
    main()
