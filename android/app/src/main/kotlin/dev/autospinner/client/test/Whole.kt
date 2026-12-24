package dev.autospinner.client.test

import dev.autospinner.client.root.RootHelper
import kotlin.math.abs

/** A rectangle in pixels of the screen: from [left], [top] to [right], [bottom] (the first column and row that are not inside). */
data class Box(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    override fun toString() = "$left,$top to $right,$bottom"
}

/**
 * What Android says about ONE window of the app at this moment, from sources that do not depend on each other. [Whole.why] judges it. No Android class is here, so a test can give each value.
 *
 * - [multiWindow], [pictureInPicture]: `Activity.isInMultiWindowMode` and `isInPictureInPictureMode`.
 * - [displayWidth], [displayHeight]: the real size of the display (`Display.getRealSize`). The root helper touches in these pixels.
 * - [appWidth], [appHeight]: the part of the display that the platform gives this window (`Display.getSize` of the activity: the app bounds of its window configuration).
 * - [density], [realDensity]: the density that the app draws with, and the one of the display (`getRealMetrics`). They differ when the platform draws the app at another scale.
 * - [attached], [decor]: the decor view (the root of the window) and its place on the screen (`getLocationOnScreen`, its width and height).
 * - [visible]: the visible display frame of the window (`getWindowVisibleDisplayFrame`: Android asks its window manager at each call).
 * - [scaleX], [scaleY]: the scale of the decor view.
 * - [config]: the text of the configuration of the activity. Android 10 has no public call for the bounds and the mode of a window; this text has them
 *   (`winConfig={ mBounds=Rect(0, 0 - 1080, 2340) ... mWindowingMode=fullscreen ...}`). A text without them is a "no".
 */
data class Looks(
    val multiWindow: Boolean,
    val pictureInPicture: Boolean,
    val displayWidth: Int,
    val displayHeight: Int,
    val appWidth: Int,
    val appHeight: Int,
    val density: Float,
    val realDensity: Float,
    val attached: Boolean,
    val decor: Box,
    val visible: Box,
    val scaleX: Float,
    val scaleY: Float,
    val config: String,
) {
    /** The part of [config] that is about the window. Nothing else of that text goes to a log (it also has the network operator and the language). */
    val window: String get() = WINDOW.find(config)?.value ?: "no winConfig"

    /** The bounds of the window on the screen that the platform names, or null. */
    val bounds: Box? get() = BOUNDS.find(window)?.destructured?.let { (l, t, r, b) -> Box(l.toInt(), t.toInt(), r.toInt(), b.toInt()) }

    /** The mode of the window that the platform names (`fullscreen`, `freeform`, `split-screen-primary`, `pinned`, ...), or null. */
    val mode: String? get() = MODE.find(window)?.groupValues?.get(1)

    /** One line for the log: each number, so that a "no" on a phone can be read later. */
    fun line() = "multi-window $multiWindow, picture-in-picture $pictureInPicture, display ${displayWidth}x$displayHeight, app ${appWidth}x$appHeight, density $density of $realDensity, " +
        "decor ${if (attached) "" else "(not attached) "}$decor, visible $visible, scale ${scaleX}x$scaleY, $window"

    private companion object {
        val WINDOW = Regex("""winConfig=\{[^}]{0,400}\}""")
        val BOUNDS = Regex("""(?<![A-Za-z])mBounds=Rect\((-?\d{1,6}), (-?\d{1,6}) - (-?\d{1,6}), (-?\d{1,6})\)""")
        val MODE = Regex("""(?<![A-Za-z])mWindowingMode=([a-z-]+)""")
    }
}

/**
 * Is a window of the app THE WHOLE SCREEN, at its full scale? The root helper touches places of the real display. The test screen draws its pad at the same numbers, but in places of its own
 * window. Both are the same place only when the window is the whole display, not moved and not scaled. In a split screen, in a free-form window, and in the floating window of the Android
 * skin of the phone (MIUI 12), they are not: the DOWN of a list would go to the real place, into whatever is there.
 *
 * Each sign must agree. One "no", or one value that Android does not give: nothing is played.
 *
 * Seen on the emulator (Android 10, a split screen and a free-form window, with only the test screen marked "not resizeable"): the activity KEEPS the configuration of a whole screen
 * (bounds 0,0 to 1080,2340, the mode `fullscreen`, the same size and density) and Android draws it as a smaller picture. `isInMultiWindowMode` is true. The decor view and the visible frame
 * are at the place of the picture divided by its scale (587,2404 for a picture at 281,1151), so they are not 0,0. Since then the settings screen, the root of the task, is "not resizeable"
 * too, and Android 10 keeps the whole task out of both modes.
 *
 * What the floating window of MIUI 12 reports is NOT proven on the phone. It is built on the free-form mode of Android [my memory of MIUI, not run], so `isInMultiWindowMode` should be true
 * there, and MIUI can open a floating window also for an app that is "not resizeable" [the same]. If MIUI reports the numbers of a whole screen for a smaller picture, and says "no
 * multi-window", no sign of this class sees it. So the touch itself is one more proof ([KeyTap]). The first line of the log of the test screen has each number that the phone reports.
 */
