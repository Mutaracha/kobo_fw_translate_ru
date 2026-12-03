#!/usr/bin/env python3
"""Create Avenir Next family aliases from the supplied Jost faces.

Requires fontTools for development-time font preparation only. The regular
KoboRoot packager uses the checked-in outputs under patch/fonts/jost_as_avenir.
"""
from pathlib import Path

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / 'patch/fonts'
OUTPUT_DIR = SOURCE_DIR / 'jost_as_avenir'
FACES = (
    ('Jost-Regular.ttf', 'Avenir.ttf'),
    ('Jost-Bold.ttf', 'Avenir-Bold.ttf'),
    ('Jost-Italic.ttf', 'Avenir-Italic.ttf'),
    ('Jost-BoldItalic.ttf', 'Avenir-BoldItalic.ttf'),
)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for source, output in FACES:
        font = TTFont(SOURCE_DIR / source)
        for record in list(font['name'].names):
            if record.nameID not in (1, 3, 4, 6):
                continue
            old_name = record.toUnicode()
            if 'Jost' not in old_name:
                continue
            family = 'Avenir Next' if record.nameID in (1, 4) else 'AvenirNext'
            font['name'].setName(old_name.replace('Jost', family), record.nameID,
                                 record.platformID, record.platEncID, record.langID)
        font.save(OUTPUT_DIR / output)
        font.close()


if __name__ == '__main__':
    main()
