#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 ]]; then
    echo "Usage: $0 path/to/trans_ru.qm output/KoboRoot.tgz" >&2
    exit 2
fi
repo=$(cd "$(dirname "$0")/.." && pwd)
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT

qm=usr/local/Kobo/translations/trans_ru.qm
hyph=usr/local/Kobo/hyphenDicts/hyph_ru.dic
fonts=usr/local/Trolltech/QtEmbedded-4.6.2-arm/lib/fonts
install -Dm644 "$1" "$stage/$qm"
install -Dm644 "$repo/patch/hyphenDicts/hyph_ru.dic" "$stage/$hyph"
mkdir -p "$stage/$fonts"
install -m644 "$repo"/patch/fonts/{Avenir,Avenir-Bold,Avenir-Italic,Avenir-BoldItalic,georgia,georgiab,georgiai,georgiaz}.ttf "$stage/$fonts/"
install -Dm755 "$repo/reference/legacy-scripts/set_locale.sh" "$stage/root/set_locale.sh"
install -Dm644 "$repo/reference/legacy-scripts/set_locale.rules" "$stage/etc/udev/rules.d/set_locale.rules"

# Package the translation payload and one-shot locale hook; omit empty parent directories.
(cd "$stage" && tar --owner=0 --group=0 --mtime=@0 -czf - "./$qm" "./$hyph" "./$fonts/"*.ttf ./root/set_locale.sh ./etc/udev/rules.d/set_locale.rules) > "$2"
