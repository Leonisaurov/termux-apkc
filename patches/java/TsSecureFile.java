package com.termux.terminal;

import android.graphics.Bitmap;
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;

import java.io.File;
import java.io.FileDescriptor;
import java.io.InterruptedIOException;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;

/**
 * Secure reader for private {@code t=s} frame files.
 *
 * <p>Every check is made on the descriptor that is actually read, so a rename, symlink swap, FIFO
 * or truncation between validation and read cannot redirect the read. The file is read with
 * {@code pread}, never mapped: a producer that truncates a mapped file would raise SIGBUS in the
 * terminal. {@code O_NOFOLLOW} is required; when the platform does not expose it, {@code t=s} is
 * refused rather than opened unsafely.</p>
 *
 * <p>The caller does the cheap canonical-path check on the terminal thread. {@link #read} and the
 * ack write run on the decoder worker, and the success ack is deferred until the renderer calls
 * {@link #onFramePresented} after drawing the placement.</p>
 */
public final class TsSecureFile {

    public static final int OK = 0;
    public static final int ERR_UNSUPPORTED = 1;
    public static final int ERR_OPEN = 2;
    public static final int ERR_NOT_REGULAR = 3;
    public static final int ERR_OWNER = 4;
    public static final int ERR_SIZE = 5;
    public static final int ERR_IO = 6;

    /** Big-endian sentinel written to an ack when a frame was rejected before presentation. */
    public static final long ERROR_SEQ = -1L;

    private static final int MAX_PENDING = 64;
    private static final int MAX_OBSERVED = 64;
    private static final String FRAME_PREFIX = "kitty-frame";
    private static final String LOG_TAG = "TermuxTsSecure";
    /** A coalesced frame must release the producer's ring slot before it is reused (~133 ms at 60 fps). */
    private static final long ACK_TIMEOUT_MS = 120;
    private static final ScheduledExecutorService ACK_TIMEOUT = Executors.newSingleThreadScheduledExecutor(r -> {
        Thread thread = new Thread(r, "TermuxTsAckTimeout");
        thread.setDaemon(true);
        return thread;
    });

    /**
     * Diagnostics are off by default; enable with {@code adb shell setprop log.tag.TermuxTsSecure DEBUG}.
     */
    public static void debug(String message) {
        if (android.util.Log.isLoggable(LOG_TAG, android.util.Log.DEBUG))
            android.util.Log.d(LOG_TAG, message);
    }

    private static final Map<Bitmap, Pending> PENDING = new ConcurrentHashMap<>();
    /** Pool members only: keeps the draw bookkeeping bounded for non-pooled images. */
    private static final Set<Bitmap> POOLED = ConcurrentHashMap.newKeySet();
    /** Render generation of the last draw of each pooled bitmap, written on the render thread. */
    private static final Map<Bitmap, Long> LAST_DRAWN = new ConcurrentHashMap<>();
    private static final java.util.concurrent.atomic.AtomicLong RENDER_GENERATION =
        new java.util.concurrent.atomic.AtomicLong();
    private static final List<String> OBSERVED = new ArrayList<>();
    /** Last accepted t=s frame, stamped on the decoder worker and read by the vsync callback. */
    private static final java.util.concurrent.atomic.AtomicLong LAST_FRAME_AT_MS =
        new java.util.concurrent.atomic.AtomicLong(0L);
    /** Covers a 24 fps frame gap (~42 ms) with slack, so 5-refresh holds are not interrupted. */
    private static final long VIDEO_ACTIVE_MS = 600L;

    private TsSecureFile() {
    }

    /** Race-free video-activity flag for TerminalView's 120 Hz frame-pacing loop. */
    public static boolean isVideoActive() {
        long last = LAST_FRAME_AT_MS.get();
        return last != 0L && System.currentTimeMillis() - last < VIDEO_ACTIVE_MS;
    }

    /** Called once per accepted frame; publication is a single atomic write. */
    static void markFrameActivity() {
        LAST_FRAME_AT_MS.set(System.currentTimeMillis());
    }

    /** One tick per presented frame, from KittyLayerPainter.collect(). */
    public static void beginRenderFrame() {
        RENDER_GENERATION.incrementAndGet();
    }

