#!/usr/bin/env bash
set -euo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd)
plugin_dir="$repo/patch/font_hook"
image=${NICKELTC_IMAGE:-ghcr.io/pgaskin/nickeltc:1}

if ! command -v docker >/dev/null 2>&1; then
    echo "Docker is required to cross-compile the NickelHook plugin (NickelTC image: $image)." >&2
    exit 1
fi

docker run --rm \
    --volume "$repo:/work" \
    --workdir /work/patch/font_hook \
    --entrypoint make \
    "$image" clean all

test -s "$plugin_dir/librugeorgia.so"
echo "Built $plugin_dir/librugeorgia.so"
