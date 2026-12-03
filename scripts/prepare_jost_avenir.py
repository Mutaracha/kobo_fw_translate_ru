#!/usr/bin/env python3
"""Prepare the supplied NV Jost faces under the Avenir Next family name.

Only font naming records are changed; glyph outlines, advances, side bearings,
weight, and all other font data are preserved. Requires fontTools for this
optional preparation step; the KoboRoot packager uses checked-in output files.
"""
from pathlib import Path

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / 'patch/fonts'
OUTPUT_DIR = SOURCE_DIR / 'jost_as_avenir'
FACES = (
    ('NV_Jost-Regular.ttf', 'Avenir.ttf'),
    ('NV_Jost-Bold.ttf', 'Avenir-Bold.ttf'),
    ('NV_Jost-Italic.ttf', 'Avenir-Italic.ttf'),
    ('NV_Jost-BoldItalic.ttf', 'Avenir-BoldItalic.ttf'),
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


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for source, output in FACES:
        font = TTFont(SOURCE_DIR / source)
        rename_nv_jost(font)
        font.save(OUTPUT_DIR / output)
        font.close()


if __name__ == '__main__':
    main()