    /** Register a bitmap owned by a KittyFramePool; other bitmaps are ignored by draw tracking. */
    static void registerPooled(Bitmap bitmap) {
        POOLED.add(bitmap);
    }

    /** Drop draw bookkeeping when a pool is discarded. Pending acks are resolved by the caller. */
    static void forget(Bitmap bitmap) {
        LAST_DRAWN.remove(bitmap);
        POOLED.remove(bitmap);
    }

    /** A pooled bitmap whose decode failed can be offered again on the next frame. */
    static void clearDrawn(Bitmap bitmap) {
        LAST_DRAWN.remove(bitmap);
    }

    /**
     * Whether a pooled bitmap can be rewritten now: no ack is outstanding, and the renderer has
     * finished at least two frames without drawing it. The two-frame margin covers a draw already
     * enqueued when the generation tick landed, so new pixels never tear a live presentation.
     */
    static boolean isBitmapReusable(Bitmap bitmap) {
        if (bitmap == null || bitmap.isRecycled()) return false;
        if (PENDING.containsKey(bitmap)) return false;
        Long drawn = LAST_DRAWN.get(bitmap);
        if (drawn == null) return true;
        return RENDER_GENERATION.get() - drawn >= 2;
    }

    private static final class Pending {
        final String path;
        final long seq;
        final int uid;
        volatile ScheduledFuture<?> timeout;

        Pending(String path, long seq, int uid) {
            this.path = path;
            this.seq = seq;
            this.uid = uid;
        }
    }

    /** Remove a pending ack and cancel its watchdog, returning it for resolution. */
    private static Pending resolve(Bitmap bitmap) {
        Pending pending = bitmap == null ? null : PENDING.remove(bitmap);
        if (pending != null && pending.timeout != null) pending.timeout.cancel(false);
        return pending;
    }

    /** The result of one secure read: an error code, the bytes, and the frame sequence number. */
    public static final class ReadResult {
        public final int code;
        public final byte[] bytes;
        public final long seq;

        ReadResult(int code, byte[] bytes, long seq) {
            this.code = code;
            this.bytes = bytes;
            this.seq = seq;
        }
    }

    /** {@code O_NOFOLLOW} is public API since 21; refuse {@code t=s} if it is ever unavailable. */
    public static boolean isAvailable() {
        return android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.LOLLIPOP
            && OsConstants.O_NOFOLLOW != 0 && OsConstants.O_CLOEXEC != 0;
    }

    /** Short reason for a rejected read, appended to the terminal's EINVAL reply. */
    public static String reason(int code) {
        switch (code) {
            case ERR_UNSUPPORTED: return "O_NOFOLLOW unavailable";
            case ERR_OPEN: return "open failed";
            case ERR_NOT_REGULAR: return "symlink, FIFO or device rejected";
            case ERR_OWNER: return "wrong owner or mode";
            case ERR_SIZE: return "size mismatch or short read";
            default: return "read error";
        }
    }

    /**
     * Open, validate and read exactly {@code expected} bytes from a private frame file.
     * No file is created and no name is followed. A short read is an error, never a partial frame.
     */
    public static ReadResult read(String path, long expected, int uid) {
        if (!isAvailable()) return new ReadResult(ERR_UNSUPPORTED, null, 0);
        if (expected < 8 || expected > 16 * 1024 * 1024) return new ReadResult(ERR_SIZE, null, 0);
        byte[] data = new byte[(int) expected];
        FileDescriptor fd = null;
        try {
            // O_NONBLOCK keeps a FIFO from parking the decoder worker on open(); fstat rejects it.
            fd = Os.open(path, OsConstants.O_RDONLY | OsConstants.O_CLOEXEC
                | OsConstants.O_NOFOLLOW | OsConstants.O_NONBLOCK, 0);
            StructStat st = Os.fstat(fd);
            if ((st.st_mode & OsConstants.S_IFMT) != OsConstants.S_IFREG)
                return new ReadResult(ERR_NOT_REGULAR, null, 0);
            if (st.st_uid != uid || (st.st_mode & 077) != 0)
                return new ReadResult(ERR_OWNER, null, 0);
            if (st.st_size != expected)
                return new ReadResult(ERR_SIZE, null, 0);
            int offset = 0;
            while (offset < data.length) {
                int count;
                try {
                    count = Os.pread(fd, data, offset, data.length - offset, offset);
                } catch (InterruptedIOException e) {
                    count = e.bytesTransferred;
                }
                if (count <= 0) return new ReadResult(ERR_SIZE, null, 0);
                offset += count;
            }
            long seq = 0;
            for (int i = 0; i < 8; i++) seq = (seq << 8) | (data[i] & 0xffL);
            return new ReadResult(OK, data, seq);
        } catch (ErrnoException e) {
            return new ReadResult(mapErrno(e.errno), null, 0);
        } finally {
            close(fd);
        }
    }

