#!/usr/bin/env python3
"""Create Georgia-family aliases of Literata; tighten only the regular face slightly.

Requires fontTools (development-time only). The KoboRoot packager does not run
this script: the generated TTFs are checked in under patch/fonts/literata_as_georgia.
"""
from pathlib import Path

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / 'patch/fonts'
OUTPUT_DIR = SOURCE_DIR / 'literata_as_georgia'
LETTER_SPACING_REDUCTION = 10  # font units; Literata UPM is 1000

FACES = (
    ('Literata-Regular.ttf', 'georgia.ttf', True),
    ('Literata-Bold.ttf', 'georgiab.ttf', False),
    ('Literata-Italic.ttf', 'georgiai.ttf', False),
    ('Literata-BoldItalic.ttf', 'georgiaz.ttf', False),
)


def set_name(font, name_id, value):
    name_table = font['name']
    records = [record for record in name_table.names if record.nameID == name_id]
    for record in records:
        name_table.setName(value, name_id, record.platformID,
                           record.platEncID, record.langID)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for source, output, tighten in FACES:
        font = TTFont(SOURCE_DIR / source)
        units_per_em = font['head'].unitsPerEm
        if units_per_em != 1000:
            raise ValueError(f'{source}: expected 1000 UPM, found {units_per_em}')

        for name_id in (1, 3, 4, 6):
            for record in list(font['name'].names):
                if record.nameID == name_id and 'Literata' in record.toUnicode():
                    set_name(font, name_id, record.toUnicode().replace('Literata', 'Georgia'))

        if tighten:
            for glyph_name, (advance, left_bearing) in list(font['hmtx'].metrics.items()):
                if advance > 0:
                    font['hmtx'].metrics[glyph_name] = (
                        max(1, advance - LETTER_SPACING_REDUCTION), left_bearing)
            font['hhea'].advanceWidthMax = max(
                advance for advance, _ in font['hmtx'].metrics.values())
            font['OS/2'].xAvgCharWidth = max(
                0, font['OS/2'].xAvgCharWidth - LETTER_SPACING_REDUCTION)

        font.save(OUTPUT_DIR / output)
        font.close()


if __name__ == '__main__':
    main()
