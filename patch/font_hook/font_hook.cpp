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

static void file_log(const char *format, ...) {
    const int fd = open(kLogPath, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd < 0) {
        nh_log("cannot open debug log %s: %s", kLogPath, strerror(errno));
        return;
    }

    char line[1024];
    const time_t now = time(nullptr);
    struct tm tm_now;
    char timestamp[32] = "unknown-time";
    if (localtime_r(&now, &tm_now))
        strftime(timestamp, sizeof(timestamp), "%Y-%m-%d %H:%M:%S", &tm_now);

    int used = snprintf(line, sizeof(line), "%s ", timestamp);
    if (used < 0 || static_cast<size_t>(used) >= sizeof(line)) {
        close(fd);
        return;
    }

    va_list args;
    va_start(args, format);
    const int message_len = vsnprintf(line + used, sizeof(line) - used - 1, format, args);
    va_end(args);
    if (message_len >= 0) {
        size_t len = static_cast<size_t>(used) + static_cast<size_t>(message_len);
        if (len >= sizeof(line) - 1)
            len = sizeof(line) - 2;
        line[len++] = '\n';
        size_t written = 0;
        while (written < len) {
            const ssize_t result = write(fd, line + written, len - written);
            if (result < 0 && errno == EINTR)
                continue;
            if (result <= 0)
                break;
            written += static_cast<size_t>(result);
        }
    }
    close(fd);
}

static int register_custom_georgia() {
    file_log("plugin init entered; pid=%ld", static_cast<long>(getpid()));
    nh_log("ru-georgia debug init entered; file log: %s", kLogPath);

    if (!QCoreApplication::instance()) {
        file_log("Qt application is not ready; registration skipped");
        nh_log("Qt application is not ready; skipping Georgia font registration");
        return 0;
    }
    file_log("Qt application instance=%p", static_cast<void *>(QCoreApplication::instance()));

    int registered = 0;
    const unsigned font_count = sizeof(kFontPaths) / sizeof(kFontPaths[0]);
    for (unsigned i = 0; i < font_count; ++i) {
        const QString path = QString::fromUtf8(kFontPaths[i]);
        const QFileInfo info(path);
        if (!info.exists() || !info.isFile() || !info.isReadable()) {
            file_log("font unavailable: path=%s exists=%d file=%d readable=%d",
                     kFontPaths[i], info.exists(), info.isFile(), info.isReadable());
            nh_log("custom font is missing or unreadable: %s", kFontPaths[i]);
            continue;
        }

        file_log("trying font: path=%s size=%lld", kFontPaths[i],
                 static_cast<long long>(info.size()));
        const int id = QFontDatabase::addApplicationFont(path);
        if (id < 0) {
            file_log("Qt registration failed: path=%s id=%d", kFontPaths[i], id);
            nh_log("Qt could not register custom Georgia file: %s", kFontPaths[i]);
            continue;
        }

        const QStringList families = QFontDatabase::applicationFontFamilies(id);
        for (int family_index = 0; family_index < families.size(); ++family_index) {
            const QByteArray family_utf8 = families.at(family_index).toUtf8();
            file_log("registered: path=%s id=%d family[%d]=%s", kFontPaths[i], id,
                     family_index, family_utf8.constData());
        }
        if (families.isEmpty())
            file_log("registered: path=%s id=%d but Qt returned no family", kFontPaths[i], id);
        ++registered;
    }

    file_log("registration finished: %d/%u files", registered, font_count);
    nh_log("custom application-font registration finished: %d/%u files", registered, font_count);
    return 0;
}

static struct nh_info font_hook_info = {
    .name = "ru-font-runtime",
    .desc = "Debug build: logs registration of eight user fonts to /mnt/onboard/ru-font-hook.log",
    .uninstall_flag = "/mnt/onboard/.kobo/disable_ru_georgia_hook",
    .uninstall_xflag = nullptr,
    .failsafe_delay = 15,
};

static struct nh_hook font_hook_hooks[] = {{0}};
static struct nh_dlsym font_hook_dlsym[] = {{0}};

NickelHook(
    .init = &register_custom_georgia,
    .info = &font_hook_info,
    .hook = font_hook_hooks,
    .dlsym = font_hook_dlsym,
)
