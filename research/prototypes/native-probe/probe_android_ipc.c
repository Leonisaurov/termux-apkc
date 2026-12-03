/*
 * probe_android_ipc.c — Android shared-memory / IPC capability probe.
 *
 * Compiled with the NDK for arm64-v8a and executed on the physical device.
 * It reports what Bionic actually exposes at runtime, not what headers imply.
 *
 * Build:
 *   $NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android33-clang \
 *       -O2 -Wall -o probe_android_ipc probe_android_ipc.c -ldl
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <sys/ioctl.h>
#include <string.h>
#include <errno.h>
#include <unistd.h>
#include <fcntl.h>
#include <dlfcn.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/ipc.h>
#include <sys/shm.h>
#include <sys/prctl.h>

#ifndef MFD_CLOEXEC
#define MFD_CLOEXEC 0x0001U
#define MFD_ALLOW_SEALING 0x0002U
#endif
#ifndef F_ADD_SEALS
#define F_ADD_SEALS 1033
#define F_GET_SEALS 1034
#define F_SEAL_SEAL 0x0001
#define F_SEAL_SHRINK 0x0002
#define F_SEAL_GROW 0x0004
#define F_SEAL_WRITE 0x0008
#define F_SEAL_FUTURE_WRITE 0x0010
#endif

typedef int (*memfd_create_fn)(const char *, unsigned int);
typedef int (*ashmem_create_fn)(const char *, size_t);
typedef int (*ashmem_set_prot_fn)(int, int);
typedef int (*ashm_create_fn)(const char *, size_t);
typedef int (*ashm_set_prot_fn)(int, int);
typedef int (*ashm_pin_fn)(int);
typedef int (*ashm_unpin_fn)(int);
typedef int (*ashbuffer_create_fn)(const char *, uint64_t *);
typedef int (*ashbuffer_valid_fn)(int);
typedef int (*ashbuffer_set_prot_fn)(int, int);
typedef int (*ashbuffer_set_size_fn)(int, uint64_t);
typedef int (*ashbuffer_pin_fn)(int);
typedef int (*ashbuffer_unpin_fn)(int);
typedef int *(*ashbuffer_acquire_fn)(int);
typedef void (*ashbuffer_release_fn)(int *);
typedef int (*ahb_allocate_fn)(void *, void *);
typedef void (*ahb_describe_fn)(void *, void *);
typedef void (*ahb_release_fn)(void *);
typedef int (*ahb_send_fn)(void *, int);
typedef void *(*ahb_recv_fn)(int);

static void report(const char *name, int ok, const char *detail) {
    printf("%-28s %-4s %s\n", name, ok ? "OK" : "NO", detail ? detail : "");
}

static int probe_memfd(void) {
    int fd = -1;
    const char *how = "syscall(SYS_memfd_create)";
    memfd_create_fn fn = (memfd_create_fn)dlsym(RTLD_DEFAULT, "memfd_create");
    if (fn) {
        fd = fn("probe-memfd", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    } else {
        fd = (int)syscall(SYS_memfd_create, "probe-memfd", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    }
    if (fd < 0) {
        char buf[128];
        snprintf(buf, sizeof buf, "errno=%d (%s)", errno, strerror(errno));
        report("memfd_create", 0, buf);
        return 0;
    }
    int seals = fcntl(fd, F_GET_SEALS);
    char detail[256];
    if (seals < 0) {
        snprintf(detail, sizeof detail, "fd=%d (via %s); F_GET_SEALS errno=%d", fd, how, errno);
        report("memfd_create", 1, detail);
        close(fd);
        return 0;
    }
    int grow = fcntl(fd, F_ADD_SEALS, F_SEAL_GROW | F_SEAL_SHRINK);
    int seal_ok = grow == 0;
    snprintf(detail, sizeof detail, "fd=%d (via %s); initial seals=0x%x; add GROW|SHRINK=%s",
             fd, how, seals, seal_ok ? "ok" : strerror(errno));
    report("memfd_create+seals", seal_ok, detail);
    close(fd);
    return seal_ok;
}

static void probe_shm_open(void) {
    /* Bionic has no shm_open declaration; resolve dynamically to see if a
     * vendor libc or compatibility shim provides it. */
    void *sym = dlsym(RTLD_DEFAULT, "shm_open");
    void *unsym = dlsym(RTLD_DEFAULT, "shm_unlink");
    char detail[128];
    snprintf(detail, sizeof detail, "shm_open=%p shm_unlink=%p", sym, unsym);
    report("posix shm_open", sym && unsym, detail);
}

static void probe_sysv_shm(void) {
    int id = shmget(IPC_PRIVATE, 4096, IPC_CREAT | 0600);
    if (id < 0) {
        char buf[128];
        snprintf(buf, sizeof buf, "shmget errno=%d (%s)", errno, strerror(errno));
        report("System V shmget", 0, buf);
        return;
    }
    void *p = shmat(id, NULL, 0);
    int ok = p != (void *)-1;
    if (ok) {
        memset(p, 0x5a, 4096);
        shmdt(p);
    }
    shmctl(id, IPC_RMID, NULL);
    char buf[128];
    snprintf(buf, sizeof buf, "id=%d shmat=%s", id, ok ? "ok" : "fail");
    report("System V shm", ok, buf);
}

