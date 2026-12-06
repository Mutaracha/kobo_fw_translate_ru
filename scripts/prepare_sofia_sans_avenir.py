#!/usr/bin/env python3
"""Process Sofia Sans as Avenir Next aliases for Kobo.

Only the non-kepub kobo-font-fix operations are used: no line-height adjustment,
kerning conversion, or outline simplification. No glyph-specific edits are made.
"""
from pathlib import Path
import os
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = ROOT / 'patch/fonts'
OUTPUT_DIR = FONT_DIR / 'sofia_sans_as_avenir'
STAGING_DIR = OUTPUT_DIR / '.work'
KOBOfix = Path(os.environ.get('KOBO_FONT_FIX', ROOT.parent / 'kobo-font-fix' / 'kobofix.py'))
FACES = (
    ('SofiaSans-Regular.ttf', 'Avenir_Next-Regular.ttf', 'Avenir.ttf'),
    ('SofiaSans-Bold.ttf', 'Avenir_Next-Bold.ttf', 'Avenir-Bold.ttf'),
    ('SofiaSans-Italic.ttf', 'Avenir_Next-Italic.ttf', 'Avenir-Italic.ttf'),
    ('SofiaSans-BoldItalic.ttf', 'Avenir_Next-BoldItalic.ttf', 'Avenir-BoldItalic.ttf'),
)


def main():
    if not KOBOfix.is_file():
        raise FileNotFoundError(f'Expected upstream kobo-font-fix at {KOBOfix}')
    if STAGING_DIR.exists():
        shutil.rmtree(STAGING_DIR)
    STAGING_DIR.mkdir(parents=True)
    staged = []
    for source_name, processed_name, _ in FACES:
        source = FONT_DIR / source_name
        if not source.is_file():
            raise FileNotFoundError(source)
        staged_path = STAGING_DIR / source_name
        shutil.copyfile(source, staged_path)
        staged.append(staged_path)

    subprocess.run([
        sys.executable, str(KOBOfix), *(str(p) for p in staged),
        '--prefix', '', '--line-percent', '0', '--kern', 'skip',
        '--outline', 'skip', '--name', 'Avenir Next',
    ], check=True)

    for (_, processed_name, output_name) in FACES:
        processed = STAGING_DIR / processed_name
        if not processed.is_file():
            raise FileNotFoundError(f'kobo-font-fix did not create {processed}')
        shutil.copyfile(processed, OUTPUT_DIR / output_name)
    shutil.rmtree(STAGING_DIR)


if __name__ == '__main__':
    main()
