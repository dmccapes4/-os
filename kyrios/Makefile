# make builds the standalone Pi 5 SD kernel; make check tests the graph on the bench.
# make check-ssh tests the firmware SSH console with the installed OpenSSH client.
# make diagnostic builds the earlier commissioning image.
VERSION := 0.0.0
CROSS   ?= aarch64-linux-gnu-
B       := _build
PYTHON  ?= $(if $(wildcard ../.venv/bin/python),../.venv/bin/python,python3)
IMAGE   := $(B)/kyrios-v$(VERSION).img

KERNEL_C := kernel/lib.c kernel/sha256.c kernel/walk.c kernel/diag.c kernel/bcm2712.c
KERNEL_S := kernel/start.S kernel/vectors.S
SYSTEM_C := system/console.c system/store.c system/record.c system/decay.c system/interact.c system/main.c
HEADERS  := $(wildcard kernel/*.h system/*.h host/*.h)

# -mgeneral-regs-only: no floating point or vector registers anywhere.
# -mstrict-align: with the MMU off, memory is treated as device memory and
#  an unaligned access faults.
CFLAGS := -ffreestanding -nostdlib -nostartfiles -fno-stack-protector -fno-pic \
          -fno-builtin -fno-tree-loop-distribute-patterns -mgeneral-regs-only -mstrict-align -O2 -Wall -Wextra -std=gnu11

OBJS := $(patsubst %.c,$(B)/arm64/%.o,$(KERNEL_C) $(SYSTEM_C)) \
        $(patsubst %.S,$(B)/arm64/%.o,$(KERNEL_S))

HOST_C := kernel/lib.c kernel/sha256.c kernel/walk.c kernel/diag.c $(SYSTEM_C) host/host_board.c host/test_kyrios.c
HOST_CFLAGS := -DKYRIOS_HOST -O1 -g -Wall -Wextra -std=gnu11 -fsanitize=address,undefined -fno-omit-frame-pointer

$(B)/host/libkyrios-tools.so: $(filter-out host/test_kyrios.c,$(HOST_C)) $(HEADERS)
	@mkdir -p $(@D)
	$(CC) -DKYRIOS_HOST -O1 -g -Wall -Wextra -fno-builtin -fPIC -shared -Wl,-Bsymbolic $(filter %.c,$^) -o $@

$(B)/host/libkyrios-tools-rho-test.so: $(filter-out host/test_kyrios.c,$(HOST_C)) $(HEADERS)
	@mkdir -p $(@D)
	$(CC) -DKYRIOS_HOST -DKYRIOS_RHO_SECONDS=10 -O1 -g -Wall -Wextra -fno-builtin -fPIC -shared -Wl,-Bsymbolic $(filter %.c,$^) -o $@

.DEFAULT_GOAL := all

all:
	+./pi5/build.sh

diagnostic: $(IMAGE)

check-ssh:
	./pi5/build.sh --ssh-deps
	$(MAKE) --no-print-directory -s -f host/ssh.mk
	$(PYTHON) host/check_ssh.py $(B)/ssh-host/fixture

$(B)/arm64/%.o: %.c $(HEADERS)
	@mkdir -p $(dir $@)
	$(CROSS)gcc $(CFLAGS) -c $< -o $@

$(B)/arm64/%.o: %.S
	@mkdir -p $(dir $@)
	$(CROSS)gcc $(CFLAGS) -c $< -o $@

$(B)/kyrios.elf: $(OBJS) kernel/link.ld
	$(CROSS)ld -nostdlib -T kernel/link.ld -Map $(B)/kyrios.map -o $@ $(OBJS)

$(IMAGE): $(B)/kyrios.elf
	$(CROSS)objcopy -O binary $< $@
	@sha256sum $@
	@ls -l $@

$(B)/host/test_kyrios: $(HOST_C) $(HEADERS)
	@mkdir -p $(dir $@)
	$(CC) $(HOST_CFLAGS) -DKYRIOS_RHO_SECONDS=10 $(HOST_C) -o $@

check: $(B)/host/test_kyrios $(B)/host/libkyrios-tools.so $(B)/host/libkyrios-tools-rho-test.so
	$(B)/host/test_kyrios $(B)/host
	$(PYTHON) host/check_memory.py $(B)/host
	$(PYTHON) host/check_tool_spaces.py $(B)/host/libkyrios-tools.so
	$(PYTHON) host/check_tool_spaces.py $(B)/host/libkyrios-tools-rho-test.so --clock-test
	$(PYTHON) host/check_epistemic_frames.py

clean:
	rm -rf $(B)

.PHONY: all diagnostic check check-ssh clean