    /**
     * Write a big-endian sequence number to the sibling ack file. The ack is opened with
     * {@code O_NOFOLLOW} and validated on its own descriptor: a symlink at the ack name cannot
     * make the terminal write into somebody else's file.
     */
    public static int writeAck(String path, long seq, int uid) {
        if (!isAvailable()) return ERR_UNSUPPORTED;
        FileDescriptor fd = null;
        try {
            fd = Os.open(path + ".ack", OsConstants.O_WRONLY | OsConstants.O_CLOEXEC
                | OsConstants.O_NOFOLLOW | OsConstants.O_NONBLOCK, 0);
            StructStat st = Os.fstat(fd);
            if ((st.st_mode & OsConstants.S_IFMT) != OsConstants.S_IFREG) return ERR_NOT_REGULAR;
            if (st.st_uid != uid || (st.st_mode & 077) != 0) return ERR_OWNER;
            if (st.st_size != 8) return ERR_SIZE;
            byte[] bytes = new byte[8];
            for (int i = 7; i >= 0; i--) {
                bytes[i] = (byte) (seq & 0xff);
                seq >>>= 8;
            }
            int offset = 0;
            while (offset < bytes.length) {
                int count;
                try {
                    count = Os.pwrite(fd, bytes, offset, bytes.length - offset, offset);
                } catch (InterruptedIOException e) {
                    count = e.bytesTransferred;
                }
                if (count <= 0) return ERR_IO;
                offset += count;
            }
            return OK;
        } catch (ErrnoException e) {
            return mapErrno(e.errno);
        } finally {
            close(fd);
        }
    }

    /** Remember a frame whose success ack must wait until its bitmap has been drawn. */
    public static void track(Bitmap bitmap, String path, long seq, int uid) {
        if (bitmap == null) {
            writeAck(path, ERROR_SEQ, uid);
            return;
        }
        markFrameActivity();
        // The vsync loop keeps only the newest frame: once a newer frame targets the same ack
        // slot, an older pending frame can no longer be drawn. Release that slot now (with its
        // own sequence, not an error) instead of letting the watchdog stall the producer's ring.
        for (Map.Entry<Bitmap, Pending> entry : PENDING.entrySet()) {
            Pending older = entry.getValue();
            if (!older.path.equals(path) || older.seq >= seq) continue;
            if (!PENDING.remove(entry.getKey(), older)) continue;
            if (older.timeout != null) older.timeout.cancel(false);
            int code = writeAck(older.path, older.seq, older.uid);
            debug(code == OK ? "superseded ack seq=" + older.seq
                             : "superseded ack reject code=" + code);
        }
        // Defensive: pooled bitmaps are reused by identity. A stale entry must ack its own frame
        // before being overwritten, otherwise that producer would wait until its watchdog expires.
        Pending stale = PENDING.remove(bitmap);
        if (stale != null) {
            if (stale.timeout != null) stale.timeout.cancel(false);
            writeAck(stale.path, stale.seq, stale.uid);
        }
        Pending pending = new Pending(path, seq, uid);
        PENDING.put(bitmap, pending);
        pending.timeout = ACK_TIMEOUT.schedule(() -> {
            if (PENDING.get(bitmap) == pending) releaseCoalesced(bitmap);
        }, ACK_TIMEOUT_MS, TimeUnit.MILLISECONDS);
        while (PENDING.size() > MAX_PENDING) {
            Iterator<Map.Entry<Bitmap, Pending>> it = PENDING.entrySet().iterator();
            if (!it.hasNext()) break;
            Map.Entry<Bitmap, Pending> oldest = it.next();
            it.remove();
            if (oldest.getValue().timeout != null) oldest.getValue().timeout.cancel(false);
            writeAck(oldest.getValue().path, ERROR_SEQ, oldest.getValue().uid);
        }
    }

