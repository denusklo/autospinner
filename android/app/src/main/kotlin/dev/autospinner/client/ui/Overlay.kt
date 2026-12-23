package dev.autospinner.client.ui

import android.content.Context
import android.graphics.PixelFormat
import android.os.Handler
import android.os.Looper
import android.view.Choreographer
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.view.WindowManager.LayoutParams
import dev.autospinner.client.net.Fault
import dev.autospinner.client.session.PhoneClock
import dev.autospinner.client.session.Tap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * The two windows: the bar below the board, and the path above it, which takes no touch and exists only while there is something to draw.
 *
 * How the worker knows that the display shows a change: Android calls back when the frame with the change has gone to the display queue (`registerFrameCommitCallback`), and then [FRAMES] frames of the display pass
 * (`Choreographer`), so the queue has been read. No callback in [LIMIT_MS] is an exception, and then there is no picture and no touch.
 * To hide for a picture, the bar draws nothing (alpha 0). The window itself stays, and Stop takes taps also while the bar cannot be seen.
 *
 * For a move ([away]) both windows are removed. A window that is there, also one that draws nothing, makes Android mark each touch of the game as "a window covers a part of this one"; the touch of
 * the tools has no such mark. Android removes the window during the call, without an animation, but it tells the input system on the way of the next frames of the display, and it has no call that
 * says when this is done. So [away] waits [AWAY_FRAMES] frames of the display after the removal. Emulator, Android 10: with 0 or 1 frame 9 of 24 touches still had the mark, with 2 frames 0 of 12,
 * with 3 frames 0 of 72. The phone can need more: when the number is too small, the touch has the mark of a covered window, as each touch had while the bar stayed.
 *
 * Real fingers ([Fingers]): the bar asks Android for each touch that begins outside of it (`FLAG_WATCH_OUTSIDE_TOUCH`). During a move the bar is away, so a third window does the same: the
 * watcher, 1 x 1 pixel, at the first column OUTSIDE the screen. It draws nothing and takes no touch. Android marks a touch as covered only for a window whose frame overlaps the touched window,
 * and this one does not (emulator, Android 10: no mark in 36 of 36 moves, and the watcher saw the DOWN of each of them). It stays from [open] to [close].
 */
class Overlay(context: Context, private val fingers: Fingers, onTap: (Tap) -> Unit, onSpeed: () -> Unit) : Windows {
    private val main = Handler(Looper.getMainLooper())
    private val manager = context.getSystemService(WindowManager::class.java)
    private val bar = BarView(context, fingers, PhoneClock, onTap, onSpeed)
    private val path = PathView(context)
    private val watcher = object : View(context) {
        override fun dispatchTouchEvent(e: MotionEvent): Boolean {
            if (e.actionMasked == MotionEvent.ACTION_OUTSIDE) fingers.outside(e.deviceId)
            return false
        }
    }

    // the main thread only
    private var open = false
    private var barThere = false
    private var pathThere = false

    /** Main thread. [ready]: the window is there. */
    fun open(ready: () -> Unit) {
        open = true
        manager.addView(watcher, place("autospinner watcher", 0, 1, LayoutParams.FLAG_NOT_TOUCHABLE or LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH).apply {
            x = Place.WIDTH
            width = 1
        })
        addBar()
        attached(bar, ready)
    }

    /** Main thread. Every later [show], [hide] and [away] is an exception. */
    fun close() {
        if (!open) return
        open = false
        removePath()
        removeBar()
        manager.removeViewImmediate(watcher)
    }

    override fun show(bar: Bar, drawing: Drawing?) = onDisplay {
        this.bar.set(bar)
        path.set(drawing)
    }

    override fun hide() = onDisplay {
        bar.content.alpha = 0f
        path.set(null)
    }

    override fun unhide() {
        main.post {
            bar.content.alpha = 1f
            if (open) addBar()
        }
    }

    override fun away() = onMain { done ->
        path.set(null)
        removePath()
        removeBar()
        afterFrames(AWAY_FRAMES, done)
    }

    private fun onDisplay(change: () -> Unit) = onMain { done ->
        change()
        addBar() // after a move
        attached(bar) {
            // A path that has just gone must be off the display too. A new path has nobody who waits for it.
            val waits = if (pathThere) listOf(bar, path) else listOf(bar)
            var left = waits.size
            for (view in waits) {
                view.viewTreeObserver.registerFrameCommitCallback {
                    main.post {
                        if (--left == 0) afterFrames(FRAMES) {
                            if (path.isEmpty) removePath() // also: a window above the board marks each touch of the game as covered
                            done()
                        }
                    }
                }
                view.invalidate() // a frame comes also when nothing changed
            }
        }
        if (!path.isEmpty && !pathThere) {
            manager.addView(path, place("autospinner path", Place.BOARD_TOP, Place.BOARD_HEIGHT, LayoutParams.FLAG_NOT_TOUCHABLE))
            pathThere = true
        }
    }

    /** Does [work] on the main thread and returns when it has called its parameter. No call in [LIMIT_MS], or a closed overlay: an exception. */
    private fun onMain(work: (done: () -> Unit) -> Unit) {
        val done = CountDownLatch(1)
        var good = false
        main.post {
            if (!open) return@post done.countDown()
            work {
                good = open
                done.countDown()
            }
        }
        if (!done.await(LIMIT_MS, TimeUnit.MILLISECONDS) || !good) throw Fault(Fault.Kind.PHONE, "display", "The display does not follow the overlay")
    }

    private fun afterFrames(count: Int, then: () -> Unit) {
        if (count == 0) then() else Choreographer.getInstance().postFrameCallback { afterFrames(count - 1, then) }
    }

    /** One time, when the view has its window. A window that was just added has none yet. */
    private fun attached(view: View, then: () -> Unit) {
        if (view.isAttachedToWindow) return then()
        view.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) {
                v.removeOnAttachStateChangeListener(this)
                then()
            }

            override fun onViewDetachedFromWindow(v: View) = Unit
        })
    }

    private fun addBar() {
        if (barThere) return
        manager.addView(bar, place("autospinner bar", Place.BAR_TOP, Place.BAR_HEIGHT, LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH))
        barThere = true
    }

    private fun removeBar() {
        if (barThere) manager.removeViewImmediate(bar)
        barThere = false
        fingers.barGone()
    }

    private fun removePath() {
        if (pathThere) manager.removeViewImmediate(path)
        pathThere = false
    }

    private fun place(name: String, top: Int, height: Int, more: Int) = LayoutParams(
        Place.WIDTH, height, 0, top, LayoutParams.TYPE_APPLICATION_OVERLAY,
        LayoutParams.FLAG_NOT_FOCUSABLE or LayoutParams.FLAG_LAYOUT_IN_SCREEN or LayoutParams.FLAG_LAYOUT_NO_LIMITS or more, PixelFormat.TRANSLUCENT,
    ).apply {
        gravity = Gravity.TOP or Gravity.START
        title = name
        windowAnimations = 0 // a window that leaves with an animation stays on the screen for its time
    }

    private companion object {
        const val FRAMES = 2
        const val AWAY_FRAMES = 3
        const val LIMIT_MS = 1_000L
    }
}
