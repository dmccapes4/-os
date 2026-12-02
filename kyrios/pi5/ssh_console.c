#include "ssh_console.h"
#include "../system/kyrios.h"
#include <wolfssh/ssh.h>
#include <wolfssh/error.h>
#include <stdlib.h>
#include <string.h>

/* A graph operation completes on one cooperative task before any socket write
 * can yield. Each shell has its own line editor and reply. */
struct chunk {
    struct chunk *next;
    unsigned used;
    char data[2048];
};
struct reply {
    struct chunk *first, *last;
    int failed, terminal;
};
static struct reply *destination;
static WOLFSSH_CTX *server;
static byte *bench_blob;
static word32 bench_blob_size;

static void append(struct reply *r, const char *p, size_t n) {
    while (n && !r->failed) {
        if (!r->last || r->last->used == sizeof r->last->data) {
            struct chunk *next = calloc(1, sizeof *next);
            if (!next) { r->failed = 1; return; }
            if (r->last) r->last->next = next;
            else r->first = next;
            r->last = next;
        }
        size_t take = sizeof r->last->data - r->last->used;
        if (take > n) take = n;
        memcpy(r->last->data + r->last->used, p, take);
        r->last->used += take;
        p += take;
        n -= take;
    }
}

void con_write(const char *p, u64 n) {
    if (!destination) { kyrios_display_write(p, n); return; }
    if (destination->terminal) {
        const char *lf;
        while ((lf = memchr(p, '\n', n)) != NULL) {
            append(destination, p, lf - p);
            append(destination, "\r\n", 2);
            n -= lf + 1 - p;
            p = lf + 1;
        }
    }
    append(destination, p, n);
}
void con_putc(char c) { con_write(&c, 1); }
void con_puts(const char *text) { con_write(text, kstrlen(text)); }
void con_hex(u64 n) {
    char text[16];
    struct kbuf b;
    kbuf_init(&b, text, sizeof text);
    kbuf_hex(&b, n);
    con_write(text, b.len);
}
void con_dec(u64 n) {
    char text[20];
    struct kbuf b;
    kbuf_init(&b, text, sizeof text);
    kbuf_dec(&b, n);
    con_write(text, b.len);
}

static int auth(byte method, WS_UserAuthData *data, void *ctx) {
    (void)ctx;
#ifndef KYRIOS_WIFI
    if (method == WOLFSSH_USERAUTH_NONE) return WOLFSSH_USERAUTH_SUCCESS;
#endif
    if (method == WOLFSSH_USERAUTH_PUBLICKEY && bench_blob &&
        data->sf.publicKey.publicKeySz == bench_blob_size &&
        memcmp(data->sf.publicKey.publicKey, bench_blob, bench_blob_size) == 0)
        return WOLFSSH_USERAUTH_SUCCESS;
    return WOLFSSH_USERAUTH_FAILURE;
}

struct buffered_reader {
    struct ssh_transport *transport;
    byte frame[KYRIOS_SSH_RX_FRAME];
    unsigned next, end;
};

static int recv_packet(WOLFSSH *ssh, void *data, word32 n, void *ctx) {
    (void)ssh;
    struct buffered_reader *reader = ctx;
    if (!n) return 0;
    if (reader->next == reader->end) {
        struct ssh_transport *t = reader->transport;
        int count = t->read(t->socket, reader->frame, sizeof reader->frame);
        if (count <= 0 || (unsigned)count > sizeof reader->frame) return WS_CBIO_ERR_CONN_CLOSE;
        reader->next = 0;
        reader->end = count;
    }
    unsigned available = reader->end - reader->next;
    if (n > available) n = available;
    memcpy(data, reader->frame + reader->next, n);
    reader->next += n;
    return n;
}
static int send_packet(WOLFSSH *ssh, void *data, word32 n, void *ctx) {
    (void)ssh;
    struct ssh_transport *t = ctx;
    int rc = t->write(t->socket, data, n);
    return rc > 0 ? rc : WS_CBIO_ERR_CONN_CLOSE;
}