object Whole {
    /** The largest part of the screen that the system bars take from the window at the top, and at the bottom (pixels of the one screen). */
    const val BARS_PX = 200

    const val MULTI_WINDOW = "Android says: this window is in multi-window mode (a split screen or a floating window)"
    const val PICTURE = "Android says: this window is in picture-in-picture mode"
    const val GONE = "The window is not on the display"
    const val NO_BOUNDS = "Android does not say the bounds and the mode of this window"

    /** Null: the window is the whole screen [width] x [height]. Else the reason for the screen and the log. */
    fun why(looks: Looks, width: Int = RootHelper.SCREEN.width, height: Int = RootHelper.SCREEN.height): String? {
        val all = Box(0, 0, width, height)
        val bounds = looks.bounds
        val mode = looks.mode
        return when {
            looks.multiWindow -> MULTI_WINDOW
            looks.pictureInPicture -> PICTURE
            looks.displayWidth != width || looks.displayHeight != height -> "Android says: the display is ${looks.displayWidth}x${looks.displayHeight}. The lists are for ${width}x$height"
            !looks.attached -> GONE
            bounds == null || mode == null -> NO_BOUNDS
            mode != FULL -> "Android says: the mode of this window is $mode, not $FULL"
            bounds != all -> "Android says: the bounds of this window are $bounds, not the whole screen"
            looks.appWidth != width || looks.appHeight > height || looks.appHeight < height - BARS_PX -> "Android gives this window ${looks.appWidth}x${looks.appHeight} of the screen, not the whole screen"
            looks.density != looks.realDensity -> "Android draws this window at another scale: density ${looks.density}, the display has ${looks.realDensity}"
            looks.scaleX != 1f || looks.scaleY != 1f -> "The window is drawn at the scale ${looks.scaleX}x${looks.scaleY}"
            looks.decor != all -> "The window is at ${looks.decor} of the screen, not the whole screen"
            looks.visible.left != 0 || looks.visible.right != width || looks.visible.top !in 0..BARS_PX || looks.visible.bottom !in height - BARS_PX..height ->
                "The visible part of the window is ${looks.visible}, not the whole screen"
            else -> null
        }
    }

    private const val FULL = "fullscreen"
}

/**
 * One end of a tap on a key (its DOWN or its UP). [rawX], [rawY]: the place on the SCREEN where the input system of Android says the finger is. [drawnX], [drawnY]: the same point of the key
 * in its window (the place of the key in the window, plus the place of the finger in the key).
 */
data class Touch(val rawX: Float, val rawY: Float, val drawnX: Float, val drawnY: Float)

/**
 * The touch itself as a proof: one tap on a key, from its DOWN to its UP. When the window is the whole screen at its full scale, the finger is on the screen at the place where the key was
 * drawn. When the window is moved or its picture is scaled, the finger had to go to another place of the screen to hit the key: the two places differ, and nothing is played.
 * This does not depend on what Android reports about the window ([Looks]). It needs no second tap: the tap is the one on the key (the list, Yes, the key of the settings screen).
 *
 * Limit: Android 10 gives a window that it draws smaller the touch places divided by the scale of the picture (emulator: a tap at 410,1343 of the screen came as 856,2805). Then the two
 * places differ by the offset of the picture divided by the scale, and a smaller picture whose corner is exactly at 0,0 of the screen is not seen by this proof: there only the signs of
 * [Whole] can say no. What MIUI gives a floating window is NOT proven on the phone.
 */
class KeyTap(val down: Touch, val up: Touch) {
    /** The largest difference between the two places in pixels, of both ends and both axes: for the log. */
    val off: Float get() = listOf(down, up).maxOf { maxOf(abs(it.rawX - it.drawnX), abs(it.rawY - it.drawnY)) }

    companion object {
        /** The largest difference in pixels between the two places, for each axis. In a whole screen the difference is 0. */
        const val NEAR_PX = 2f
        const val NOT_A_TOUCH = "This tap on the key did not come as a touch on the screen"

        /** Null: [tap] is a proof. Else the reason: no touch came with the tap, or it was not at the place of the key in a whole screen. */
        fun why(tap: KeyTap?): String? {
            if (tap == null) return NOT_A_TOUCH
            val far = listOf(tap.down, tap.up).firstOrNull { !(abs(it.rawX - it.drawnX) <= NEAR_PX && abs(it.rawY - it.drawnY) <= NEAR_PX) } ?: return null // also a place that is not a number
            return "The tap came at ${far.rawX.toInt()},${far.rawY.toInt()} of the screen, and the key is drawn at ${far.drawnX.toInt()},${far.drawnY.toInt()} of a whole screen: this window is moved or scaled"
        }
    }
}
