/*
 * shm_bench.c — cross-process shared-memory transport benchmark for Android.
 *
 * Modes:
 *   base64   pipe + Base64 (the MPV fallback transport)
 *   file     private file + mmap(MAP_SHARED), opened independently by the child
 *   memfd    one memfd per frame, transferred with SCM_RIGHTS
 *   memfdring memfd ring of 3 slots with acquire/release sequencing
 *   ashmem   ASharedMemory ring of 3 slots (fixed size, ftruncate not used)
 *
 * The producer and the consumer are separate processes (fork). Every frame has
 * a header with a sequence number, a CLOCK_MONOTONIC timestamp and a checksum;
 * the consumer verifies the checksum and reports latency percentiles.
 *
 * Build (host, NDK r29):
 *   $NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android33-clang \
 *       -O2 -std=c11 -Wall -Wextra -o shm_bench shm_bench.c -ldl
 *
 * Usage:
 *   ./shm_bench <mode> <frame_bytes> <frames> [consumer_delay_us]
 *
 * Output: one JSON object with throughput, latency and integrity results.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <dlfcn.h>

#ifndef MFD_CLOEXEC
#define MFD_CLOEXEC 0x0001U
#define MFD_ALLOW_SEALING 0x0002U
#endif
#ifndef F_ADD_SEALS
#define F_ADD_SEALS 1033
#define F_SEAL_GROW 0x0004
#define F_SEAL_SHRINK 0x0002
#endif

#define MAX_FRAMES 20000
#define MAX_SLOTS 3

typedef struct {
    uint64_t seq;
    uint64_t t_ns;
    uint32_t size;
    uint32_t crc;
} frame_hdr;

typedef struct {
    _Atomic uint64_t prod;
    _Atomic uint64_t cons;
    uint32_t nslots;
    uint32_t slot_size;
} ring_hdr;

static uint64_t now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

static uint64_t fnv1a(const void *data, size_t n) {
    const uint8_t *p = data;
    uint64_t h = 1469598103934665603ull;
    for (size_t i = 0; i < n; i++) { h ^= p[i]; h *= 1099511628211ull; }
    return h;
}

static void fill_pattern(uint8_t *p, size_t n, uint64_t seq) {
    for (size_t i = 0; i < n; i++) p[i] = (uint8_t)(seq * 31u + i * 7u);
}

static int cmp_u64(const void *a, const void *b) {
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return x < y ? -1 : x > y;
}

static void report(const char *mode, size_t frame_bytes, int frames,
                   uint64_t elapsed_ns, uint64_t *lat, int lat_n,
                   int errors, uint64_t bytes) {
    qsort(lat, (size_t)lat_n, sizeof(uint64_t), cmp_u64);
    uint64_t p50 = lat_n ? lat[lat_n / 2] : 0;
    uint64_t p95 = lat_n ? lat[(int)(lat_n * 0.95)] : 0;
    uint64_t p99 = lat_n ? lat[(int)(lat_n * 0.99)] : 0;
    double secs = elapsed_ns / 1e9;
    printf("{\"mode\":\"%s\",\"frame_bytes\":%zu,\"frames\":%d,"
           "\"mbps\":%.2f,\"frame_us\":%.1f,\"p50_us\":%.1f,"
           "\"p95_us\":%.1f,\"p99_us\":%.1f,\"errors\":%d,"
           "\"bytes\":%llu,\"elapsed_ms\":%.1f}\n",
           mode, frame_bytes, frames,
           secs > 0 ? (bytes / 1048576.0) / secs : 0,
           frames > 0 ? (elapsed_ns / 1000.0) / frames : 0,
           p50 / 1000.0, p95 / 1000.0, p99 / 1000.0,
           errors, (unsigned long long)bytes, elapsed_ns / 1e6);
}

/* ---------------- Base64 ---------------- */

static const char b64[] =
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static size_t b64_encode(const uint8_t *in, size_t n, char *out) {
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

static int b64_val(char c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '+') return 62;
    if (c == '/') return 63;
    return -1;
}

static size_t b64_decode(const char *in, size_t n, uint8_t *out) {
    size_t o = 0;
    for (size_t i = 0; i + 3 < n; i += 4) {
        int a = b64_val(in[i]), b = b64_val(in[i + 1]);
        int c = in[i + 2] == '=' ? 0 : b64_val(in[i + 2]);
        int d = in[i + 3] == '=' ? 0 : b64_val(in[i + 3]);
        if (a < 0 || b < 0 || c < 0 || d < 0) return 0;
        uint32_t v = (uint32_t)a << 18 | (uint32_t)b << 12 | (uint32_t)c << 6 | (uint32_t)d;
        out[o++] = (v >> 16) & 0xff;
        if (in[i + 2] != '=') out[o++] = (v >> 8) & 0xff;
        if (in[i + 3] != '=') out[o++] = v & 0xff;
    }
    return o;
}

