#include <QCoreApplication>
#include <QFontDatabase>
#include <QFileInfo>
#include <QString>
#include <QStringList>

#include "NickelHook/NickelHook.h"

static const char *const kFontPaths[] = {
    "/mnt/onboard/.kobo/fonts/georgia.ttf",
    "/mnt/onboard/.kobo/fonts/georgiab.ttf",
    "/mnt/onboard/.kobo/fonts/georgiai.ttf",
    "/mnt/onboard/.kobo/fonts/georgiaz.ttf",
};

static int register_custom_georgia() {
    if (!QCoreApplication::instance()) {
        nh_log("Qt application is not ready; skipping Georgia font registration");
        return 0;
    }

    int registered = 0;
    for (unsigned i = 0; i < sizeof(kFontPaths) / sizeof(kFontPaths[0]); ++i) {
        const QString path = QString::fromUtf8(kFontPaths[i]);
        if (!QFileInfo::exists(path)) {
            nh_log("custom Georgia file is missing: %s", kFontPaths[i]);
            continue;
        }

        const int id = QFontDatabase::addApplicationFont(path);
        if (id < 0) {
            nh_log("Qt could not register custom Georgia file: %s", kFontPaths[i]);
            continue;
        }

        const QStringList families = QFontDatabase::applicationFontFamilies(id);
        nh_log("registered %s as application font id=%d family=%s",
               kFontPaths[i], id,
               families.isEmpty() ? "(no family returned)" : families.first().toUtf8().constData());
        ++registered;
    }

    nh_log("custom Georgia application-font registration finished: %d/4 files", registered);
    return 0;
}

static struct nh_info font_hook_info = {
    .name = "ru-georgia-runtime",
    .desc = "Registers user-storage Georgia fonts in Nickel without replacing system font files",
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
