/* GPi buttons -> Linux keyboard. No terminal emulator or password verifier. */
#define _GNU_SOURCE
#include <assert.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/wait.h>
#include <unistd.h>

static int keyboard = -1, navigation = -1;
static bool desktop, keyboard_visible;
static volatile sig_atomic_t stopping;
static unsigned tokens;
static int hat_x, hat_y;
static char test_text[256];
static size_t test_len;
static bool testing;
static unsigned test_key;
static int test_device;

static void fail(const char *what) { perror(what); exit(1); }
static void stop(int sig) { (void)sig; stopping = 1; }
static void event(unsigned type, unsigned code, int value) {
    if (testing) return;
    struct input_event e = {.type = type, .code = code, .value = value};
    if (write(keyboard, &e, sizeof e) != sizeof e) fail("write virtual keyboard");
}
static void tap(unsigned code) {
    if (testing) { test_key = code; test_device = keyboard; }
    event(EV_KEY, code, 1); event(EV_SYN, SYN_REPORT, 0);
    event(EV_KEY, code, 0); event(EV_SYN, SYN_REPORT, 0);
}
static unsigned letter(char ch) {
    static const unsigned keys[] = {
        KEY_A, KEY_B, KEY_C, KEY_D, KEY_E, KEY_F, KEY_G, KEY_H, KEY_I,
        KEY_J, KEY_K, KEY_L, KEY_M, KEY_N, KEY_O, KEY_P, KEY_Q, KEY_R,
        KEY_S, KEY_T, KEY_U, KEY_V, KEY_W, KEY_X, KEY_Y, KEY_Z
    };
    return ch == ',' ? KEY_COMMA : keys[ch - 'a'];
}
static void text(const char *s) {
    for (; *s; s++) {
        if (testing) {
            assert(test_len + 1 < sizeof test_text);
            test_text[test_len++] = *s;
            test_text[test_len] = 0;
        }
        tap(letter(*s));
    }
}
static void token(const char *s) {
    if (tokens++) text(",");
    text(s);
}

/* Physical labels verified by ordered button presses on 2026-12-16.
 * These A/B assignments differ from the old application's assignments. */
static const char *button_token(unsigned code) {
    switch (code) {
    case BTN_SOUTH: return "a";
    case BTN_EAST: return "b";
    case BTN_NORTH: return "x";
    case BTN_WEST: return "y";
    case BTN_TL: return "l";
    case BTN_TR: return "r";
    default: return NULL;
    }
}

/* Only translate input on tty1. Other virtual terminals remain independent. */
static bool on_console(void) {
    char s[32] = {0};
    FILE *f = fopen("/sys/class/tty/tty0/active", "r");
    if (!f) return false;
    bool ok = fgets(s, sizeof s, f) && !strcmp(s, "tty1\n");
    fclose(f);
    return ok;
}

/* /proc exposes the foreground process group without acquiring tty1 as our
 * controlling terminal. A login parent waiting for a shell is NOT foreground. */
static bool foreground_is(const char *first, const char *second) {
    DIR *dir = opendir("/proc");
    if (!dir) fail("read process list");
    struct dirent *entry;
    bool found = false;
    while ((entry = readdir(dir))) {
        if (entry->d_name[0] < '0' || entry->d_name[0] > '9') continue;
        char path[300], line[4096], state;
        snprintf(path, sizeof path, "/proc/%s/stat", entry->d_name);
        FILE *f = fopen(path, "r");
        if (!f) continue;
        char *read = fgets(line, sizeof line, f);
        fclose(f);
        if (!read) continue;
        char *left = strchr(line, '('), *right = strrchr(line, ')');
        long parent, group, session, tty, foreground;
        if (!left || !right || sscanf(right + 2, "%c %ld %ld %ld %ld %ld",
            &state, &parent, &group, &session, &tty, &foreground) != 6) continue;
        *right = 0;
        if (tty == 1025 && group == foreground &&
            (!strcmp(left + 1, first) || !strcmp(left + 1, second))) {
            found = true; break;
        }
    }
    closedir(dir);
    return found;
}

