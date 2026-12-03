# Build a small NickelHook Qt plugin which registers the user-storage Georgia files.
override KOFM_PKG := font_hook_KoboRoot.tgz
include NickelHook/NickelHook.mk

override LIBRARY := librugeorgia.so
override SOURCES := font_hook.cpp
override PKGCONF += Qt5Gui
override KOBOROOT := $(LIBRARY):/usr/local/Kobo/imageformats/$(LIBRARY)

include NickelHook/NickelHook.mk
