PI5 := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
ROOT := $(abspath $(PI5)/..)
ifeq ($(KYRIOS_WIFI),1)
OUT ?= $(ROOT)/_build/standalone-wifi
endif
OUT ?= $(ROOT)/_build/standalone
DEPS_DIR ?= $(ROOT)/_build/deps
CIRCLEHOME := $(DEPS_DIR)/circle
TARGET := $(OUT)/kyrios-standalone
.DEFAULT_GOAL := all

SYSTEM := system/console system/main system/interact system/record system/store system/decay
CORE := kernel/lib kernel/diag kernel/sha256 kernel/walk
OBJS := $(addprefix $(OUT)/,$(addsuffix .o,$(SYSTEM) $(CORE))) $(OUT)/board.o $(OUT)/link_local.o $(OUT)/arphandler.o $(OUT)/ssh_console.o
LIBS := $(OUT)/libssh.a $(CIRCLEHOME)/addon/fatfs/libfatfs.a $(CIRCLEHOME)/addon/SDCard/libsdcard.a $(CIRCLEHOME)/addon/nvme/libnvme.a \
        $(CIRCLEHOME)/lib/usb/libusb.a $(CIRCLEHOME)/lib/input/libinput.a $(CIRCLEHOME)/lib/fs/libfs.a \
        $(CIRCLEHOME)/lib/net/libnet.a $(CIRCLEHOME)/lib/sched/libsched.a $(CIRCLEHOME)/lib/libcircle.a
GC_SECTIONS := 1
ifeq ($(KYRIOS_WIFI),1)
WLAN := $(CIRCLEHOME)/addon/wlan
LIBS := $(WLAN)/hostap/wpa_supplicant/libwpa_supplicant.a $(WLAN)/libwlan.a $(LIBS)
endif
include $(CIRCLEHOME)/Rules.mk
# Some wolfSSH utility functions use standard C string and formatting routines.
EXTRALIBS += $(shell $(CC) -print-file-name=libc.a)
CRYPTO_CC := $(CC)
CRYPTO_AR := $(AR)
CRYPTO_CFLAGS := $(ARCHCPU) -ffunction-sections -fdata-sections -O2 -std=gnu11
include $(PI5)/crypto.mk
ifeq ($(KYRIOS_WIFI),1)
CPPFLAGS += -DKYRIOS_WIFI
CRYPTO_CPPFLAGS += -DKYRIOS_WIFI
endif

all: $(TARGET).img
$(OUT)/system/%.o: $(ROOT)/system/%.c
	@mkdir -p $(@D)
	@$(CC) $(CFLAGS) -DKYRIOS_PI5 -MMD -MP -std=gnu11 -c $< -o $@
$(OUT)/kernel/%.o: $(ROOT)/kernel/%.c
	@mkdir -p $(@D)
	@$(CC) $(CFLAGS) -DKYRIOS_PI5 -MMD -MP -std=gnu11 -c $< -o $@
$(OUT)/arphandler.cpp: $(CIRCLEHOME)/lib/net/arphandler.cpp $(PI5)/arp-observer.patch
	@mkdir -p $(@D)
	@patch --silent --output=$@ $< < $(PI5)/arp-observer.patch
$(OUT)/arphandler.o: $(OUT)/arphandler.cpp $(PI5)/Makefile
	@$(CPP) $(CPPFLAGS) -ffile-prefix-map=$(OUT)=circle/net -MMD -MP -c $< -o $@
$(OUT)/%.o: $(PI5)/%.cpp
	@mkdir -p $(@D)
	@$(CPP) $(CPPFLAGS) -DKYRIOS_PI5 -MMD -MP -c $< -o $@
$(OUT)/ssh_console.o: $(PI5)/ssh_console.c
	@mkdir -p $(@D)
	@$(CC) $(CRYPTO_CFLAGS) $(CRYPTO_CPPFLAGS) -MMD -MP -c $< -o $@
-include $(OBJS:.o=.d)
