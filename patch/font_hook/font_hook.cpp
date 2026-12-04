#include <QCoreApplication>
#include <QFontDatabase>
#include <QFileInfo>
#include <QTimer>
#include <QWidget>
#include <QString>
#include <QStringList>

#include <cerrno>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include <fcntl.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include "NickelHook/NickelHook.h"

static const char *const kLogPath = "/mnt/onboard/ru-font-hook.log";
static const char *const kViewLogPath = "/mnt/onboard/.kobo/ru-font-view.log";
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
static int g_font_ids[8] = {-1, -1, -1, -1, -1, -1, -1, -1};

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

static bool register_font(const char *font_path, unsigned font_index) {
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
    g_font_ids[font_index] = id;
    return true;
}

static void register_all_fonts(bool refresh = false) {
    g_log_used = 0;
    g_log_buffer[0] = '\0';
    unsigned registered = 0;
    for (unsigned i = 0; i < kFontCount; ++i) {
        if (refresh && g_font_ids[i] >= 0) {
            if (!QFontDatabase::removeApplicationFont(g_font_ids[i]))
                nh_log("Qt could not remove prior application font id=%d path=%s",
                       g_font_ids[i], kFontPaths[i]);
            g_font_ids[i] = -1;
        }
        registered += register_font(kFontPaths[i], i) ? 1u : 0u;
    }

    file_log("registration finished: %u/%u files", registered, kFontCount);
    if (registered != kFontCount)
        write_error_log();
    nh_log("custom application-font registration finished: %u/%u files",
           registered, kFontCount);
}


typedef void *(*MainWindowControllerInstanceFn)();
typedef QWidget *(*MainWindowControllerCurrentViewFn)(void *);

static MainWindowControllerCurrentViewFn g_current_view = nullptr;
static void *g_main_window_controller = nullptr;
static QString g_last_view_name;

static void append_view_log(const char *message) {
    const int fd = open(kViewLogPath, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd < 0) {
        nh_log("cannot open view diagnostic log %s: %s", kViewLogPath, strerror(errno));
        return;
    }
    const time_t now = time(nullptr);
    struct tm tm_now;
    char timestamp[32] = "unknown-time";
    if (localtime_r(&now, &tm_now))
        strftime(timestamp, sizeof(timestamp), "%Y-%m-%d %H:%M:%S", &tm_now);
    char line[384];
    const int length = snprintf(line, sizeof(line), "%s %s\n", timestamp, message);
    if (length > 0 && static_cast<size_t>(length) < sizeof(line)) {
        size_t written = 0;
        while (written < static_cast<size_t>(length)) {
            const ssize_t result = write(fd, line + written, static_cast<size_t>(length) - written);
            if (result < 0 && errno == EINTR)
                continue;
            if (result <= 0)
                break;
            written += static_cast<size_t>(result);
        }
    }
    close(fd);
}

static unsigned registered_font_count() {
    unsigned count = 0;
    for (unsigned i = 0; i < kFontCount; ++i) {
        if (g_font_ids[i] >= 0 && !QFontDatabase::applicationFontFamilies(g_font_ids[i]).isEmpty())
            ++count;
    }
    return count;
}

static void inspect_view(const QString &view_name, bool may_repair) {
    char message[192];
    const unsigned before = registered_font_count();
    const QByteArray view_utf8 = view_name.toUtf8();
    snprintf(message, sizeof(message), "view=%s registered-font-ids=%u/%u",
             view_utf8.constData(), before, kFontCount);
    append_view_log(message);

    if (may_repair && view_name == QLatin1String("ReadingView") && before != kFontCount) {
        append_view_log("ReadingView entered with missing Qt registrations; retrying font registration");
        register_all_fonts(true);
        const unsigned after = registered_font_count();
        snprintf(message, sizeof(message), "ReadingView font re-registration result=%u/%u",
                 after, kFontCount);
        append_view_log(message);
    }
}

static void poll_current_view() {
    if (!g_current_view || !g_main_window_controller)
        return;
    QWidget *current = g_current_view(g_main_window_controller);
    if (!current)
        return;
    const QString name = current->objectName();
    if (name == g_last_view_name)
        return;

    g_last_view_name = name;
    inspect_view(name, false);
    if (name == QLatin1String("ReadingView")) {
        QCoreApplication *app = QCoreApplication::instance();
        QTimer::singleShot(300, app, []() {
            if (!g_current_view || !g_main_window_controller)
                return;
            QWidget *after_open = g_current_view(g_main_window_controller);
            if (after_open)
                inspect_view(after_open->objectName(), true);
        });
    }
}

