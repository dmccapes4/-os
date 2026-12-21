/* Minimal DRM bring-up screen. Uses kernel ioctls and a stock PSF font.
 * No desktop, display server or render loop. --list never changes the display.
 */
#define _GNU_SOURCE
#include <drm.h>
#include <drm_mode.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

static void fail(const char *what) { perror(what); exit(1); }
static uint64_t pointer(void *p) { return (uintptr_t)p; }
static void *array(uint32_t n, size_t size) {
    if (n > 4096) { fprintf(stderr, "Unexpected DRM resource count\n"); exit(1); }
    void *p = calloc(n ? n : 1, size);
    if (!p) fail("calloc");
    return p;
}
static void text(uint8_t *pixels, uint32_t stride, uint32_t width, uint32_t height,
                 const unsigned char *font, unsigned fh, unsigned y, const char *s) {
    unsigned x = 28;
    for (; *s; s++, x += 16) {
        for (unsigned row = 0; row < fh; row++)
            for (unsigned col = 0; col < 8; col++)
                if (font[(unsigned char)*s * fh + row] & (0x80 >> col))
                    for (unsigned dy = 0; dy < 2; dy++)
                        for (unsigned dx = 0; dx < 2; dx++) {
                            unsigned px = x + col * 2 + dx, py = y + row * 2 + dy;
                            if (px < width && py < height)
                                *(uint32_t *)(pixels + py * stride + px * 4) = 0x00eeeeee;
                        }
    }
}
int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    int show = argc == 3 && !strcmp(argv[1], "--show");
    if (!show && !(argc == 2 && !strcmp(argv[1], "--list"))) {
        fprintf(stderr, "Usage: %s --list | --show PSF_FONT\n", argv[0]); return 2;
    }
    int fd = open("/dev/dri/card0", O_RDWR | O_CLOEXEC);
    if (fd < 0) fail("open DRM card");
    struct drm_mode_card_res r = {0};
    if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &r)) fail("get DRM resources");
    uint32_t *crtcs = array(r.count_crtcs, sizeof *crtcs);
    uint32_t *connectors = array(r.count_connectors, sizeof *connectors);
    r.crtc_id_ptr = pointer(crtcs); r.connector_id_ptr = pointer(connectors);
    r.count_fbs = r.count_encoders = 0;
    if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &r)) fail("read DRM resources");
    struct drm_mode_get_connector chosen = {0};
    struct drm_mode_modeinfo mode = {0};
    uint32_t crtc = 0;
    for (uint32_t i = 0; i < r.count_connectors; i++) {
        struct drm_mode_get_connector c = {.connector_id = connectors[i]};
        if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &c)) fail("query connector");
        struct drm_mode_modeinfo *modes = array(c.count_modes, sizeof *modes);
        uint32_t *encoders = array(c.count_encoders, sizeof *encoders);
        c.modes_ptr = pointer(modes); c.encoders_ptr = pointer(encoders); c.count_props = 0;
        if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &c)) fail("read connector");
        printf("Connector %u: connection=%u modes=%u encoders=%u\n",
               c.connector_id, c.connection, c.count_modes, c.count_encoders);
        for (uint32_t j = 0; j < c.count_modes; j++)
            printf("  %s %ux%u\n", modes[j].name, modes[j].hdisplay, modes[j].vdisplay);
        if (!chosen.connector_id && c.connection == 1 && c.count_modes && c.count_encoders) {
            struct drm_mode_get_encoder e = {.encoder_id = encoders[0]};
            if (ioctl(fd, DRM_IOCTL_MODE_GETENCODER, &e)) fail("read encoder");
            for (uint32_t j = 0; j < r.count_crtcs && j < 32; j++)
                if (e.possible_crtcs & (1u << j)) { crtc = crtcs[j]; break; }
            if (crtc) { chosen = c; mode = modes[0]; }
        }
        free(modes); free(encoders);
    }
    if (!show) return 0;
    if (!crtc) { fprintf(stderr, "No connected display with a usable CRTC\n"); return 1; }
    unsigned char header[4], font[256 * 32];
    unsigned fh = 0;
    FILE *f = fopen(argv[2], "rb");
    if (!f) fail("open PSF font");
    if (fread(header, 1, 4, f) != 4) fail("read font header");
    if (header[0] == 0x36 && header[1] == 0x04) {
        fh = header[3];
    } else if (!memcmp(header, "\x72\xb5\x4a\x86", 4)) {
        uint32_t h[7];
        if (fread(h, sizeof *h, 7, f) != 7 || h[0] || h[1] < 32 ||
            h[1] > 4096 || h[3] < 256 || h[6] != 8 || h[4] != h[5]) {
            fprintf(stderr, "Expected an 8-pixel-wide PSF2 console font\n"); return 1;
        }
        fh = h[5];
        if (fseek(f, h[1], SEEK_SET)) fail("seek font data");
    }
    if (!fh || fh > 32 || fread(font, fh, 256, f) != 256) {
        fprintf(stderr, "Expected a PSF console font with 256 glyphs\n"); return 1;
    }
    fclose(f);
    if (ioctl(fd, DRM_IOCTL_SET_MASTER, 0)) fail("acquire DRM display");
    struct drm_mode_create_dumb d = {.width = mode.hdisplay, .height = mode.vdisplay, .bpp = 32};
    if (ioctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &d)) fail("create display buffer");
    struct drm_mode_fb_cmd fb = {.width = d.width, .height = d.height,
        .pitch = d.pitch, .bpp = 32, .depth = 24, .handle = d.handle};
    if (ioctl(fd, DRM_IOCTL_MODE_ADDFB, &fb)) fail("register framebuffer");
    struct drm_mode_map_dumb map = {.handle = d.handle};
    if (ioctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &map)) fail("map display buffer");
    uint8_t *pixels = mmap(NULL, d.size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, map.offset);
    if (pixels == MAP_FAILED) fail("mmap display buffer");
    for (unsigned y = 0; y < d.height; y++)
        for (unsigned x = 0; x < d.width; x++)
            *(uint32_t *)(pixels + y * d.pitch + x * 4) = y < 150 ? 0x001793d1 : 0x00151a20;
    text(pixels, d.pitch, d.width, d.height, font, fh, 55, "ARCH LINUX ARM");
    text(pixels, d.pitch, d.width, d.height, font, fh, 210, "Native Linux on microSD");
    text(pixels, d.pitch, d.width, d.height, font, fh, 270, "USB SSH: 172.16.44.1");
    text(pixels, d.pitch, d.width, d.height, font, fh, 330, "Display bring-up screen");
    struct drm_mode_crtc set = {.set_connectors_ptr = pointer(&chosen.connector_id),
        .count_connectors = 1, .crtc_id = crtc, .fb_id = fb.fb_id, .mode_valid = 1, .mode = mode};
    if (ioctl(fd, DRM_IOCTL_MODE_SETCRTC, &set)) fail("enable display");
    printf("Linux display enabled: connector=%u crtc=%u %ux%u\n",
           chosen.connector_id, crtc, d.width, d.height);
    while (1) pause();
}