static void probe_ashmem(void) {
    int fd = open("/dev/ashmem", O_RDWR | O_CLOEXEC);
    if (fd < 0) {
        char buf[128];
        snprintf(buf, sizeof buf, "open errno=%d (%s)", errno, strerror(errno));
        report("/dev/ashmem", 0, buf);
    } else {
        char name[64] = "probe";
        (void)ioctl(fd, 0x40087703 /* ASHMEM_SET_NAME */, name);
        (void)ioctl(fd, 0x40087704 /* ASHMEM_SET_SIZE */, 4096);
        char buf[96];
        snprintf(buf, sizeof buf, "fd=%d usable", fd);
        report("/dev/ashmem", 1, buf);
        close(fd);
    }

    void *lib = dlopen("libandroid.so", RTLD_NOW);
    if (!lib) {
        report("libandroid.so", 0, dlerror());
        return;
    }
    ashmem_create_fn c = (ashmem_create_fn)dlsym(lib, "ASharedMemory_create");
    ashmem_set_prot_fn s = (ashmem_set_prot_fn)dlsym(lib, "ASharedMemory_setProt");
    char buf[160];
    snprintf(buf, sizeof buf, "ASharedMemory_create=%p setProt=%p", (void *)c, (void *)s);
    report("ASharedMemory (libandroid)", c != NULL, buf);

    if (c) {
        int afd = c("probe-ashmem", 4096);
        if (afd < 0) {
            snprintf(buf, sizeof buf, "create errno=%d (%s)", errno, strerror(errno));
            report("ASharedMemory_create", 0, buf);
        } else {
            void *m = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, afd, 0);
            int ok = m != MAP_FAILED;
            if (ok) { memset(m, 0x33, 4096); munmap(m, 4096); }
            /* ftruncate on an ASharedMemory fd is expected to fail */
            int tr = ftruncate(afd, 8192);
            snprintf(buf, sizeof buf, "fd=%d mmap=%s ftruncate(8192)=%d errno=%d",
                     afd, ok ? "ok" : "fail", tr, errno);
            report("ASharedMemory use", ok, buf);
            close(afd);
        }
    }

    ahb_allocate_fn alloc = (ahb_allocate_fn)dlsym(lib, "AHardwareBuffer_allocate");
    ahb_describe_fn describe = (ahb_describe_fn)dlsym(lib, "AHardwareBuffer_describe");
    ahb_release_fn release = (ahb_release_fn)dlsym(lib, "AHardwareBuffer_release");
    ahb_send_fn send = (ahb_send_fn)dlsym(lib, "AHardwareBuffer_sendHandleToUnixSocket");
    ahb_recv_fn recv = (ahb_recv_fn)dlsym(lib, "AHardwareBuffer_recvHandleFromUnixSocket");
    snprintf(buf, sizeof buf, "allocate=%p describe=%p send=%p recv=%p",
             (void *)alloc, (void *)describe, (void *)send, (void *)recv);
    report("AHardwareBuffer", alloc && describe && send && recv, buf);
    if (alloc && describe && release) {
        /* AHardwareBuffer_Desc: width,height,layers,format,usage,stride,rfu0[2] */
        struct { uint32_t w, h, layers, format; uint64_t usage; uint32_t stride, rfu0, rfu1; uint64_t rfu2; } desc;
        memset(&desc, 0, sizeof desc);
        desc.w = 64; desc.h = 64; desc.layers = 1; desc.format = 1; /* RGBA_8888 */
        desc.usage = 0x1 | 0x2 | 0x40 | 0x100; /* CPU_READ|CPU_WRITE|GPU_SAMPLED|COMPOSER */
        void *ahb = NULL;
        int r = alloc(&desc, &ahb);
        if (r == 0 && ahb) {
            struct { uint32_t w, h, layers, format; uint64_t usage; uint32_t stride, rfu0, rfu1; uint64_t rfu2; } out;
            memset(&out, 0, sizeof out);
            describe(ahb, &out);
            snprintf(buf, sizeof buf, "allocate ok %ux%u fmt=%u usage=0x%llx stride=%u",
                     out.w, out.h, out.format, (unsigned long long)out.usage, out.stride);
            report("AHardwareBuffer alloc", 1, buf);
            release(ahb);
        } else {
            snprintf(buf, sizeof buf, "allocate ret=%d", r);
            report("AHardwareBuffer alloc", 0, buf);
        }
    }
}

