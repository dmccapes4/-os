#ifndef KYRIOS_SSH_CONSOLE_H
#define KYRIOS_SSH_CONSOLE_H
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif

/* Circle releases each received TCP segment after a read. Always request a full
 * frame from the transport and retain the remainder between wolfSSH reads. */
#define KYRIOS_SSH_RX_FRAME 2048
struct ssh_transport {
    void *socket;
    int (*read)(void *, void *, unsigned);
    int (*write)(void *, const void *, unsigned);
};
int kyrios_ssh_init(const unsigned char *host_key, unsigned host_size,
                    const unsigned char *bench_key, unsigned bench_size);
void kyrios_ssh_session(struct ssh_transport *transport);
void kyrios_display_write(const char *text, size_t size);

#ifdef __cplusplus
}
#endif
#endif
