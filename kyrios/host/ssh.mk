PI5 := $(abspath pi5)
DEPS_DIR := $(abspath _build/deps)
OUT := $(abspath _build/ssh-host)
CRYPTO_CC := $(CC)
CRYPTO_AR := $(AR)
CRYPTO_CFLAGS := -std=gnu11 -O2 -ffunction-sections -fdata-sections
HOSTFLAGS := $(CRYPTO_CFLAGS) -DKYRIOS_HOST
SOURCES := kernel/lib.c kernel/diag.c kernel/sha256.c kernel/walk.c $(wildcard system/*.c)
.DEFAULT_GOAL := fixture
include $(PI5)/crypto.mk

fixture: $(OUT)/fixture

$(OUT)/board.o: host/host_board.c host/host.h kernel/board.h
	@mkdir -p $(@D)
	$(CC) $(HOSTFLAGS) $(addprefix -Dcon_,putc=bench_putc puts=bench_puts write=bench_write hex=bench_hex dec=bench_dec) -c $< -o $@

$(OUT)/fixture: host/ssh_fixture.c pi5/ssh_console.c pi5/ssh_console.h $(SOURCES) $(wildcard system/*.h kernel/*.h) $(OUT)/board.o $(OUT)/libssh.a
	$(CC) $(HOSTFLAGS) $(CRYPTO_CPPFLAGS) host/ssh_fixture.c pi5/ssh_console.c $(SOURCES) $(OUT)/board.o $(OUT)/libssh.a -Wl,--gc-sections -o $@