static void install_view_monitor() {
    void *libnickel = dlopen("libnickel.so.1.0.0", RTLD_LAZY | RTLD_NODELETE);
    if (!libnickel) {
        append_view_log("ERROR: cannot open libnickel for view monitoring");
        return;
    }
    MainWindowControllerInstanceFn instance = reinterpret_cast<MainWindowControllerInstanceFn>(
        dlsym(libnickel, "_ZN20MainWindowController14sharedInstanceEv"));
    g_current_view = reinterpret_cast<MainWindowControllerCurrentViewFn>(
        dlsym(libnickel, "_ZNK20MainWindowController11currentViewEv"));
    if (!g_current_view)
        g_current_view = reinterpret_cast<MainWindowControllerCurrentViewFn>(
            dlsym(libnickel, "_ZN20MainWindowController11currentViewEv"));
    if (!instance || !g_current_view) {
        append_view_log("ERROR: MainWindowController view symbols unavailable");
        return;
    }

    g_main_window_controller = instance();
    if (!g_main_window_controller) {
        append_view_log("ERROR: MainWindowController instance unavailable");
        return;
    }
    append_view_log("Nickel current-view poller installed (500 ms interval)");
    poll_current_view();

    QTimer *timer = new QTimer(QCoreApplication::instance());
    QObject::connect(timer, &QTimer::timeout, []() { poll_current_view(); });
    timer->start(500);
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
    install_view_monitor();
    return 0;
}

static bool restore_system_fonts() {
    static const char *const names[] = {
        "Avenir.ttf", "Avenir-Bold.ttf", "Avenir-Italic.ttf", "Avenir-BoldItalic.ttf",
        "georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf"
    };
    static const char *const system_dir =
        "/usr/local/Trolltech/QtEmbedded-4.6.2-arm/lib/fonts";
    static const char *const backup_dir = "/mnt/onboard/.kobo/fonts/original";
    bool success = true;
    if (access("/mnt/onboard/.kobo/fonts/original/Avenir.ttf", F_OK) < 0) {
        nh_log("no saved system-font originals; skipping system-font restore");
        return true;
    }

    for (unsigned i = 0; i < sizeof(names) / sizeof(names[0]); ++i) {
        char source[256], destination[256], temporary[288];
        snprintf(source, sizeof(source), "%s/%s", backup_dir, names[i]);
        snprintf(destination, sizeof(destination), "%s/%s", system_dir, names[i]);
        snprintf(temporary, sizeof(temporary), "%s.ru-font-restore.%ld",
                 destination, static_cast<long>(getpid()));

        const int input = open(source, O_RDONLY);
        if (input < 0) {
            nh_log("original system font backup unavailable: %s: %s", source, strerror(errno));
            success = false;
            continue;
        }
        const int output = open(temporary, O_WRONLY | O_CREAT | O_TRUNC, 0644);
        if (output < 0) {
            nh_log("cannot stage original system font %s: %s", destination, strerror(errno));
            close(input);
            success = false;
            continue;
        }
        char buffer[16384];
        bool copied = true;
        for (;;) {
            const ssize_t count = read(input, buffer, sizeof(buffer));
            if (count == 0)
                break;
            if (count < 0 && errno == EINTR)
                continue;
            if (count < 0) {
                copied = false;
                break;
            }
            ssize_t offset = 0;
            while (offset < count) {
                const ssize_t written = write(output, buffer + offset,
                                               static_cast<size_t>(count - offset));
                if (written < 0 && errno == EINTR)
                    continue;
                if (written <= 0) {
                    copied = false;
                    break;
                }
                offset += written;
            }
            if (!copied)
                break;
        }
        close(input);
        if (close(output) < 0)
            copied = false;
        if (!copied || chmod(temporary, 0644) < 0 || rename(temporary, destination) < 0) {
            nh_log("cannot restore original system font %s: %s", destination, strerror(errno));
            unlink(temporary);
            success = false;
        } else {
            nh_log("restored original system font %s", destination);
        }
    }
    return success;
}

static bool uninstall_custom_fonts() {
    bool success = restore_system_fonts();
    for (unsigned i = 0; i < kFontCount; ++i) {
        if (unlink(kFontPaths[i]) < 0 && errno != ENOENT) {
            nh_log("cannot remove user font %s during uninstall: %s",
                   kFontPaths[i], strerror(errno));
            success = false;
        }
    }
    if (unlink("/mnt/onboard/.kobo/fonts/system-fonts.manifest") < 0 && errno != ENOENT) {
        nh_log("cannot remove font manifest during uninstall: %s", strerror(errno));
        success = false;
    }
    if (success) {
        static const char *const originals[] = {
            "/mnt/onboard/.kobo/fonts/original/Avenir.ttf",
            "/mnt/onboard/.kobo/fonts/original/Avenir-Bold.ttf",
            "/mnt/onboard/.kobo/fonts/original/Avenir-Italic.ttf",
            "/mnt/onboard/.kobo/fonts/original/Avenir-BoldItalic.ttf",
            "/mnt/onboard/.kobo/fonts/original/georgia.ttf",
            "/mnt/onboard/.kobo/fonts/original/georgiab.ttf",
            "/mnt/onboard/.kobo/fonts/original/georgiai.ttf",
            "/mnt/onboard/.kobo/fonts/original/georgiaz.ttf"
        };
        for (unsigned i = 0; i < sizeof(originals) / sizeof(originals[0]); ++i)
            unlink(originals[i]);
        rmdir("/mnt/onboard/.kobo/fonts/original");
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