    /**
     * Presentation fence: the renderer calls this after its draw (Canvas) or fence (GLES). This is
     * the extension point for a future GLES renderer; the ack is written only from here on success.
     */
    public static void onFramePresented(Bitmap bitmap) {
        if (bitmap != null && POOLED.contains(bitmap))
            LAST_DRAWN.put(bitmap, RENDER_GENERATION.get());
        Pending pending = resolve(bitmap);
        if (pending == null) return;
        int code = writeAck(pending.path, pending.seq, pending.uid);
        debug(code == OK ? "ack ok seq=" + pending.seq : "ack reject code=" + code);
    }

    /**
     * A frame the vsync loop coalesced away was accepted but never drawn. It still owns a ring
     * slot, so release it with its own sequence number (not an error): a drop is not a bad frame.
     */
    private static void releaseCoalesced(Bitmap bitmap) {
        Pending pending = resolve(bitmap);
        if (pending == null) return;
        int code = writeAck(pending.path, pending.seq, pending.uid);
        debug(code == OK ? "coalesced ack seq=" + pending.seq
                         : "coalesced ack reject code=" + code);
    }

    /** A decode or placement failure must never leave the producer waiting for an ack forever. */
    public static void failAndUntrack(Bitmap bitmap) {
        Pending pending = resolve(bitmap);
        if (pending == null) return;
        int code = writeAck(pending.path, ERROR_SEQ, pending.uid);
        debug("error ack seq=" + pending.seq + " code=" + code);
    }

    /** Error-ack every frame still pending when the session ends or is reconfigured. */
    public static void clearPending() {
        LAST_FRAME_AT_MS.set(0L);
        for (Map.Entry<Bitmap, Pending> entry : PENDING.entrySet()) {
            if (entry.getValue().timeout != null) entry.getValue().timeout.cancel(false);
            writeAck(entry.getValue().path, ERROR_SEQ, entry.getValue().uid);
        }
        PENDING.clear();
    }

    /** Remember a frame file this session actually read, for bounded cleanup on teardown. */
    public static void observe(String path) {
        synchronized (OBSERVED) {
            if (!OBSERVED.contains(path)) OBSERVED.add(path);
            while (OBSERVED.size() > MAX_OBSERVED) OBSERVED.remove(0);
        }
    }

    /**
     * Remove only files this session observed, that still resolve to their original canonical path,
     * are regular, owned by this uid, mode 0600 and named with the producer's frame prefix. Never
     * scan a directory and never touch a file that was not read by this session.
     */
    public static void cleanupOrphans() {
        clearPending();
        int uid = android.os.Process.myUid();
        synchronized (OBSERVED) {
            for (String path : OBSERVED) {
                try {
                    File file = new File(path).getCanonicalFile();
                    if (!file.getCanonicalPath().equals(path)) continue;
                    if (!file.getName().startsWith(FRAME_PREFIX)) continue;
                    FileDescriptor fd = Os.open(path,
                        OsConstants.O_RDONLY | OsConstants.O_CLOEXEC | OsConstants.O_NOFOLLOW, 0);
                    try {
                        StructStat st = Os.fstat(fd);
                        if ((st.st_mode & OsConstants.S_IFMT) != OsConstants.S_IFREG
                            || st.st_uid != uid || (st.st_mode & 077) != 0) continue;
                    } finally {
                        close(fd);
                    }
                    Os.remove(path);
                    Os.remove(path + ".ack");
                } catch (Exception ignored) {
                    // A producer may have removed the file already; cleanup is best effort.
                }
            }
            OBSERVED.clear();
        }
    }

    private static int mapErrno(int errno) {
        if (errno == OsConstants.ELOOP || errno == OsConstants.EACCES
            || errno == OsConstants.EPERM || errno == OsConstants.ENOTDIR) return ERR_NOT_REGULAR;
        if (errno == OsConstants.ENOENT) return ERR_OPEN;
        return ERR_IO;
    }

    private static void close(FileDescriptor fd) {
        if (fd == null) return;
        try {
            Os.close(fd);
        } catch (ErrnoException ignored) {
            // Nothing useful to do while unloading a frame.
        }
    }
}
