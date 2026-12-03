package com.termux.terminal;

import android.graphics.Bitmap;

import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentMap;

/**
 * Four reusable ARGB buffers for the private {@code t=s} receiver, one pool per terminal session.
 *
 * <p>The patched mpv VO writes {@code frame_seq % 4} into the file name and {@code seq =
 * frame_seq + 1} into the frame header, so {@code (seq - 1) & 3} is its ring slot. Using the same
 * index here keeps the terminal's write buffer and the producer's ack in lockstep: the producer
 * cannot overwrite a slot until the presentation ack for that slot has been written.</p>
 *
 * <p>A slot is never rewritten while it still has an unacknowledged frame or while the renderer
 * may still be reading it. {@link TsSecureFile#isBitmapReusable} checks the pending ack and the
 * render generation, which is advanced once per presented frame by KittyLayerPainter. When no slot
 * is free the frame is error-acked and dropped instead of blocking the terminal thread; the
 * producer's existing ring wait then applies backpressure to itself. A size change discards the
 * pool without recycling bitmaps a placement may still be drawing.</p>
 */
final class KittyFramePool {

    private static final int SLOTS = 4;
    /** Reverse lookup lets the shared error paths leave pooled bitmaps alive. */
    private static final ConcurrentMap<Bitmap, KittyFramePool> OWNERS = new ConcurrentHashMap<>();

    private Bitmap[] mBitmaps;
    private int[][] mPixels;
    private int mWidth;
    private int mHeight;
    private final boolean[] mBusy = new boolean[SLOTS];
    private int mCreated;
    private int mBusyRejects;

    static final class Frame {
        final int slot;
        final Bitmap bitmap;
        final int[] pixels;
        private final KittyFramePool mOwner;

        private Frame(KittyFramePool owner, int slot, Bitmap bitmap, int[] pixels) {
            mOwner = owner;
            this.slot = slot;
            this.bitmap = bitmap;
            this.pixels = pixels;
        }

        /** Decode landed in a placement; the render generation now owns reuse timing. */
        void published() {
            mOwner.free(slot);
        }

        /** A decode or conversion failed: return the slot immediately, with an error ack already sent. */
        void abandon() {
            mOwner.free(slot);
        }
    }

    private void free(int slot) {
        synchronized (this) {
            mBusy[slot] = false;
        }
    }

    /** Returns null when the slot is busy or still on screen; the caller error-acks that frame. */
    Frame acquire(long seq, int width, int height, int uid) {
        final int slot = (int) ((seq - 1) & (SLOTS - 1));
        synchronized (this) {
            if (mBitmaps == null || width != mWidth || height != mHeight) reset(width, height, uid);
            if (mBusy[slot]) {
                mBusyRejects++;
                TsSecureFile.debug("pool busy slot=" + slot + " seq=" + seq);
                return null;
            }
            Bitmap bitmap = mBitmaps[slot];
            if (!TsSecureFile.isBitmapReusable(bitmap)) {
                mBusyRejects++;
                TsSecureFile.debug("pool held slot=" + slot + " seq=" + seq);
                return null;
            }
            mBusy[slot] = true;
            return new Frame(this, slot, bitmap, mPixels[slot]);
        }
    }

    private void reset(int width, int height, int uid) {
        if (mBitmaps != null) {
            for (Bitmap bitmap : mBitmaps) {
                if (bitmap == null) continue;
                // Unblock a producer still waiting for the old-size frame, but never recycle here:
                // its placement may be in the middle of a draw on the render thread.
                TsSecureFile.failAndUntrack(bitmap);
                TsSecureFile.forget(bitmap);
                OWNERS.remove(bitmap);
            }
        }
        mBitmaps = new Bitmap[SLOTS];
        mPixels = new int[SLOTS][];
        for (int i = 0; i < SLOTS; i++) {
            int[] pixels = new int[width * height];
            Bitmap bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
            if (bitmap == null) throw new OutOfMemoryError("t=s bitmap pool");
            bitmap.setPixels(pixels, 0, width, 0, 0, width, height);
            mBitmaps[i] = bitmap;
            mPixels[i] = pixels;
            OWNERS.put(bitmap, this);
            TsSecureFile.registerPooled(bitmap);
            mCreated++;
        }
        for (int i = 0; i < SLOTS; i++) mBusy[i] = false;
        mWidth = width;
        mHeight = height;
        TsSecureFile.debug("pool reset " + width + "x" + height
            + " created=" + mCreated + " busy=" + mBusyRejects + " uid=" + uid);
    }

    /** A bitmap from the pool must never be recycled; a normal decoded bitmap still is. */
    static void releaseBitmap(Bitmap bitmap) {
        if (bitmap == null) return;
        KittyFramePool owner = OWNERS.get(bitmap);
        if (owner == null) {
            bitmap.recycle();
            return;
        }
        // Keep the bitmap registered as pooled: it stays in the ring and later draws must still
        // stamp its generation. Only the stale draw timestamp is cleared.
        TsSecureFile.clearDrawn(bitmap);
        synchronized (owner) {
            for (int i = 0; i < SLOTS; i++) {
                if (owner.mBitmaps[i] == bitmap) {
                    owner.mBusy[i] = false;
                    break;
                }
            }
        }
    }
}
