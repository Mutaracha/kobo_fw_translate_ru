#!/bin/sh
# Обновляет только CurrentLocale и ExtraLocales в секции ApplicationPreferences.
# Запускать на Kobo от root. Скрипт не входит в KoboRoot.tgz автоматически.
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

# Отрабатываем ровно одну секцию, удаляем повторные ключи внутри неё,
# обновляем существующие и добавляем отсутствующие до следующего заголовка.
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

# Создаём резервную копию один раз; права и атрибуты исходника сохраняются.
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
# Одноразовый запуск: убираем правило и скрипт после успешного изменения.
rm -f "$RULE" "$0"