static ssize_t read_full(int fd, void *buf, size_t n) {
    size_t off = 0;
    while (off < n) {
        ssize_t r = read(fd, (uint8_t *)buf + off, n - off);
        if (r < 0) { if (errno == EINTR) continue; return -1; }
        if (r == 0) return (ssize_t)off;
        off += (size_t)r;
    }
    return (ssize_t)off;
}

static ssize_t write_full(int fd, const void *buf, size_t n) {
    size_t off = 0;
    while (off < n) {
        ssize_t r = write(fd, (const uint8_t *)buf + off, n - off);
        if (r < 0) { if (errno == EINTR) continue; return -1; }
        off += (size_t)r;
    }
    return (ssize_t)off;
}

static int mode_base64(size_t frame_bytes, int frames) {
    int sv[2];
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, sv) != 0) return 2;
    pid_t pid = fork();
    if (pid < 0) return 2;
    size_t enc_cap = (frame_bytes + 2) / 3 * 4 + 4;
    uint8_t *raw = malloc(frame_bytes);
    char *enc = malloc(enc_cap);

    if (pid == 0) { /* consumer */
        close(sv[0]);
        uint8_t *dec = malloc(frame_bytes + 16);
        uint64_t *lat = malloc(sizeof(uint64_t) * MAX_FRAMES);
        int n = 0, errs = 0;
        uint64_t start = now_ns();
        for (int i = 0; i < frames; i++) {
            uint32_t len;
            if (read_full(sv[1], &len, sizeof len) != (ssize_t)sizeof len) { errs++; break; }
            if (len > enc_cap || read_full(sv[1], enc, len) != (ssize_t)len) { errs++; break; }
            size_t got = b64_decode(enc, len, dec);
            frame_hdr h;
            memcpy(&h, dec, sizeof h);
            if (got != frame_bytes || (uint32_t)fnv1a(dec + sizeof h, frame_bytes - sizeof h) != h.crc
                || h.seq != (uint64_t)i) errs++;
            lat[n++] = now_ns() - h.t_ns;
            uint8_t ack = 1;
            write_full(sv[1], &ack, 1);
        }
        uint64_t elapsed = now_ns() - start;
        report("base64", frame_bytes, n, elapsed, lat, n, errs, (uint64_t)n * frame_bytes);
        fflush(stdout);
        close(sv[1]);
        _exit(errs ? 1 : 0);
    }
    close(sv[1]);
    for (int i = 0; i < frames; i++) {
        frame_hdr h = { .seq = (uint64_t)i, .t_ns = now_ns(),
                        .size = (uint32_t)frame_bytes, .crc = 0 };
        fill_pattern(raw + sizeof h, frame_bytes - sizeof h, (uint64_t)i);
        h.crc = (uint32_t)fnv1a(raw + sizeof h, frame_bytes - sizeof h);
        memcpy(raw, &h, sizeof h);
        uint32_t len = (uint32_t)b64_encode(raw, frame_bytes, enc);
        if (write_full(sv[0], &len, sizeof len) != (ssize_t)sizeof len) break;
        if (write_full(sv[0], enc, len) != (ssize_t)len) break;
        uint8_t ack;
        if (read_full(sv[0], &ack, 1) != 1) break;
    }
    close(sv[0]);
    int st = 0; waitpid(pid, &st, 0);
    free(raw); free(enc);
    return WIFEXITED(st) ? WEXITSTATUS(st) : 2;
}

/* ---------------- file + mmap ---------------- */

