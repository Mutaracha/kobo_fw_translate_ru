#!/bin/sh
# Set Kobo's Russian locale with a backup and automatic rollback on failure.
# udev runs this one-shot installer as root when the KoboRoot.tgz patch is applied.
set -u

CONFIG='/mnt/onboard/.kobo/Kobo/Kobo eReader.conf'
CONFIG_DIR=${CONFIG%/*}
BACKUP="${CONFIG}.bak"
BACKUP_TMP="${BACKUP}.tmp.$$"
RULE='/etc/udev/rules.d/set_locale.rules'
ONBOARD_SCRIPT='/mnt/onboard/.kobo/set_locale.sh'
FONT_STAGE_DIR='/root/fonts'
FONT_SOURCE_DIR='/root/fonts/replacement'
USER_FONT_DIR='/mnt/onboard/.kobo/fonts'
FONT_ERROR_LOG='/mnt/onboard/ru-font-hook.log'
VIEW_DIAGNOSTIC_LOG='/mnt/onboard/.kobo/ru-font-view.log'
LOG='/mnt/onboard/set_locale.log'
FONT_NAMES='Avenir.ttf Avenir-Bold.ttf Avenir-Italic.ttf Avenir-BoldItalic.ttf georgia.ttf georgiab.ttf georgiai.ttf georgiaz.ttf'
FONT_UNINSTALL_MARKER='UNINSTALL'
FONT_DOC='doc'
FONT_MANIFEST='system-fonts.manifest'
FONT_REPLACER='/root/replace_system_fonts.sh'
FONT_HELPER='replace_system_fonts.sh'

TMP=''
TMP_OUT=''
RESTORE_TMP=''
FONT_TMP_DIR=''
EVENTS=$(mktemp /tmp/set_locale.events.XXXXXX 2>/dev/null) || EVENTS='/dev/null'
BACKUP_READY=0
FAIL_HANDLED=0
STAGE='initialization'

record() {
    printf '%s | %s\n' "$(date '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo 'time unavailable')" "$1" >> "$EVENTS" 2>/dev/null || :
}

cleanup_temps() {
    [ -z "$TMP" ] || rm -f "$TMP"
    [ -z "$TMP_OUT" ] || rm -f "$TMP_OUT"
    [ -z "$BACKUP_TMP" ] || rm -f "$BACKUP_TMP"
    [ -z "$RESTORE_TMP" ] || rm -f "$RESTORE_TMP"
    [ -z "$FONT_TMP_DIR" ] || rm -rf "$FONT_TMP_DIR"
    [ "$EVENTS" = '/dev/null' ] || rm -f "$EVENTS"
}

write_failure_log() {
    reason=$1
    if [ -d /mnt/onboard ] && [ -w /mnt/onboard ]; then
        {
            cat "$EVENTS" 2>/dev/null || :
            printf '%s | ERROR at stage "%s": %s\n' \
                "$(date '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo 'time unavailable')" \
                "$STAGE" "$reason"
        } >> "$LOG" 2>/dev/null || echo "set_locale: unable to write failure log to $LOG" >&2
    else
        echo "set_locale: failed at stage '$STAGE': $reason; /mnt/onboard is unavailable for logging" >&2
    fi
}

restore_config() {
    [ "$BACKUP_READY" -eq 1 ] || return 0
    STAGE='restore original configuration'
    RESTORE_TMP=$(mktemp "$CONFIG_DIR/.Kobo-eReader.restore.XXXXXX" 2>/dev/null) || {
        record 'ERROR: could not create a temporary file for configuration recovery.'
        return 1
    }
    if ! cp -p "$BACKUP" "$RESTORE_TMP"; then
        record 'ERROR: could not copy the configuration backup for recovery.'
        return 1
    fi
    if ! mv -f "$RESTORE_TMP" "$CONFIG"; then
        record 'ERROR: could not put the original configuration back in place.'
        return 1
    fi
    RESTORE_TMP=''
    record 'Original configuration was restored from the backup.'
    return 0
}

stage_font_payload() {
    mkdir -p "$FONT_TMP_DIR/replacement" || fail 'could not stage replacement-font directory.'
    for name in $FONT_NAMES; do
        if [ ! -f "$FONT_SOURCE_DIR/$name" ] || [ ! -r "$FONT_SOURCE_DIR/$name" ]; then
            fail "replacement font is missing or unreadable: $FONT_SOURCE_DIR/$name."
        fi
        if ! cp -p "$FONT_SOURCE_DIR/$name" "$FONT_TMP_DIR/replacement/$name"; then
            fail "could not stage replacement font: $name."
        fi
    done
    for name in "$FONT_UNINSTALL_MARKER" "$FONT_DOC" "$FONT_MANIFEST"; do
        if [ ! -f "$FONT_STAGE_DIR/$name" ] || [ ! -r "$FONT_STAGE_DIR/$name" ]; then
            fail "font payload is missing or unreadable: $FONT_STAGE_DIR/$name."
        fi
        if ! cp -p "$FONT_STAGE_DIR/$name" "$FONT_TMP_DIR/$name"; then
            fail "could not stage font payload: $name."
        fi
    done
    if ! cp -p "$FONT_REPLACER" "$FONT_TMP_DIR/$FONT_HELPER"; then
        fail "could not stage persistent system font repair script: $FONT_HELPER."
    fi
}

install_font_payload() {
    if ! mkdir -p "$USER_FONT_DIR/replacement"; then
        fail "could not create replacement-font directory: $USER_FONT_DIR/replacement."
    fi
    for name in $FONT_NAMES; do
        if ! mv -f "$FONT_TMP_DIR/replacement/$name" "$USER_FONT_DIR/replacement/$name"; then
            fail "could not install replacement font: $USER_FONT_DIR/replacement/$name."
        fi
    done
    for name in "$FONT_UNINSTALL_MARKER" "$FONT_DOC" "$FONT_MANIFEST"; do
        if ! mv -f "$FONT_TMP_DIR/$name" "$USER_FONT_DIR/$name"; then
            fail "could not install persistent font payload: $USER_FONT_DIR/$name."
        fi
    done
    if ! mv -f "$FONT_TMP_DIR/$FONT_HELPER" "$USER_FONT_DIR/$FONT_HELPER"; then
        fail "could not install persistent system font repair script: $USER_FONT_DIR/$FONT_HELPER."
    fi
}

remove_staged_font_payload() {
    for name in $FONT_NAMES; do
        if ! rm -f "$FONT_SOURCE_DIR/$name"; then
            fail "could not remove staged replacement font: $FONT_SOURCE_DIR/$name."
        fi
    done
    for name in "$FONT_UNINSTALL_MARKER" "$FONT_DOC" "$FONT_MANIFEST"; do
        if ! rm -f "$FONT_STAGE_DIR/$name"; then
            fail "could not remove staged font payload: $FONT_STAGE_DIR/$name."
        fi
    done
    rmdir "$FONT_SOURCE_DIR"
    rm -f "$FONT_REPLACER"
}

fail() {
    reason=$1
    [ "$FAIL_HANDLED" -eq 1 ] && exit 1
    FAIL_HANDLED=1
    failed_stage=$STAGE
    record "Failure reason: $reason"
    if [ "$BACKUP_READY" -eq 1 ]; then
        if ! restore_config; then
            record "Recovery failed; the backup remains at $BACKUP."
        fi
    fi
    STAGE=$failed_stage
    write_failure_log "$reason"
    cleanup_temps
    exit 1
}

handle_exit() {
    status=$1
    if [ "$status" -ne 0 ] && [ "$FAIL_HANDLED" -eq 0 ]; then
        fail "unexpected command or signal exit (status $status)"
    fi
    cleanup_temps
}

trap 'handle_exit $?' EXIT
trap 'fail "received HUP signal"' HUP
trap 'fail "received INT signal"' INT
trap 'fail "received TERM signal"' TERM

record 'Installer started.'
STAGE='check execution permissions'
if ! uid=$(id -u 2>/dev/null); then
    fail 'could not determine the effective user ID.'
fi
if [ "$uid" != 0 ]; then
    fail 'installer is not running as root; udev should invoke it with system privileges.'
fi

STAGE='check mounted storage and configuration file'
if [ ! -d /mnt/onboard ] || [ ! -w /mnt/onboard ]; then
    fail 'onboard storage is not mounted or is not writable.'
fi
if [ ! -f "$CONFIG" ] || [ ! -r "$CONFIG" ] || [ ! -w "$CONFIG" ]; then
    fail "configuration file is missing or is not readable/writable: $CONFIG."
fi

STAGE='create configuration backup'
if ! cp -p "$CONFIG" "$BACKUP_TMP"; then
    fail "could not create temporary backup $BACKUP_TMP."
fi
if ! mv -f "$BACKUP_TMP" "$BACKUP"; then
    fail "could not install configuration backup at $BACKUP."
fi
BACKUP_TMP=''
BACKUP_READY=1
record "Configuration backup created at $BACKUP."

STAGE='create temporary configuration files'
TMP=$(mktemp "$CONFIG_DIR/.Kobo-eReader.conf.XXXXXX" 2>/dev/null) || \
    fail "could not create a temporary file in $CONFIG_DIR."
TMP_OUT="${TMP}.out"

STAGE='update ApplicationPreferences'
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
    fail 'could not parse the configuration or found a missing/duplicate [ApplicationPreferences] section.'
fi

STAGE='preserve configuration file attributes'
if ! cp -p "$CONFIG" "$TMP"; then
    fail 'could not copy the original configuration attributes to the temporary file.'
fi
if ! cat "$TMP_OUT" > "$TMP"; then
    fail 'could not write the updated configuration to the temporary file.'
fi

STAGE='prepare persistent user-font directory'
if [ ! -d "$FONT_STAGE_DIR" ]; then
    fail "font payload directory is missing: $FONT_STAGE_DIR."
fi
if ! mkdir -p "$USER_FONT_DIR"; then
    fail "could not create persistent user-font directory: $USER_FONT_DIR."
fi
FONT_TMP_DIR=$(mktemp -d "$USER_FONT_DIR/.locale-fonts.XXXXXX" 2>/dev/null) || \
    fail "could not create a temporary directory in $USER_FONT_DIR."
stage_font_payload

STAGE='install fonts and uninstall marker in persistent user storage'
install_font_payload
rmdir "$FONT_TMP_DIR/replacement" || fail "could not remove temporary replacement-font directory: $FONT_TMP_DIR/replacement."
rmdir "$FONT_TMP_DIR" || fail "could not remove temporary font directory: $FONT_TMP_DIR."
FONT_TMP_DIR=''
record "Installed replacement fonts under $USER_FONT_DIR/replacement."

# Clear stale logs from prior diagnostic builds before installing the library.
rm -f "$FONT_ERROR_LOG" /mnt/onboard/.kobo/ru-usb-events.log "$VIEW_DIAGNOSTIC_LOG" "$USER_FONT_DIR/system-font-replacement.log" 2>/dev/null || :

STAGE='install updated configuration'
if ! mv -f "$TMP" "$CONFIG"; then
    fail 'could not atomically replace the configuration file.'
fi
TMP=''
record 'Updated CurrentLocale=ru and ExtraLocales=ru_RU.'

STAGE='remove one-shot udev rule'
if [ -e "$RULE" ] && ! rm -f "$RULE"; then
    fail "could not remove the one-shot udev rule: $RULE."
fi
STAGE='remove installer copy from onboard storage'
if [ -e "$ONBOARD_SCRIPT" ] && ! rm -f "$ONBOARD_SCRIPT"; then
    fail "could not remove the installer copy from onboard storage: $ONBOARD_SCRIPT."
fi
STAGE='remove one-shot installer'
if [ -e "$0" ] && ! rm -f "$0"; then
    fail "could not remove the one-shot installer: $0."
fi

STAGE='remove configuration backup after successful installation'
if ! rm -f "$BACKUP"; then
    fail "installation completed but could not remove the backup: $BACKUP."
fi
BACKUP_READY=0

STAGE='replace system fonts with verified payload'
if [ ! -x "$FONT_REPLACER" ]; then
    fail "system font replacement script is missing or not executable: $FONT_REPLACER."
fi
if ! /bin/sh "$USER_FONT_DIR/$FONT_HELPER"; then
    fail 'system font replacement failed; inspect the system-font-replacement.log in .kobo/fonts.'
fi

STAGE='remove temporary font payload from system root'
remove_staged_font_payload
if ! rmdir "$FONT_STAGE_DIR"; then
    fail "could not remove temporary font payload directory: $FONT_STAGE_DIR."
fi

cleanup_temps
exit 0
