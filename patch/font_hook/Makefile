# NickelHook.mk is included twice: first to bootstrap its generated Makefile,
# then again after nh_top is set to expose the full plugin build rules.
override KOFM_PKG := font_hook_KoboRoot.tgz
include NickelHook/NickelHook.mk

override LIBRARY := librufont.so
override SOURCES := font_hook.cpp
override PKGCONF += Qt5Gui Qt5Widgets
override KOBOROOT := $(LIBRARY):/usr/local/Kobo/imageformats/$(LIBRARY)

include NickelHook/NickelHook.mk