static int mode_file(size_t frame_bytes, int frames) {
    char path[128];
    snprintf(path, sizeof path, "/data/local/tmp/shmbench-%d.bin", (int)getpid());
    size_t total = frame_bytes;
    int fd = open(path, O_CREAT | O_EXCL | O_RDWR | O_CLOEXEC, 0600);
    if (fd < 0) { perror("open"); return 2; }
    /* Keep the name until the child opens it, then unlink. */
    if (ftruncate(fd, (off_t)total) != 0) { perror("ftruncate"); return 2; }

    int sv[2];
    socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, sv);
    pid_t pid = fork();
    if (pid < 0) return 2;
    if (pid == 0) {
        close(sv[0]); close(fd);
        uint8_t token;
        if (read_full(sv[1], &token, 1) != 1) _exit(2);
        int cfd = open(path, O_RDONLY | O_CLOEXEC);
        if (cfd < 0) _exit(2);
        uint8_t *map = mmap(NULL, total, PROT_READ, MAP_SHARED, cfd, 0);
        if (map == MAP_FAILED) { perror("child mmap"); _exit(2); }
        close(cfd);
        fprintf(stderr, "child mapped %zu\n", total);
        uint64_t *lat = malloc(sizeof(uint64_t) * MAX_FRAMES);
        int n = 0, errs = 0;
        uint64_t start = now_ns();
        for (int i = 0; i < frames; i++) {
            frame_hdr *h = (frame_hdr *)map;
            while (h->seq != (uint64_t)i + 1) usleep(50);
            __sync_synchronize();
            if (h->seq != (uint64_t)i + 1 || h->size != frame_bytes
                || (uint32_t)fnv1a(map + sizeof(frame_hdr), frame_bytes - sizeof(frame_hdr)) != h->crc)
                errs++;
            lat[n++] = now_ns() - h->t_ns;
            if (write_full(sv[1], "k", 1) != 1) break;
        }
        uint64_t elapsed = now_ns() - start;
        report("file", frame_bytes, n, elapsed, lat, n, errs, (uint64_t)n * frame_bytes);
        fflush(stdout);
        munmap(map, total);
        close(sv[1]);
        _exit(errs ? 1 : 0);
    }
    close(sv[1]);
    uint8_t *map = mmap(NULL, total, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (map == MAP_FAILED) { perror("parent mmap"); return 2; }
    write_full(sv[0], "s", 1);
    fprintf(stderr, "parent mapped %zu\n", total);
    if (map == MAP_FAILED) return 2;
    for (int i = 0; i < frames; i++) {
        frame_hdr *h = (frame_hdr *)map;
        fill_pattern(map + sizeof(frame_hdr), frame_bytes - sizeof(frame_hdr), (uint64_t)i);
        h->t_ns = now_ns();
        h->size = (uint32_t)frame_bytes;
        h->crc = (uint32_t)fnv1a(map + sizeof(frame_hdr), frame_bytes - sizeof(frame_hdr));
        __sync_synchronize();
        h->seq = (uint64_t)i + 1;
        if (i == 0) fprintf(stderr, "parent wrote seq 1\n");
        char ack;
        if (read_full(sv[0], &ack, 1) != 1) break;
    }
    munmap(map, total);
    close(sv[0]); close(fd);
    unlink(path);
    int st = 0; waitpid(pid, &st, 0);
    return WIFEXITED(st) ? WEXITSTATUS(st) : 2;
}

/* ---------------- memfd + SCM_RIGHTS ---------------- */

static int send_fd(int sock, int fd, const void *data, size_t len) {
    struct iovec iov = { .iov_base = (void *)data, .iov_len = len };
    char buf[CMSG_SPACE(sizeof(int))];
    struct msghdr msg = { .msg_iov = &iov, .msg_iovlen = 1,
                          .msg_control = buf, .msg_controllen = sizeof buf };
    memset(buf, 0, sizeof buf);
    struct cmsghdr *c = CMSG_FIRSTHDR(&msg);
    c->cmsg_level = SOL_SOCKET;
    c->cmsg_type = SCM_RIGHTS;
    c->cmsg_len = CMSG_LEN(sizeof(int));
    memcpy(CMSG_DATA(c), &fd, sizeof(int));
    return sendmsg(sock, &msg, MSG_NOSIGNAL) == (ssize_t)len ? 0 : -1;
}

static int recv_fd(int sock, void *data, size_t len) {
    struct iovec iov = { .iov_base = data, .iov_len = len };
    char buf[CMSG_SPACE(sizeof(int))];
    struct msghdr msg = { .msg_iov = &iov, .msg_iovlen = 1,
                          .msg_control = buf, .msg_controllen = sizeof buf };
    ssize_t r = recvmsg(sock, &msg, MSG_CMSG_CLOEXEC);
    if (r <= 0) return -1;
    struct cmsghdr *c = CMSG_FIRSTHDR(&msg);
    if (!c || c->cmsg_type != SCM_RIGHTS) return -1;
    int fd;
    memcpy(&fd, CMSG_DATA(c), sizeof fd);
    return fd;
}

