#!/usr/bin/env python3
"""Build KoboRoot.tgz using only Python's standard library (Windows/Linux/macOS)."""
import argparse
import gzip
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parent.parent
FONT_FILES = (
    ('sofia_sans_as_avenir/Avenir.ttf', 'Avenir.ttf'),
    ('sofia_sans_as_avenir/Avenir-Bold.ttf', 'Avenir-Bold.ttf'),
    ('sofia_sans_as_avenir/Avenir-Italic.ttf', 'Avenir-Italic.ttf'),
    ('sofia_sans_as_avenir/Avenir-BoldItalic.ttf', 'Avenir-BoldItalic.ttf'),
    ('literata_as_georgia/georgia.ttf', 'georgia.ttf'),
    ('literata_as_georgia/georgiab.ttf', 'georgiab.ttf'),
    ('literata_as_georgia/georgiai.ttf', 'georgiai.ttf'),
    ('literata_as_georgia/georgiaz.ttf', 'georgiaz.ttf'),
)
STAGED_FONTS = 'root/fonts'


def build(qm, output, font_hook):
    qm = Path(qm)
    font_hook = Path(font_hook)
    if not qm.is_file():
        raise FileNotFoundError(qm)
    if not font_hook.is_file():
        raise FileNotFoundError(f'Prebuilt NickelHook plugin is missing: {font_hook}; restore the tracked binary or build it with scripts/build_font_hook.sh')
    files = [(qm, 'usr/local/Kobo/translations/trans_ru.qm'),
             (font_hook, 'usr/local/Kobo/imageformats/librufont.so'),
             (ROOT / 'patch/hyphenDicts/hyph_ru.dic', 'usr/local/Kobo/hyphenDicts/hyph_ru.dic')]
    files += [(ROOT / 'patch/fonts' / source, f'{STAGED_FONTS}/replacement/{destination}')
              for source, destination in FONT_FILES]
    files.append((ROOT / 'patch/fonts/UNINSTALL', f'{STAGED_FONTS}/UNINSTALL'))
    files.append((ROOT / 'patch/fonts/doc', f'{STAGED_FONTS}/doc'))
    files.append((ROOT / 'patch/fonts/system-fonts.manifest', f'{STAGED_FONTS}/system-fonts.manifest'))
    files += [
        (ROOT / 'reference/legacy-scripts/set_locale.sh', 'root/set_locale.sh'),
        (ROOT / 'reference/legacy-scripts/replace_system_fonts.sh', 'root/replace_system_fonts.sh'),
        (ROOT / 'reference/legacy-scripts/set_locale.rules', 'etc/udev/rules.d/set_locale.rules'),
    ]
    for path, _ in files:
        if not path.is_file():
            raise FileNotFoundError(path)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode='w', format=tarfile.USTAR_FORMAT) as archive:
            for path, name in files:
                info = tarfile.TarInfo('./' + name)
                info.size = path.stat().st_size
                info.mode = 0o755 if name in ('root/set_locale.sh', 'root/replace_system_fonts.sh', 'etc/udev/rules.d/set_locale.rules') else 0o644
                info.uid = info.gid = 0
                info.uname = info.gname = ''
                info.mtime = 0
                with path.open('rb') as data:
                    archive.addfile(info, data)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('qm', help='Russian trans_ru.qm file')
    parser.add_argument('output', help='destination KoboRoot.tgz')
    parser.add_argument('--font-hook', default=ROOT / 'patch/font_hook/librufont.so',
                        help='compiled NickelHook plugin (build with scripts/build_font_hook.sh)')
    args = parser.parse_args()
    print(f'Created {build(args.qm, args.output, args.font_hook)}')


if __name__ == '__main__':
    main()
