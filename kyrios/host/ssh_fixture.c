/* Expose the firmware's SSH and graph code on an ephemeral loopback port. */
#include "../pi5/ssh_console.h"
#include "../system/kyrios.h"
#include <arpa/inet.h>
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/random.h>
#include <sys/socket.h>
#include <unistd.h>

void kyrios_display_write(const char *text, size_t size) { (void)text; (void)size; }

int kyrios_random_seed(unsigned char *out, unsigned size) {
    while (size) {
        ssize_t n = getrandom(out, size, 0);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return -1;
        out += n;
        size -= n;
    }
    return 0;
}

static unsigned read_key(const char *path, unsigned char *buf, unsigned capacity) {
    FILE *file = fopen(path, "rb");
    if (!file) return 0;
    unsigned n = fread(buf, 1, capacity, file);
    int ok = feof(file) && !ferror(file);
    fclose(file);
    return ok ? n : 0;
}
static int socket_read(void *fd, void *p, unsigned n) {
    /* Model Circle's message-oriented Receive API. A full TCP segment must fit. */
    return n >= 1600 ? read(*(int *)fd, p, 1500) : -1;
}
static int socket_write(void *fd, const void *p, unsigned n) { return write(*(int *)fd, p, n); }

int main(int argc, char **argv) {
    unsigned char host[2048] = {0}, bench[1024] = {0};
    if (argc != 3) return 1;
    unsigned hs = read_key(argv[1], host, sizeof host);
    unsigned bs = read_key(argv[2], bench, sizeof bench);
    if (!hs || !bs || !kyrios_ssh_init(host, hs, bench, bs) || !kyrios_init()) {
        fputs("fixture key or graph initialization failed\n", stderr);
        return 1;
    }
    signal(SIGPIPE, SIG_IGN);
    int server = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in addr = {.sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    socklen_t len = sizeof addr;
    if (server < 0 || bind(server, (void *)&addr, len) || listen(server, 4) ||
        getsockname(server, (void *)&addr, &len)) return 1;
    printf("%u\n", ntohs(addr.sin_port));
    fflush(stdout);
    for (;;) {
        int client = accept(server, NULL, NULL);
        if (client < 0) return 1;
        struct ssh_transport transport = {&client, socket_read, socket_write};
        kyrios_ssh_session(&transport);
        close(client);
    }
}