static void probe_scm_rights(void) {
    int sv[2];
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, sv) != 0) {
        report("socketpair(AF_UNIX)", 0, strerror(errno));
        return;
    }
    memfd_create_fn fn = (memfd_create_fn)dlsym(RTLD_DEFAULT, "memfd_create");
    int fd = fn ? fn("probe-scm", MFD_CLOEXEC) : (int)syscall(SYS_memfd_create, "probe-scm", MFD_CLOEXEC);
    if (fd < 0) { report("SCM_RIGHTS", 0, "no memfd"); close(sv[0]); close(sv[1]); return; }
    if (ftruncate(fd, 65536) != 0) { /* ignore */ }
    char data[8] = "hello";
    struct iovec iov = { .iov_base = data, .iov_len = sizeof data };
    char cbuf[CMSG_SPACE(sizeof(int))];
    memset(cbuf, 0, sizeof cbuf);
    struct msghdr msg = {0};
    msg.msg_iov = &iov; msg.msg_iovlen = 1;
    msg.msg_control = cbuf; msg.msg_controllen = sizeof cbuf;
    struct cmsghdr *cmsg = CMSG_FIRSTHDR(&msg);
    cmsg->cmsg_level = SOL_SOCKET;
    cmsg->cmsg_type = SCM_RIGHTS;
    cmsg->cmsg_len = CMSG_LEN(sizeof(int));
    memcpy(CMSG_DATA(cmsg), &fd, sizeof(int));

    ssize_t sent = sendmsg(sv[0], &msg, 0);
    char rdata[8];
    struct iovec riov = { .iov_base = rdata, .iov_len = sizeof rdata };
    char rcbuf[CMSG_SPACE(sizeof(int))];
    struct msghdr rmsg = {0};
    rmsg.msg_iov = &riov; rmsg.msg_iovlen = 1;
    rmsg.msg_control = rcbuf; rmsg.msg_controllen = sizeof rcbuf;
    ssize_t got = recvmsg(sv[1], &rmsg, MSG_CMSG_CLOEXEC);
    int newfd = -1;
    if (got > 0) {
        struct cmsghdr *rc = CMSG_FIRSTHDR(&rmsg);
        if (rc && rc->cmsg_level == SOL_SOCKET && rc->cmsg_type == SCM_RIGHTS)
            memcpy(&newfd, CMSG_DATA(rc), sizeof(int));
    }
    struct stat st;
    int usable = newfd >= 0 && fstat(newfd, &st) == 0;
    char buf[160];
    snprintf(buf, sizeof buf, "sent=%zd got=%zd newfd=%d size=%lld cloexec=%d",
             sent, got, newfd, usable ? (long long)st.st_size : -1LL,
             newfd >= 0 ? (fcntl(newfd, F_GETFD) & FD_CLOEXEC) != 0 : -1);
    report("SCM_RIGHTS + MSG_CMSG_CLOEXEC", usable, buf);
    if (newfd >= 0) close(newfd);
    close(fd); close(sv[0]); close(sv[1]);
}

static void probe_files_mmap(void) {
    char path[256];
    snprintf(path, sizeof path, "/data/local/tmp/probe-pages-%d", (int)getpid());
    int fd = open(path, O_CREAT | O_EXCL | O_RDWR | O_CLOEXEC, 0600);
    if (fd < 0) { report("private file mmap", 0, strerror(errno)); return; }
    unlink(path); /* anonymous-until-close semantics for the name */
    if (ftruncate(fd, 8 * 1024 * 1024) != 0) { report("ftruncate", 0, strerror(errno)); close(fd); return; }
    void *p = mmap(NULL, 8 * 1024 * 1024, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    int ok = p != MAP_FAILED;
    if (ok) { memset(p, 0xa5, 8 * 1024 * 1024); msync(p, 8 * 1024 * 1024, MS_ASYNC); munmap(p, 8 * 1024 * 1024); }
    char buf[128];
    snprintf(buf, sizeof buf, "8MiB MAP_SHARED=%s", ok ? "ok" : "fail");
    report("private file + mmap", ok, buf);
    close(fd);
}

static void probe_media(void) {
    void *lib = dlopen("libmediandk.so", RTLD_NOW);
    if (!lib) { report("libmediandk.so", 0, dlerror()); return; }
    void *ndk = dlsym(lib, "AMediaCodec_createDecoderByType");
    void *fmt = dlsym(lib, "AMediaFormat_new");
    void *buf = dlsym(lib, "AMediaCodec_getOutputBuffer");
    char detail[192];
    snprintf(detail, sizeof detail, "createDecoder=%p AMediaFormat_new=%p getOutputBuffer=%p",
             ndk, fmt, buf);
    report("Android Media NDK", ndk && fmt, detail);
    dlclose(lib);
}

int main(void) {
    printf("probe_android_ipc pid=%d uid=%d\n", (int)getpid(), (int)getuid());
    probe_shm_open();
    probe_memfd();
    probe_sysv_shm();
    probe_ashmem();
    probe_scm_rights();
    probe_files_mmap();
    probe_media();
    return 0;
}
