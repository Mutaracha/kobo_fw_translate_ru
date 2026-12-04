#include <QCoreApplication>
#include <QFontDatabase>
#include <QFileInfo>
#include <QTimer>
#include <QString>
#include <QStringList>

#include <cerrno>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include <fcntl.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#include "NickelHook/NickelHook.h"

static const char *const kLogPath = "/mnt/onboard/ru-font-hook.log";
static const char *const kUsbLogPath = "/mnt/onboard/.kobo/ru-usb-events.log";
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


typedef void *(*PlugManagerInstanceFn)();
typedef bool *(*PlugManagerGadgetModeFn)(void *);

static void *g_libnickel = nullptr;
static PlugManagerInstanceFn g_plug_manager_instance = nullptr;
static PlugManagerGadgetModeFn g_plug_manager_gadget_mode = nullptr;
static bool g_usb_state_known = false;
static bool g_usb_connected = false;
static bool g_usb_connect_pending = false;
static bool g_usb_disconnect_pending = false;
static bool g_usb_registration_pending = false;
static bool g_startup_registration_pending = false;
static bool g_initial_result_pending = false;
static unsigned g_initial_registration_result = 0;

static bool append_usb_event(const char *event) {
    const int fd = open(kUsbLogPath, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd < 0)
        return false;

    const time_t now = time(nullptr);
    struct tm tm_now;
    char timestamp[32] = "unknown-time";
    if (localtime_r(&now, &tm_now))
        strftime(timestamp, sizeof(timestamp), "%Y-%m-%d %H:%M:%S", &tm_now);
    char line[256];
    const int length = snprintf(line, sizeof(line), "%s %s\n", timestamp, event);
    bool success = length > 0 && static_cast<size_t>(length) < sizeof(line);
    size_t written = 0;
    while (success && written < static_cast<size_t>(length)) {
        const ssize_t result = write(fd, line + written, static_cast<size_t>(length) - written);
        if (result < 0 && errno == EINTR)
            continue;
        if (result <= 0) {
            success = false;
            break;
        }
        written += static_cast<size_t>(result);
    }
    close(fd);
    return success;
}

static void flush_pending_usb_events() {
    if (access("/mnt/onboard/.kobo", W_OK) != 0)
        return;
    if (g_usb_connect_pending && append_usb_event("USB gadget connected; onboard storage writable"))
        g_usb_connect_pending = false;
    if (g_usb_disconnect_pending && append_usb_event("USB gadget disconnected; onboard storage writable"))
        g_usb_disconnect_pending = false;
    if (g_initial_result_pending) {
        char summary[128];
        snprintf(summary, sizeof(summary), "startup font registration result: %u/%u",
                 g_initial_registration_result, kFontCount);
        if (append_usb_event(summary))
            g_initial_result_pending = false;
    }
}

static unsigned register_custom_font_set(bool refresh);

static bool are_custom_fonts_readable() {
    for (unsigned i = 0; i < kFontCount; ++i) {
        const QFileInfo info(QString::fromUtf8(kFontPaths[i]));
        if (!info.exists() || !info.isFile() || !info.isReadable())
            return false;
    }
    return true;
}

static void poll_usb_status() {
    if (!g_plug_manager_instance || !g_plug_manager_gadget_mode)
        return;
    void *manager = g_plug_manager_instance();
    if (!manager)
        return;

    // NickelDBus uses the same ABI and tests the returned flag for nullness.
    const bool connected = g_plug_manager_gadget_mode(manager) != nullptr;
    if (!g_usb_state_known) {
        g_usb_state_known = true;
        g_usb_connected = connected;
        if (connected)
            g_usb_connect_pending = true;
        flush_pending_usb_events();
        return;
    }
    if (connected != g_usb_connected) {
        g_usb_connected = connected;
        if (connected)
            g_usb_connect_pending = true;
        else {
            g_usb_disconnect_pending = true;
            g_usb_registration_pending = true;
        }
    }
    flush_pending_usb_events();
    if (g_usb_registration_pending && !g_usb_connected && are_custom_fonts_readable()) {
        append_usb_event("USB disconnect confirmed; retrying font registration");
        const unsigned registered = register_custom_font_set(true);
        char summary[128];
        snprintf(summary, sizeof(summary), "post-USB font registration result: %u/%u", registered, kFontCount);
        append_usb_event(summary);
        g_usb_registration_pending = false;
        g_startup_registration_pending = false;
    } else if (g_startup_registration_pending && !g_usb_connected && are_custom_fonts_readable()) {
        append_usb_event("onboard fonts became readable; retrying startup registration");
        const unsigned registered = register_custom_font_set(true);
        char summary[128];
        snprintf(summary, sizeof(summary), "startup retry font registration result: %u/%u",
                 registered, kFontCount);
        append_usb_event(summary);
        g_startup_registration_pending = false;
    }
}

static void start_usb_diagnostics() {
    g_libnickel = dlopen("libnickel.so.1.0.0", RTLD_LAZY | RTLD_NODELETE);
    if (g_libnickel) {
        g_plug_manager_instance = reinterpret_cast<PlugManagerInstanceFn>(
            dlsym(g_libnickel, "_ZN11PlugManager14sharedInstanceEv"));
        g_plug_manager_gadget_mode = reinterpret_cast<PlugManagerGadgetModeFn>(
            dlsym(g_libnickel, "_ZNK11PlugManager10gadgetModeEv"));
        if (!g_plug_manager_gadget_mode)
            g_plug_manager_gadget_mode = reinterpret_cast<PlugManagerGadgetModeFn>(
                dlsym(g_libnickel, "_ZN11PlugManager10gadgetModeEv"));
    }
    if (!g_plug_manager_instance || !g_plug_manager_gadget_mode) {
        append_usb_event("ERROR: could not resolve Nickel USB gadget status symbols");
        nh_log("could not resolve PlugManager USB status symbols for diagnostics");
        return;
    }

    append_usb_event("USB status monitor started");
    QTimer *timer = new QTimer(QCoreApplication::instance());
    if (!timer) {
        append_usb_event("ERROR: could not create USB status timer");
        return;
    }
    QObject::connect(timer, &QTimer::timeout, []() { poll_usb_status(); });
    timer->start(1000);
    poll_usb_status();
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

static unsigned register_custom_font_set(bool refresh) {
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
    else if (refresh)
        unlink(kLogPath);
    nh_log("custom application-font registration finished: %u/%u files",
           registered, kFontCount);
    return registered;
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

    g_initial_registration_result = register_custom_font_set(false);
    g_startup_registration_pending = g_initial_registration_result != kFontCount;
    g_initial_result_pending = true;
    start_usb_diagnostics();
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
