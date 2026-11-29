#!/bin/sh
# Updates CurrentLocale and ExtraLocales and removes fonts without Cyrillic support.
# Runs automatically as root through udev when the KoboRoot.tgz patch is installed.
set -eu

CONFIG='/mnt/onboard/.kobo/Kobo/Kobo eReader.conf'
RULE='/etc/udev/rules.d/set_locale.rules'
FONT_DIR='/usr/local/Qt-5.2.1-arm/lib/fonts'

log() {
    if command -v logger >/dev/null 2>&1; then
        logger -t set_locale "$1"
    else
        echo "set_locale: $1" >&2
    fi
}

if [ "$(id -u)" -ne 0 ]; then
    log 'ОШИБКА: скрипт должен запускаться от root'
    exit 1
fi
if [ ! -f "$CONFIG" ] || [ ! -r "$CONFIG" ] || [ ! -w "$CONFIG" ]; then
    log "ОШИБКА: конфигурационный файл отсутствует или недоступен для чтения/записи: $CONFIG"
    exit 1
fi

DIR=${CONFIG%/*}
TMP=$(mktemp "$DIR/.Kobo-eReader.conf.XXXXXX") || {
    log 'ОШИБКА: не удалось создать временный файл'
    exit 1
}
TMP_OUT="${TMP}.out"
cleanup() { rm -f "$TMP" "$TMP_OUT"; }
trap cleanup EXIT HUP INT TERM

# Process exactly one target section, remove duplicate keys within it,
# update existing values, and add missing keys before the next section header.
if ! awk '
function flush_missing() {
    if (in_target) {
        if (!have_current) print "CurrentLocale=ru"
        if (!have_extra) print "ExtraLocales=ru_RU"
    }
}
/^\[[^]]+\][[:space:]]*$/ {
    flush_missing()
    in_target = ($0 == "[ApplicationPreferences]")
    if (in_target) { sections++; have_current = 0; have_extra = 0 }
    print
    next
}
in_target && /^CurrentLocale=/ {
    if (!have_current) print "CurrentLocale=ru"
    have_current = 1
    next
}
in_target && /^ExtraLocales=/ {
    if (!have_extra) print "ExtraLocales=ru_RU"
    have_extra = 1
    next
}
{ print }
END {
    flush_missing()
    if (sections != 1) exit 2
}
' "$CONFIG" > "$TMP_OUT"; then
    log 'ОШИБКА: должна существовать ровно одна секция [ApplicationPreferences]; исходный файл не изменён'
    exit 1
fi

# Replace the config atomically while preserving its permissions and attributes.
if ! cp -p "$CONFIG" "$TMP" || ! cat "$TMP_OUT" > "$TMP" || ! mv -f "$TMP" "$CONFIG"; then
    log 'ОШИБКА: не удалось заменить конфигурацию; исходный файл сохранён'
    exit 1
fi

# Remove the legacy KBJ font family, which does not provide Cyrillic glyphs.
rm -f "$FONT_DIR"/KBJ*
log 'Локаль обновлена: CurrentLocale=ru, ExtraLocales=ru_RU; шрифты KBJ удалены'
# This is a one-shot operation: remove the udev rule and script after success.
rm -f "$RULE" "$0"
