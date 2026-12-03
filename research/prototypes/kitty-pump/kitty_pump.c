/*
 * kitty_pump.c — write Kitty graphics frames to a terminal to test display limits.
 *
 * Usage: kitty_pump WIDTH HEIGHT FRAMES IMAGE_ID FPS [CHUNK]
 *   IMAGE_ID 0 sends a=T with no i= (one new placement per frame, like mpv vo=kitty).
 *   IMAGE_ID >0 sends i=<id> every frame (the proposed mpv fix).
 *   FPS 0 means "as fast as the terminal accepts".
 *
 * The frame carries a moving white bar and a frame-dependent colour, so the screen
 * visibly changes while the pump runs. Progress goes to stderr; stdout is the APC
 * stream the terminal consumes.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static const char b64[] =
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static size_t encode(const uint8_t *in, size_t n, char *out) {
    size_t o = 0;
    for (size_t i = 0; i < n; i += 3) {
        uint32_t v = (uint32_t)in[i] << 16;
        if (i + 1 < n) v |= (uint32_t)in[i + 1] << 8;
        if (i + 2 < n) v |= in[i + 2];
        out[o++] = b64[(v >> 18) & 63];
        out[o++] = b64[(v >> 12) & 63];
        out[o++] = i + 1 < n ? b64[(v >> 6) & 63] : '=';
        out[o++] = i + 2 < n ? b64[v & 63] : '=';
    }
    return o;
}

static void put(const char *p, size_t n) {
    while (n) {
        ssize_t w = write(STDOUT_FILENO, p, n);
        if (w < 0) {
            if (errno == EINTR) continue;
            _exit(3);
        }
        p += w;
        n -= (size_t)w;
    }
}

static double now(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec / 1e9;
}

int main(int argc, char **argv) {
    if (argc != 6 && argc != 7) {
        fprintf(stderr, "usage: %s W H FRAMES IMAGE_ID FPS [CHUNK]\n", argv[0]);
        return 2;
    }
    int w = atoi(argv[1]), h = atoi(argv[2]);
    int frames = atoi(argv[3]);
    unsigned id = (unsigned)strtoul(argv[4], NULL, 0);
    double fps = atof(argv[5]);
    size_t chunk_max = argc == 7 ? (size_t)strtoul(argv[6], NULL, 0) : 4096;
    if (chunk_max < 512) chunk_max = 512;
    if (w < 16 || h < 16 || frames < 1) return 2;

    size_t rgb = (size_t)w * h * 3;
    uint8_t *buf = malloc(rgb);
    char *enc = malloc((rgb + 2) / 3 * 4 + 4);
    if (!buf || !enc) return 2;

    double start = now();
    for (int f = 0; f < frames; f++) {
        for (int y = 0; y < h; y++) {
            uint8_t *row = buf + (size_t)y * w * 3;
            for (int x = 0; x < w; x++) {
                int bar = (f * 4) % w;
                uint8_t r = (uint8_t)((x * 255) / w);
                uint8_t g = (uint8_t)((y * 255) / h);
                uint8_t b = (uint8_t)((f * 7) & 0xff);
                if (x >= bar && x < bar + 4) { r = g = b = 255; }
                row[x * 3] = r; row[x * 3 + 1] = g; row[x * 3 + 2] = b;
            }
        }
        size_t len = encode(buf, rgb, enc);
        size_t first = len > chunk_max ? chunk_max : len;
        char head[128];
        int n = snprintf(head, sizeof head,
                         "\033_Ga=T%s%u,f=24,s=%d,v=%d,C=1,q=2,m=%d;",
                         id ? ",i=" : (id ? "" : ""), id, w, h,
                         len > chunk_max ? 1 : 0);
        if (!id) {
            n = snprintf(head, sizeof head,
                         "\033_Ga=T,f=24,s=%d,v=%d,C=1,q=2,m=%d;", w, h,
                         len > chunk_max ? 1 : 0);
        }
        put(head, (size_t)n);
        put(enc, first);
        put("\033\\", 2);
        size_t off = first;
        while (off < len) {
            size_t chunk = len - off > chunk_max ? chunk_max : len - off;
            char cont[32];
            int cn = snprintf(cont, sizeof cont, "\033_Gm=%d;", off + chunk < len ? 1 : 0);
            put(cont, (size_t)cn);
            put(enc + off, chunk);
            put("\033\\", 2);
            off += chunk;
        }
        if ((f % 30) == 0) {
            double el = now() - start;
            fprintf(stderr, "frame %d %.2fs %.2ffps\n", f, el, el > 0 ? f / el : 0);
        }
        if (fps > 0) {
            double target = (f + 1) / fps;
            double el = now() - start;
            if (el < target) usleep((useconds_t)((target - el) * 1e6));
        }
    }
    double el = now() - start;
    fprintf(stderr, "done frames=%d seconds=%.3f fps=%.2f\n", frames, el, frames / el);
    return 0;
}
