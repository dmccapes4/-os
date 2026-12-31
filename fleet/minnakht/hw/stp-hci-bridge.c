/* Expose the vendor STP H4 channel through stock Linux hci_uart on a PTY.
 * Keeps normal BlueZ above the driver; does not implement Bluetooth security.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>
#ifndef N_HCI
#define N_HCI 15
#endif
#define HCIUARTSETPROTO _IOW('U', 200, int)
static volatile sig_atomic_t running = 1;
static void stop(int sig) { (void)sig; running = 0; }
static void fail(const char *s) { perror(s); exit(1); }
static size_t packet_size(const uint8_t *p, size_t n) {
    if (!n) return 0;
    switch (p[0]) {
    case 1: return n < 4 ? 0 : (size_t)4 + p[3];
    case 2: return n < 5 ? 0 : (size_t)5 + p[3] + ((size_t)p[4] << 8);
    case 3: return n < 4 ? 0 : (size_t)4 + p[3];
    case 4: return n < 3 ? 0 : (size_t)3 + p[2];
    case 5: return n < 5 ? 0 : (size_t)5 + ((p[3] + ((size_t)p[4] << 8)) & 0x3fff);
    default: fprintf(stderr, "Invalid H4 packet type\n"); exit(1);
    }
}
static void correct_clock_capability(uint8_t *p, size_t n) {
    /* This controller advertises Synchronization Train but rejects its read
     * command (0x0c77). Report that optional clock-train feature as unsupported.
     * Only feature page 2 byte 0 bit 2 changes; pairing/encryption bits do not.
     */
    if (n == 17 && p[0] == 4 && p[1] == 0x0e && p[4] == 4 && p[5] == 0x10 &&
        p[6] == 0 && p[7] == 2)
        p[9] &= (uint8_t)~0x04;
}
static void enable_remote_features_event(uint8_t *p, size_t n) {
    /* The ROM omits LE Read Remote Used Features from Supported Commands,
     * although the command succeeds. Linux consequently omits its completion
     * event from the LE mask and stalls every connection before ATT setup.
     * Retain the requested mask and enable only that completion notification.
     */
    if (n == 12 && p[0] == 1 && p[1] == 1 && p[2] == 0x20 && p[3] == 8) {
        if (!(p[4] & 0x08)) puts("Enabling LE remote-features completion notification");
        p[4] |= 0x08;
    }
}
static void write_all(int fd, const uint8_t *p, size_t n) {
    while (n && running) {
        ssize_t written = write(fd, p, n);
        if (written < 0 && (errno == EINTR || errno == EAGAIN)) {
            struct pollfd out = {.fd=fd, .events=POLLOUT}; poll(&out, 1, 1000); continue;
        }
        if (written <= 0) fail("write HCI data");
        p += written; n -= (size_t)written;
    }
}
static int64_t now_ms(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) fail("read clock");
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}
/* A full STP transmit queue is normal during a burst, such as an SSH session
 * starting. This is how long it may stay full before the radio counts as dead. */
#define QUEUE_FULL_LIMIT_MS 5000
int main(void) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    signal(SIGINT, stop); signal(SIGTERM, stop);
    puts("Opening the board Bluetooth H4 channel");
    int stp = open("/dev/stpbt", O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (stp < 0) fail("open stpbt");
    int master = posix_openpt(O_RDWR | O_NOCTTY | O_NONBLOCK | O_CLOEXEC);
    if (master < 0 || grantpt(master) || unlockpt(master)) fail("create HCI PTY");
    int slave = open(ptsname(master), O_RDWR | O_NOCTTY | O_CLOEXEC);
    if (slave < 0) fail("open HCI PTY");
    struct termios attrs;
    if (tcgetattr(slave, &attrs)) fail("read PTY settings");
    cfmakeraw(&attrs);
    if (tcsetattr(slave, TCSANOW, &attrs)) fail("set raw HCI PTY");
    int line = N_HCI;
    if (ioctl(slave, TIOCSETD, &line)) fail("attach hci_uart discipline");
    if (ioctl(slave, HCIUARTSETPROTO, 0)) fail("attach H4 protocol");
    puts("Bluetooth is attached through Linux hci_uart");
    uint8_t buffer[65540], reply[65540];
    size_t used = 0, received = 0;
    int64_t full_since = -1; /* -1: the STP queue is accepting packets */
    struct pollfd fds[2] = {{.fd=master, .events=POLLIN}, {.fd=stp, .events=POLLIN}};
    while (running) {
        /* While the queue is full, take no more from Linux but keep reading the
         * radio, whose replies help the queue empty. Retry on a timer rather
         * than trusting the vendor driver to report when it is writable. */
        fds[0].events = full_since < 0 ? POLLIN : 0;
        int ready = poll(fds, 2, full_since < 0 ? -1 : 2);
        if (ready < 0 && errno == EINTR) continue;
        if (ready < 0) fail("poll HCI");
        if ((fds[0].revents | fds[1].revents) & (POLLERR | POLLHUP | POLLNVAL)) {
            fprintf(stderr, "Bluetooth transport disconnected\n"); break;
        }
        if ((fds[0].revents & POLLIN) || full_since >= 0) {
            ssize_t count = full_since >= 0 ? 0 : read(master, buffer + used, sizeof(buffer) - used);
            if (count < 0 && errno != EAGAIN && errno != EINTR) fail("read HCI UART");
            if (count > 0) used += (size_t)count;
            size_t size;
            while ((size = packet_size(buffer, used)) && used >= size) {
                if (full_since < 0) enable_remote_features_event(buffer, size);
                /* The STP driver requires one complete H4 packet per write. */
                ssize_t n;
                do { n = write(stp, buffer, size); } while (n < 0 && errno == EINTR);
                if (n < 0 && errno == EAGAIN) {
                    if (full_since < 0) full_since = now_ms();
                    else if (now_ms() - full_since > QUEUE_FULL_LIMIT_MS)
                        fail("STP queue stayed full");
                    break; /* The packet stays at the front of the buffer. */
                }
                if (n != (ssize_t)size) fail("write complete STP packet");
                if (full_since >= 0) {
                    int64_t waited = now_ms() - full_since;
                    if (waited >= 100) printf("STP queue was full for %lld ms\n", (long long)waited);
                    full_since = -1;
                }
                memmove(buffer, buffer + size, used - size); used -= size;
            }
            if (used == sizeof(buffer) && full_since < 0) { fprintf(stderr, "Oversize H4 frame\n"); break; }
        }
        if (fds[1].revents & POLLIN) {
            ssize_t count = read(stp, reply + received, sizeof(reply) - received);
            if (count < 0 && errno != EAGAIN && errno != EINTR) fail("read STP packet");
            if (count > 0) received += (size_t)count;
            size_t size;
            while ((size = packet_size(reply, received)) && received >= size) {
                correct_clock_capability(reply, size);
                write_all(master, reply, size);
                memmove(reply, reply + size, received - size); received -= size;
            }
            if (received == sizeof(reply)) { fprintf(stderr, "Oversize STP frame\n"); break; }
            if (!count) { struct timespec idle = {.tv_nsec=20000000}; nanosleep(&idle, NULL); }
        }
    }
    line = N_TTY; ioctl(slave, TIOCSETD, &line);
    close(slave); close(master); close(stp);
    return running ? 1 : 0;
}