int kyrios_ssh_init(const byte *host_key, unsigned host_size,
                    const byte *bench_key, unsigned bench_size) {
    const byte *key_type = NULL;
    word32 key_type_size = 0;
    if (wolfSSH_Init() != WS_SUCCESS) return 0;
    server = wolfSSH_CTX_new(WOLFSSH_ENDPOINT_SERVER, NULL);
    if (!server) return 0;
    if (wolfSSH_CTX_UsePrivateKey_buffer(server, host_key, host_size, WOLFSSH_FORMAT_ASN1) != WS_SUCCESS ||
        (bench_size && wolfSSH_ReadPublicKey_buffer(bench_key, bench_size, WOLFSSH_FORMAT_SSH,
                               &bench_blob, &bench_blob_size, &key_type, &key_type_size, NULL) != WS_SUCCESS)) {
        wolfSSH_CTX_free(server);
        server = NULL;
        return 0;
    }
    wolfSSH_SetUserAuth(server, auth);
    wolfSSH_SetIORecv(server, recv_packet);
    wolfSSH_SetIOSend(server, send_packet);
    return 1;
}

static int send_text(WOLFSSH *ssh, const char *data, unsigned n) {
    while (n) {
        int written = wolfSSH_stream_send(ssh, (byte *)data, n);
        if (written <= 0) {
            int error = written == WS_FATAL_ERROR ? wolfSSH_get_error(ssh) : written;
            if (error != WS_WINDOW_FULL && error != WS_REKEYING) return 0;
            int rc = wolfSSH_worker(ssh, NULL);
            if (rc != WS_SUCCESS && rc != WS_CHAN_RXD && rc != WS_REKEYING) return 0;
            continue;
        }
        data += written;
        n -= written;
    }
    return 1;
}

static int flush_reply(WOLFSSH *ssh, struct reply *r) {
    int ok = !r->failed;
    while (r->first) {
        struct chunk *c = r->first;
        r->first = c->next;
        if (ok) ok = send_text(ssh, c->data, c->used);
        free(c);
    }
    r->last = NULL;
    return ok;
}

static int shell(WOLFSSH *ssh) {
    struct kline line = {0};
    struct reply r = {.terminal = 1};
    byte buf[512];
    destination = &r;
    console_page(&line);
    console_prompt(&line);
    destination = NULL;
    if (!flush_reply(ssh, &r)) return 1;
    for (;;) {
        int n = wolfSSH_stream_read(ssh, buf, sizeof buf);
        if (n <= 0) {
            int error = n == WS_FATAL_ERROR ? wolfSSH_get_error(ssh) : n;
            if (error == WS_REKEYING) continue;
            return 0;
        }
        int done = 0;
        destination = &r;
        for (int i = 0; i < n; i++) {
            if ((buf[i] == 4 && line.arrived == 0) ||
                ((buf[i] == '\r' || buf[i] == '\n') && !line.field && line.arrived == 4 &&
                 !memcmp(line.text, "exit", 4))) { done = 1; break; }
            kyrios_input(&line, buf[i]);
        }
        destination = NULL;
        if (!flush_reply(ssh, &r)) return 1;
        if (done) return 0;
    }
}

void kyrios_ssh_session(struct ssh_transport *transport) {
    WOLFSSH *ssh = wolfSSH_new(server);
    if (!ssh) return;
    struct buffered_reader reader = {.transport = transport};
    wolfSSH_SetIOReadCtx(ssh, &reader);
    wolfSSH_SetIOWriteCtx(ssh, transport);
    if (wolfSSH_accept(ssh) == WS_SUCCESS) {
        int status = 1;
        switch (wolfSSH_GetSessionType(ssh)) {
        case WOLFSSH_SESSION_EXEC: {
            struct reply r = {0};
            destination = &r;
            kyrios_line(wolfSSH_GetSessionCommand(ssh), wolfSSH_GetSessionCommandSz(ssh));
            destination = NULL;
            status = !flush_reply(ssh, &r);
            break;
        }
        case WOLFSSH_SESSION_SHELL:
        case WOLFSSH_SESSION_TERMINAL:
            status = shell(ssh);
            break;
        default: break;
        }
        wolfSSH_SetExitStatus(ssh, status);
        /* Let the peer acknowledge channel close before releasing the TCP socket. */
        while (wolfSSH_shutdown(ssh) == WS_SUCCESS) {}
    }
    wolfSSH_free(ssh);
}
