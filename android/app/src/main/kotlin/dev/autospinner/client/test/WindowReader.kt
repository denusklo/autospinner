package dev.autospinner.client.test

import android.annotation.SuppressLint
import android.app.Activity
import android.graphics.Point
import android.graphics.Rect
import android.util.DisplayMetrics
import android.view.MotionEvent
import android.view.View

/**
 * The Android side of [Whole] and [KeyTap]: it reads what Android says about the window of an activity, and it keeps the two ends of a tap on a key. It judges nothing.
 * The test screen uses it directly before each play, and the settings screen uses it for its key to the test screen.
 */
object WindowReader {
    /**
     * What Android says about the window of [activity] now. It only reads, also from the worker thread of the test screen.
     * `Display.getRealSize` is the size of the display. `Display.getSize` of an activity is the size of its window configuration. The decor view has the frame that the window manager gave the window.
     */
    @Suppress("DEPRECATION") // the calls of Android 10, the system of the one phone: `WindowMetrics` came with Android 11
    fun looks(activity: Activity): Looks {
        val decor = activity.window.decorView
        val display = activity.windowManager.defaultDisplay
        val real = Point().also(display::getRealSize)
        val app = Point().also(display::getSize)
        val realMetrics = DisplayMetrics().also(display::getRealMetrics)
        val at = IntArray(2).also(decor::getLocationOnScreen)
        val frame = Rect().also(decor::getWindowVisibleDisplayFrame)
        return Looks(
            multiWindow = activity.isInMultiWindowMode,
            pictureInPicture = activity.isInPictureInPictureMode,
            displayWidth = real.x,
            displayHeight = real.y,
            appWidth = app.x,
            appHeight = app.y,
            density = activity.resources.displayMetrics.density,
            realDensity = realMetrics.density,
            attached = decor.isAttachedToWindow,
            decor = Box(at[0], at[1], at[0] + decor.width, at[1] + decor.height),
            visible = Box(frame.left, frame.top, frame.right, frame.bottom),
            scaleX = decor.scaleX,
            scaleY = decor.scaleY,
            config = activity.resources.configuration.toString(),
        )
    }

    /** Null: the window of [activity] is the whole screen now. Else the reason. An answer that Android does not give is a "no". */
    fun why(activity: Activity): String? = try {
        Whole.why(looks(activity))
    } catch (e: Throwable) {
        "Android did not say where this window is (${e.javaClass.simpleName})"
    }

    /**
     * Keeps the DOWN and the UP of each tap on [key]: where the screen was touched, and where that point of the key is in its window. The answer gives the last tap one time (null: no whole
     * touch came before the click, for example a click that is not a touch). It takes no event away from the key.
     */
    @SuppressLint("ClickableViewAccessibility") // it only looks: the key gets each event, and its click is the click of before
    fun taps(key: View): () -> KeyTap? {
        var down: Touch? = null
        var up: Touch? = null
        val at = IntArray(2)
        fun touch(e: MotionEvent): Touch {
            key.getLocationInWindow(at)
            return Touch(e.rawX, e.rawY, at[0] + e.x, at[1] + e.y)
        }
        key.setOnTouchListener { _, e ->
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    down = touch(e)
                    up = null
                }
                MotionEvent.ACTION_UP -> up = touch(e)
                MotionEvent.ACTION_CANCEL -> down = null
            }
            false
        }
        return {
            val tap = down?.let { d -> up?.let { u -> KeyTap(d, u) } }
            down = null
            up = null
            tap
        }
    }
}
