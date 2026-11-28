#!/bin/sh
# Updates only CurrentLocale and ExtraLocales in the ApplicationPreferences section.
# Runs on Kobo as root and is included in the KoboRoot.tgz installation package.
set -eu

CONFIG='/mnt/onboard/.kobo/Kobo/Kobo eReader.conf'
BACKUP="${CONFIG}.bak"
RULE='/etc/udev/rules.d/set_locale.rules'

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
        if (!have_current) print "CurrentLocale=ru_RU"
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
    if (!have_current) print "CurrentLocale=ru_RU"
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

# Create a backup once, preserving the original file's permissions and attributes.
if [ ! -e "$BACKUP" ]; then
    cp -p "$CONFIG" "$BACKUP" || {
        log 'ОШИБКА: не удалось создать резервную копию; исходный файл не изменён'
        exit 1
    }
fi
if ! cp -p "$CONFIG" "$TMP" || ! cat "$TMP_OUT" > "$TMP" || ! mv -f "$TMP" "$CONFIG"; then
    log 'ОШИБКА: не удалось заменить конфигурацию; резервная копия сохранена'
    exit 1
fi

log 'Локаль обновлена: CurrentLocale=ru_RU, ExtraLocales=ru_RU'
# This is a one-shot operation: remove the udev rule and script after success.
rm -f "$RULE" "$0"
