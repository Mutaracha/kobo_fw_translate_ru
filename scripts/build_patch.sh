#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 ]]; then
    echo "Usage: $0 path/to/trans_ru.qm output/KoboRoot.tgz" >&2
    exit 2
fi
repo=$(cd "$(dirname "$0")/.." && pwd)
font_hook=${FONT_HOOK_LIB:-"$repo/patch/font_hook/librugeorgia.so"}
exec python3 "$repo/scripts/build_patch.py" "$1" "$2" --font-hook "$font_hook"