static bool at_login(void) { return foreground_is("login", "agetty"); }
static void toggle_console_keyboard(bool login) {
    if (testing) { test_key=KEY_F11; test_device=keyboard; return; }
    pid_t pid=fork();
    if (pid<0) fail("start keyboard toggle");
    if (!pid) {
        execl("/usr/bin/systemctl", "systemctl", "kill", "--kill-whom=main",
              login?"--signal=SIGUSR2":"--signal=SIGUSR1", "gadget-keyboard.service", NULL);
        _exit(127);
    }
    int status;
    if (waitpid(pid,&status,0)<0 || !WIFEXITED(status) || WEXITSTATUS(status))
        fprintf(stderr,"Console keyboard toggle failed; inspect gadget-keyboard.service\n");
}
static void scan_key(unsigned code) {
    int saved = keyboard;
    keyboard = navigation;
    tap(code);
    keyboard = saved;
}

static void handle(unsigned type, unsigned code, int value, bool login) {
    if (type == EV_ABS && (code == ABS_HAT0X || code == ABS_HAT0Y)) {
        bool neutral = !hat_x && !hat_y;
        if (code == ABS_HAT0X) hat_x = value;
        else hat_y = value;
        /* One press per return to neutral: incidental diagonal contacts must
         * not append another word to a controller password. */
        if (!neutral || !value) return;
        const char *s = code == ABS_HAT0X ? (value < 0 ? "left" : "right")
                                         : (value < 0 ? "up" : "down");
        if (login) token(s);
        else if (desktop && keyboard_visible)
            scan_key(code == ABS_HAT0X ? (value < 0 ? KEY_F13 : KEY_F14)
                                      : (value < 0 ? KEY_F15 : KEY_F16));
        else tap(code == ABS_HAT0X ? (value < 0 ? KEY_LEFT : KEY_RIGHT)
                                  : (value < 0 ? KEY_UP : KEY_DOWN));
    }
    if (type != EV_KEY || value != 1) return;
    if (code == BTN_NORTH || (login && code == BTN_MODE)) {
        toggle_console_keyboard(login); tokens=0; return;
    }
    if (!login && code == BTN_MODE) {
        tap(KEY_F12);
        return;
    }
    if (!login && desktop && code == BTN_NORTH) { tap(KEY_F11); return; }
    if (code == BTN_START) {
        if (!login && desktop && keyboard_visible) scan_key(KEY_F17);
        else tap(KEY_ENTER);
        tokens = 0; return;
    }
    if (code == BTN_SELECT) {
        if (!login && desktop) { tap(KEY_F10); tokens = 0; return; }
        if (login) {
            event(EV_KEY, KEY_LEFTCTRL, 1); tap(KEY_U);
            event(EV_KEY, KEY_LEFTCTRL, 0); event(EV_SYN, SYN_REPORT, 0);
        } else tap(KEY_ESC);
        tokens = 0; return;
    }
    if (!login && desktop && keyboard_visible) return;
    const char *s = button_token(code);
    if (!s) return;
    if (login) token(s);
    else switch (code) {
        case BTN_SOUTH: tap(KEY_A); break;
        case BTN_EAST: tap(KEY_B); break;
        case BTN_NORTH: tap(KEY_BACKSPACE); break;
        case BTN_WEST: tap(KEY_TAB); break;
        case BTN_TL: tap(KEY_PAGEUP); break;
        case BTN_TR: tap(KEY_PAGEDOWN); break;
    }
}