static int memfd_new(size_t size) {
    int fd = (int)syscall(SYS_memfd_create, "shmbench", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    if (fd < 0) return -1;
    if (ftruncate(fd, (off_t)size) != 0) { close(fd); return -1; }
    fcntl(fd, F_ADD_SEALS, F_SEAL_GROW | F_SEAL_SHRINK);
    return fd;
}

static int mode_memfd(size_t frame_bytes, int frames) {
    int sv[2];
    socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, sv);
    pid_t pid = fork();
    if (pid < 0) return 2;
    if (pid == 0) {
        close(sv[0]);
        uint64_t *lat = malloc(sizeof(uint64_t) * MAX_FRAMES);
        int n = 0, errs = 0;
        uint64_t start = now_ns();
        for (int i = 0; i < frames; i++) {
            frame_hdr h;
            int fd = recv_fd(sv[1], &h, sizeof h);
            if (fd < 0) { fprintf(stderr, "memfd recv failed i=%d errno=%d\n", i, errno); errs++; break; }
            uint8_t *map = mmap(NULL, frame_bytes, PROT_READ, MAP_SHARED, fd, 0);
            if (map == MAP_FAILED) { fprintf(stderr, "memfd mmap failed i=%d errno=%d\n", i, errno); errs++; close(fd); break; }
            uint64_t got = fnv1a(map + sizeof h, frame_bytes - sizeof h);
            if (h.seq != (uint64_t)i || h.size != frame_bytes || (uint32_t)got != h.crc) {
                fprintf(stderr, "memfd bad i=%d seq=%llu size=%u crc=%u got=%llu\n",
                        i, (unsigned long long)h.seq, h.size, h.crc, (unsigned long long)got);
                errs++;
            }
            lat[n++] = now_ns() - h.t_ns;
            munmap(map, frame_bytes);
            close(fd);
            uint8_t ack = 1;
            write_full(sv[1], &ack, 1);
        }
        uint64_t elapsed = now_ns() - start;
        report("memfd", frame_bytes, n, elapsed, lat, n, errs, (uint64_t)n * frame_bytes);
        fflush(stdout);
        close(sv[1]);
        _exit(errs ? 1 : 0);
    }
    close(sv[1]);
    for (int i = 0; i < frames; i++) {
        int fd = memfd_new(frame_bytes);
        if (fd < 0) break;
        uint8_t *map = mmap(NULL, frame_bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
        if (map == MAP_FAILED) { close(fd); break; }
        frame_hdr h = { .seq = (uint64_t)i, .t_ns = now_ns(),
                        .size = (uint32_t)frame_bytes, .crc = 0 };
        fill_pattern(map + sizeof h, frame_bytes - sizeof h, (uint64_t)i);
        h.crc = (uint32_t)fnv1a(map + sizeof h, frame_bytes - sizeof h);
        memcpy(map, &h, sizeof h);
        munmap(map, frame_bytes);
        if (send_fd(sv[0], fd, &h, sizeof h) != 0) { close(fd); break; }
        close(fd);
        uint8_t ack;
        if (read_full(sv[0], &ack, 1) != 1) break;
    }
    close(sv[0]);
    int st = 0; waitpid(pid, &st, 0);
    return WIFEXITED(st) ? WEXITSTATUS(st) : 2;
}

/* ---------------- ring (memfd or ASharedMemory) ---------------- */

static int mode_ring(size_t frame_bytes, int frames, int delay_us, int use_ashmem) {
    size_t slot = (frame_bytes + 4095) & ~(size_t)4095;
    size_t total = sizeof(ring_hdr) + slot * MAX_SLOTS;
    int fd = -1;
    if (use_ashmem) {
        void *lib = dlopen("libandroid.so", RTLD_NOW);
        int (*create)(const char *, size_t) = lib ? (int (*)(const char *, size_t))
            dlsym(lib, "ASharedMemory_create") : NULL;
        if (create) fd = create("shmbench-ring", total);
    } else {
        fd = memfd_new(total);
    }
    if (fd < 0) { perror("ring alloc"); return 2; }

    int sv[2];
    socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, sv);
    pid_t pid = fork();
    if (pid < 0) return 2;
    if (pid == 0) {
        close(sv[0]);
        uint8_t token;
        int rfd = recv_fd(sv[1], &token, 1);
        if (rfd < 0) _exit(2);
        uint8_t *base = mmap(NULL, total, PROT_READ | PROT_WRITE, MAP_SHARED, rfd, 0);
        if (base == MAP_FAILED) _exit(2);
        close(rfd);
        ring_hdr *r = (ring_hdr *)base;
        uint64_t *lat = malloc(sizeof(uint64_t) * MAX_FRAMES);
        int n = 0, errs = 0;
        uint64_t ring_start = now_ns();
        for (int i = 0; i < frames; i++) {
            while (atomic_load_explicit(&r->prod, memory_order_acquire) <= (uint64_t)i) { }
            size_t off = sizeof(ring_hdr) + (size_t)(i % MAX_SLOTS) * slot;
            frame_hdr *h = (frame_hdr *)(base + off);
            uint64_t got = fnv1a(base + off + sizeof(frame_hdr), frame_bytes - sizeof(frame_hdr));
            if (h->seq != (uint64_t)i || h->size != frame_bytes || (uint32_t)got != h->crc) {
                fprintf(stderr, "ring bad i=%d seq=%llu size=%u crc=%u got=%llu\n",
                        i, (unsigned long long)h->seq, h->size, h->crc, (unsigned long long)got);
                errs++;
            }
            lat[n++] = now_ns() - h->t_ns;
            if (delay_us) usleep((useconds_t)delay_us);
            atomic_store_explicit(&r->cons, (uint64_t)i + 1, memory_order_release);
        }
        uint64_t elapsed = now_ns() - ring_start;
        report(use_ashmem ? "ashmem-ring" : "memfd-ring", frame_bytes, n, elapsed,
               lat, n, errs, (uint64_t)n * frame_bytes);
        fflush(stdout);
        munmap(base, total);
        close(sv[1]);
        _exit(errs ? 1 : 0);
    }
    close(sv[1]);
    uint8_t token = 1;
    send_fd(sv[0], fd, &token, 1);
    uint8_t *base = mmap(NULL, total, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (base == MAP_FAILED) return 2;
    close(fd);
    ring_hdr *r = (ring_hdr *)base;
    atomic_store(&r->prod, 0); atomic_store(&r->cons, 0);
    r->nslots = MAX_SLOTS; r->slot_size = (uint32_t)slot;

    uint64_t start = now_ns();
    for (int i = 0; i < frames; i++) {
        /* Backpressure: never overwrite a slot the consumer has not released. */
        while ((uint64_t)i - atomic_load_explicit(&r->cons, memory_order_acquire) >= MAX_SLOTS) { }
        size_t off = sizeof(ring_hdr) + (size_t)(i % MAX_SLOTS) * slot;
        frame_hdr *h = (frame_hdr *)(base + off);
        h->t_ns = now_ns();
        fill_pattern(base + off + sizeof(frame_hdr), frame_bytes - sizeof(frame_hdr), (uint64_t)i);
        h->size = (uint32_t)frame_bytes;
        h->crc = (uint32_t)fnv1a(base + off + sizeof(frame_hdr), frame_bytes - sizeof(frame_hdr));
        h->seq = (uint64_t)i;
        __sync_synchronize();
        atomic_store_explicit(&r->prod, (uint64_t)i + 1, memory_order_release);
    }
    while (atomic_load_explicit(&r->cons, memory_order_acquire) < (uint64_t)frames) { }
    uint64_t elapsed = now_ns() - start;
    printf("{\"mode\":\"%s-producer\",\"elapsed_ms\":%.1f}\n",
           use_ashmem ? "ashmem-ring" : "memfd-ring", elapsed / 1e6);
    munmap(base, total);
    close(sv[0]);
    int st = 0; waitpid(pid, &st, 0);
    return WIFEXITED(st) ? WEXITSTATUS(st) : 2;
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <base64|file|memfd|memfdring|ashmemring> "
                        "<frame_bytes> <frames> [delay_us]\n", argv[0]);
        return 2;
    }
    const char *mode = argv[1];
    size_t bytes = strtoull(argv[2], NULL, 0);
    int frames = atoi(argv[3]);
    int delay = argc > 4 ? atoi(argv[4]) : 0;
    if (bytes < sizeof(frame_hdr) + 4096 || frames < 1 || frames > MAX_FRAMES) return 2;
    if (!strcmp(mode, "base64")) return mode_base64(bytes, frames);
    if (!strcmp(mode, "file")) return mode_file(bytes, frames);
    if (!strcmp(mode, "memfd")) return mode_memfd(bytes, frames);
    if (!strcmp(mode, "memfdring")) return mode_ring(bytes, frames, delay, 0);
    if (!strcmp(mode, "ashmemring")) return mode_ring(bytes, frames, delay, 1);
    fprintf(stderr, "unknown mode %s\n", mode);
    return 2;
}
