package dev.autospinner.client.ui

import android.content.Context
import android.graphics.PixelFormat
import android.os.Handler
import android.os.Looper
import android.view.Choreographer
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.view.WindowManager.LayoutParams
import dev.autospinner.client.net.Fault
import dev.autospinner.client.session.Tap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * The two windows: the bar below the board, and the path above it, which takes no touch and exists only while there is something to draw.
 *
 * How the worker knows that the display shows a change: Android calls back when the frame with the change has gone to the display queue (`registerFrameCommitCallback`), and then [FRAMES] frames of the display pass
 * (`Choreographer`), so the queue has been read. No callback in [LIMIT_MS] is an exception, and then there is no picture and no touch.
 * To hide, the bar draws nothing (alpha 0). The window itself stays: taking it away has no callback. Stop takes taps also while the bar cannot be seen.
 */
class Overlay(context: Context, onTap: (Tap) -> Unit, onSpeed: () -> Unit) : Windows {
    private val main = Handler(Looper.getMainLooper())
    private val manager = context.getSystemService(WindowManager::class.java)
    private val bar = BarView(context, onTap, onSpeed)
    private val path = PathView(context)

    // the main thread only
    private var open = false
    private var pathThere = false

    /** Main thread. [ready]: the window is there. */
    fun open(ready: () -> Unit) {
        bar.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) = ready()
            override fun onViewDetachedFromWindow(v: View) = Unit
        })
        manager.addView(bar, place("autospinner bar", Place.BAR_TOP, Place.BAR_HEIGHT, 0))
        open = true
    }

    /** Main thread. Every later [show] and [hide] is an exception. */
    fun close() {
        if (!open) return
        open = false
        removePath()
        manager.removeViewImmediate(bar)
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
        main.post { bar.content.alpha = 1f }
    }

    private fun onDisplay(change: () -> Unit) {
        val done = CountDownLatch(1)
        var good = false
        main.post {
            if (!open) return@post done.countDown()
            change()
            // A path that has just gone must be off the display too. A new path has nobody who waits for it.
            val waits = if (pathThere) listOf(bar, path) else listOf(bar)
            var left = waits.size
            for (view in waits) {
                view.viewTreeObserver.registerFrameCommitCallback {
                    main.post {
                        if (--left == 0) afterFrames(FRAMES) {
                            if (path.isEmpty) removePath() // also: a window above the board marks each touch of the game as covered
                            good = open
                            done.countDown()
                        }
                    }
                }
                view.invalidate() // a frame comes also when nothing changed
            }
            if (!path.isEmpty && !pathThere) {
                manager.addView(path, place("autospinner path", Place.BOARD_TOP, Place.BOARD_HEIGHT, LayoutParams.FLAG_NOT_TOUCHABLE))
                pathThere = true
            }
        }
        if (!done.await(LIMIT_MS, TimeUnit.MILLISECONDS) || !good) throw Fault(Fault.Kind.PHONE, "display", "The display does not follow the overlay")
    }

    private fun afterFrames(count: Int, then: () -> Unit) {
        if (count == 0) then() else Choreographer.getInstance().postFrameCallback { afterFrames(count - 1, then) }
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
    }

    private companion object {
        const val FRAMES = 2
        const val LIMIT_MS = 1_000L
    }
}