static void self_test(void) {
    testing = true;
    handle(EV_ABS, ABS_HAT0Y, -1, true);
    handle(EV_ABS, ABS_HAT0X, 1, true); /* diagonal contact: not a new press */
    handle(EV_ABS, ABS_HAT0Y, 0, true);
    handle(EV_ABS, ABS_HAT0X, 0, true); /* both axes must return to neutral */
    handle(EV_ABS, ABS_HAT0X, -1, true);
    handle(EV_KEY, BTN_EAST, 1, true);
    handle(EV_KEY, BTN_EAST, 0, true);
    handle(EV_KEY, BTN_SOUTH, 1, true);
    assert(!strcmp(test_text, "up,left,b,a"));
    handle(EV_KEY, BTN_START, 1, true); assert(tokens == 0);
    test_len = 0; test_text[0] = 0;
    handle(EV_KEY, BTN_SOUTH, 1, true); assert(!strcmp(test_text, "a"));
    handle(EV_KEY, BTN_SELECT, 1, true); assert(tokens == 0);
    test_len = 0; test_text[0] = 0;
    handle(EV_ABS, ABS_HAT0Y, -1, false);
    handle(EV_KEY, BTN_EAST, 1, false);
    assert(test_len == 0); /* shell navigation must not type password tokens */
    keyboard = 10; navigation = 11; desktop = keyboard_visible = true;
    hat_x = hat_y = 0;
    handle(EV_ABS, ABS_HAT0Y, -1, false);
    assert(test_key == KEY_F15 && test_device == navigation);
    handle(EV_KEY, BTN_START, 1, false);
    assert(test_key == KEY_F17 && test_device == navigation);
    handle(EV_KEY, BTN_SELECT, 1, false);
    assert(test_key == KEY_F10 && test_device == keyboard);
    handle(EV_KEY, BTN_MODE, 1, false);
    assert(test_key == KEY_F12 && test_device == keyboard);
    handle(EV_KEY, BTN_NORTH, 1, false);
    assert(test_key == KEY_F11 && test_device == keyboard);
    keyboard_visible = false;
    handle(EV_KEY, BTN_START, 1, false);
    assert(test_key == KEY_ENTER && test_device == keyboard);
    puts("PASS: login sequence, diagonals, physical A/B, menu keys, isolated stock-keyboard navigation");
}

static int create_keyboard(const char *name, unsigned product) {
    int fd = open("/dev/uinput", O_WRONLY | O_CLOEXEC);
    if (fd < 0) fail("open uinput");
    if (ioctl(fd, UI_SET_EVBIT, EV_KEY) < 0) fail("enable keyboard events");
    for (unsigned k = 1; k <= KEY_F24; k++)
        if (ioctl(fd, UI_SET_KEYBIT, k) < 0) fail("enable key");
    struct uinput_setup setup = {.id = {.bustype = BUS_VIRTUAL, .vendor = 0xfeed, .product = product}};
    snprintf(setup.name, sizeof setup.name, "%s", name);
    if (ioctl(fd, UI_DEV_SETUP, &setup) < 0 ||
        ioctl(fd, UI_DEV_CREATE) < 0) fail("create virtual keyboard");
    return fd;
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--self-test")) { self_test(); return 0; }
    if (argc == 2 && !strcmp(argv[1], "--login-state")) {
        printf("tty1_active=%d login_foreground=%d\n", on_console(), at_login()); return 0;
    }
    if (argc != 2) { fprintf(stderr, "usage: gadget-pad INPUT_DEVICE\n"); return 2; }
    int input = open(argv[1], O_RDONLY | O_CLOEXEC);
    if (input < 0) fail("open gamepad");
    struct input_id id;
    if (ioctl(input, EVIOCGID, &id) < 0) fail("read gamepad identity");
    if (id.vendor != 0x045e || id.product != 0x028e) {
        fprintf(stderr, "Unexpected gamepad identity; refusing input\n"); return 1;
    }
    keyboard = create_keyboard("Gadget console keyboard", 0x4750);
    navigation = create_keyboard("Gadget keyboard navigation", 0x4751);
    struct sigaction sa = {.sa_handler = stop};
    sigaction(SIGTERM, &sa, NULL); sigaction(SIGINT, &sa, NULL);
    bool previous_login = false, dropped = false;
    fprintf(stderr, "Controller ready; START Enter, SELECT clear/back\n");
    int result = 0;
    while (!stopping) {
        struct input_event e;
        ssize_t n = read(input, &e, sizeof e);
        if (n < 0 && errno == EINTR) continue;
        if (n != sizeof e) { fprintf(stderr, "Gamepad disconnected/read failed\n"); result = 1; break; }
        if (e.type == EV_SYN && e.code == SYN_DROPPED) { dropped = true; tokens = 0; continue; }
        if (dropped) { if (e.type == EV_SYN && e.code == SYN_REPORT) dropped = false; continue; }
        if (e.type != EV_KEY && e.type != EV_ABS) continue;
        if (!on_console()) { tokens = 0; continue; }
        desktop = keyboard_visible = false;
        bool login = at_login();
        if (login != previous_login) tokens = 0;
        previous_login = login;
        handle(e.type, e.code, e.value, login);
    }
    ioctl(keyboard, UI_DEV_DESTROY);
    ioctl(navigation, UI_DEV_DESTROY);
    close(navigation); close(keyboard); close(input);
    return result;
}
