/* Clamp BR/EDR L2CAP_OPTIONS imtu/omtu to >= 48 so BlueZ can run with [GATT] ExchangeMTU = 23
 * for BLE 4.0 peripherals (such as BK3633 / Grafo) that lack LE Data Packet Length Extension. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <string.h>
#include <sys/socket.h>

#define SOL_L2CAP 6
#define L2CAP_OPTIONS 0x01

struct l2cap_options {
    uint16_t omtu;
    uint16_t imtu;
    uint16_t flush_to;
    uint8_t  mode;
    uint8_t  fcs;
    uint8_t  max_tx;
    uint16_t txwin_size;
};

int setsockopt(int fd, int level, int optname, const void *optval, socklen_t optlen) {
    static int (*real_setsockopt)(int, int, int, const void *, socklen_t) = 0;
    if (!real_setsockopt)
        real_setsockopt = dlsym(RTLD_NEXT, "setsockopt");
    if (level == SOL_L2CAP && optname == L2CAP_OPTIONS && optval && optlen >= 4) {
        struct l2cap_options tmp;
        memset(&tmp, 0, sizeof(tmp));
        memcpy(&tmp, optval, optlen < sizeof(tmp) ? optlen : sizeof(tmp));
        if (tmp.imtu > 0 && tmp.imtu < 48) tmp.imtu = 48;
        if (tmp.omtu > 0 && tmp.omtu < 48) tmp.omtu = 48;
        return real_setsockopt(fd, level, optname, &tmp, optlen);
    }
    return real_setsockopt(fd, level, optname, optval, optlen);
}
