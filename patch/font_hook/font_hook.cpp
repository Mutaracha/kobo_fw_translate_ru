#include <QCoreApplication>
#include <QFontDatabase>
#include <QFileInfo>
#include <QString>
#include <QStringList>

#include <cerrno>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#include "NickelHook/NickelHook.h"

static const char *const kLogPath = "/mnt/onboard/ru-font-hook.log";
static const char *const kFontPaths[] = {
    "/mnt/onboard/.kobo/fonts/Avenir.ttf",
    "/mnt/onboard/.kobo/fonts/Avenir-Bold.ttf",
    "/mnt/onboard/.kobo/fonts/Avenir-Italic.ttf",
    "/mnt/onboard/.kobo/fonts/Avenir-BoldItalic.ttf",
    "/mnt/onboard/.kobo/fonts/georgia.ttf",
    "/mnt/onboard/.kobo/fonts/georgiab.ttf",
    "/mnt/onboard/.kobo/fonts/georgiai.ttf",
    "/mnt/onboard/.kobo/fonts/georgiaz.ttf",
};

static const unsigned kFontCount = sizeof(kFontPaths) / sizeof(kFontPaths[0]);

static char g_log_buffer[16384];
static size_t g_log_used = 0;

static void file_log(const char *format, ...) {
    if (g_log_used >= sizeof(g_log_buffer) - 2)
        return;

    const time_t now = time(nullptr);
    struct tm tm_now;
    char timestamp[32] = "unknown-time";
    if (localtime_r(&now, &tm_now))
        strftime(timestamp, sizeof(timestamp), "%Y-%m-%d %H:%M:%S", &tm_now);

    const int prefix = snprintf(g_log_buffer + g_log_used,
                                sizeof(g_log_buffer) - g_log_used,
                                "%s ", timestamp);
    if (prefix < 0 || static_cast<size_t>(prefix) >= sizeof(g_log_buffer) - g_log_used)
        return;
    g_log_used += static_cast<size_t>(prefix);

    va_list args;
    va_start(args, format);
    const int message_len = vsnprintf(g_log_buffer + g_log_used,
                                      sizeof(g_log_buffer) - g_log_used - 1,
                                      format, args);
    va_end(args);
    if (message_len < 0)
        return;

    size_t len = static_cast<size_t>(message_len);
    if (len >= sizeof(g_log_buffer) - g_log_used - 1)
        len = sizeof(g_log_buffer) - g_log_used - 2;
    g_log_used += len;
    g_log_buffer[g_log_used++] = '\n';
    g_log_buffer[g_log_used] = '\0';
}

static void write_error_log() {
    const int fd = open(kLogPath, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) {
        nh_log("cannot open error log %s: %s", kLogPath, strerror(errno));
        return;
    }

    size_t written = 0;
    while (written < g_log_used) {
        const ssize_t result = write(fd, g_log_buffer + written, g_log_used - written);
        if (result < 0 && errno == EINTR)
            continue;
        if (result <= 0) {
            nh_log("cannot finish writing error log %s: %s", kLogPath, strerror(errno));
            break;
        }
        written += static_cast<size_t>(result);
    }
    close(fd);
}

static bool register_font(const char *font_path) {
    const QString path = QString::fromUtf8(font_path);
    const QFileInfo info(path);
    if (!info.exists() || !info.isFile() || !info.isReadable()) {
        file_log("ERROR: font unavailable: path=%s exists=%d file=%d readable=%d",
                 font_path, info.exists(), info.isFile(), info.isReadable());
        nh_log("custom font is missing or unreadable: %s", font_path);
        return false;
    }

    file_log("trying font: path=%s size=%lld", font_path,
             static_cast<long long>(info.size()));
    const int id = QFontDatabase::addApplicationFont(path);
    if (id < 0) {
        file_log("ERROR: Qt registration failed: path=%s id=%d", font_path, id);
        nh_log("Qt could not register custom font file: %s", font_path);
        return false;
    }

    const QStringList families = QFontDatabase::applicationFontFamilies(id);
    for (int i = 0; i < families.size(); ++i) {
        const QByteArray family_utf8 = families.at(i).toUtf8();
        file_log("registered: path=%s id=%d family[%d]=%s", font_path, id,
                 i, family_utf8.constData());
    }
    if (families.isEmpty()) {
        file_log("ERROR: Qt returned no family: path=%s id=%d", font_path, id);
        nh_log("Qt returned no family for custom font: %s", font_path);
        QFontDatabase::removeApplicationFont(id);
        return false;
    }
    return true;
}

static void register_all_fonts() {
    g_log_used = 0;
    g_log_buffer[0] = '\0';
    unsigned registered = 0;
    for (unsigned i = 0; i < kFontCount; ++i)
        registered += register_font(kFontPaths[i]) ? 1u : 0u;

    file_log("registration finished: %u/%u files", registered, kFontCount);
    if (registered != kFontCount)
        write_error_log();
    nh_log("custom application-font registration finished: %u/%u files",
           registered, kFontCount);
}

static int register_custom_fonts() {
    file_log("plugin init entered; pid=%ld", static_cast<long>(getpid()));
    nh_log("ru-font init entered; error log path: %s", kLogPath);

    if (!QCoreApplication::instance()) {
        file_log("ERROR: Qt application is not ready; registration skipped");
        write_error_log();
        nh_log("Qt application is not ready; skipping font registration");
        return 0;
    }
    file_log("Qt application instance=%p", static_cast<void *>(QCoreApplication::instance()));
    register_all_fonts();
    return 0;
}

static bool uninstall_custom_fonts() {
    bool success = true;
    for (unsigned i = 0; i < kFontCount; ++i) {
        if (unlink(kFontPaths[i]) < 0 && errno != ENOENT) {
            nh_log("cannot remove user font %s during uninstall: %s",
                   kFontPaths[i], strerror(errno));
            success = false;
        }
    }
    if (unlink("/mnt/onboard/.kobo/fonts/doc") < 0 && errno != ENOENT) {
        nh_log("cannot remove font documentation during uninstall: %s", strerror(errno));
        success = false;
    }
    if (rmdir("/mnt/onboard/.kobo/fonts") < 0 && errno != ENOENT && errno != ENOTEMPTY) {
        nh_log("cannot remove empty user font directory: %s", strerror(errno));
        success = false;
    }
    return success;
}

static struct nh_info font_hook_info = {
    .name = "ru-font-runtime",
    .desc = "Registers Avenir and Literata glyphs under Georgia; logs failures only",
    .uninstall_flag = nullptr,
    .uninstall_xflag = "/mnt/onboard/.kobo/fonts/UNINSTALL",
    .failsafe_delay = 15,
};

static struct nh_hook font_hook_hooks[] = {{0}};
static struct nh_dlsym font_hook_dlsym[] = {{0}};

NickelHook(
    .init = &register_custom_fonts,
    .info = &font_hook_info,
    .hook = font_hook_hooks,
    .dlsym = font_hook_dlsym,
    .uninstall = &uninstall_custom_fonts,
)
