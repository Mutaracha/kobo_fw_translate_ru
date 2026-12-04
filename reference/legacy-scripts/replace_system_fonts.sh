#!/bin/sh
# Replace Kobo's system fonts reversibly. Invoked as root by the KoboRoot installer.
set -eu

FONT_DIR=${FONT_DIR:-/usr/local/Trolltech/QtEmbedded-4.6.2-arm/lib/fonts}
USER_FONT_DIR=${USER_FONT_DIR:-/mnt/onboard/.kobo/fonts}
REPLACEMENT_DIR=${REPLACEMENT_DIR:-$USER_FONT_DIR/replacement}
BACKUP_DIR="$USER_FONT_DIR/original"
MANIFEST="$USER_FONT_DIR/system-fonts.manifest"
LOG="$USER_FONT_DIR/system-font-replacement.log"
NAMES='Avenir.ttf Avenir-Bold.ttf Avenir-Italic.ttf Avenir-BoldItalic.ttf georgia.ttf georgiab.ttf georgiai.ttf georgiaz.ttf'

log() { printf '%s | %s\n' "$(date '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo unknown-time)" "$*" >> "$LOG"; }
fail() { log "ERROR: $*"; exit 1; }

[ "$(id -u)" = 0 ] || fail 'must run as root'
[ -d "$FONT_DIR" ] && [ -w "$FONT_DIR" ] || fail "system font directory unavailable or not writable: $FONT_DIR"
[ -d "$USER_FONT_DIR" ] && [ -w "$USER_FONT_DIR" ] || fail 'persistent font directory unavailable or not writable'
[ -r "$MANIFEST" ] || fail "manifest missing: $MANIFEST"
mkdir -p "$BACKUP_DIR" || fail "cannot create original-font backup directory: $BACKUP_DIR"

# Validate every source and destination before modifying any system file.
NEED_REPAIR=''
for name in $NAMES; do
    [ -r "$REPLACEMENT_DIR/$name" ] || fail "replacement font missing: $REPLACEMENT_DIR/$name"
    [ -f "$FONT_DIR/$name" ] || fail "system font missing: $FONT_DIR/$name"
    expected=$(awk -v n="$name" '$1 == n { print $2; found++ } END { if (found != 1) exit 1 }' "$MANIFEST") || \
        fail "manifest entry missing or duplicated for $name"
    actual=$(sha256sum "$REPLACEMENT_DIR/$name" 2>/dev/null | awk '{print $1}') || fail "cannot hash replacement $name"
    [ "$actual" = "$expected" ] || fail "replacement checksum mismatch for $name"
    current=$(sha256sum "$FONT_DIR/$name" 2>/dev/null | awk '{print $1}') || fail "cannot hash system font $name"
    [ "$current" = "$expected" ] || NEED_REPAIR="$NEED_REPAIR $name"
done

[ -n "$NEED_REPAIR" ] || exit 0

# Preserve the exact on-device originals once, then stage all replacements beside
# their targets so mv is atomic on the system filesystem.
for name in $NEED_REPAIR; do
    if [ ! -f "$BACKUP_DIR/$name" ]; then
        cp -p "$FONT_DIR/$name" "$BACKUP_DIR/$name" || fail "cannot back up original $name"
    fi
    cp -p "$REPLACEMENT_DIR/$name" "$FONT_DIR/.${name}.ru-font-new" || fail "cannot stage replacement $name"
done

# If any rename fails, restore every original already backed up.
for name in $NEED_REPAIR; do
    if ! mv -f "$FONT_DIR/.${name}.ru-font-new" "$FONT_DIR/$name"; then
        for restore in $NEED_REPAIR; do
            [ -f "$BACKUP_DIR/$restore" ] && cp -p "$BACKUP_DIR/$restore" "$FONT_DIR/$restore" || :
            rm -f "$FONT_DIR/.${restore}.ru-font-new"
        done
        fail "cannot activate replacement $name; originals restored where possible"
    fi
done
