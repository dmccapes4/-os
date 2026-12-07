#include <stdint.h>

typedef void (*init_fn_t)(void);

extern const init_fn_t __preinit_array_start[];
extern const init_fn_t __preinit_array_end[];
extern const init_fn_t __init_array_start[];
extern const init_fn_t __init_array_end[];

// picolibc >= 1.8.9 merged __preinit_array and __init_array into __bothinit_array_start/end,
// whereas Pico SDK 2.2.0's unmodified memmap_default.ld exports __preinit_array_* and __init_array_*.
// Wrapping __libc_init_array runs every Pico SDK runtime_init constructor in exact priority order
// while keeping upstream pico-sdk 2.2.0 100% unmodified.
void __wrap___libc_init_array(void) {
    for (const init_fn_t *fn = __preinit_array_start; fn < __preinit_array_end; ++fn) {
        (*fn)();
    }
    for (const init_fn_t *fn = __init_array_start; fn < __init_array_end; ++fn) {
        (*fn)();
    }
}

// GNU ld.bfd does not advance VMA across NOLOAD .tbss, so __tls_base in memmap_default.ld
// overlaps the first 4 bytes of .bss. Point picolibc's TLS block (used for errno) at its own
// dedicated 32-byte aligned buffer in .bss instead.
static uint64_t g_picolibc_tls_block[4];
extern void _set_tls(void *tls);

void runtime_init_pre_core_tls_setup(void) {
    _set_tls(g_picolibc_tls_block);
}
