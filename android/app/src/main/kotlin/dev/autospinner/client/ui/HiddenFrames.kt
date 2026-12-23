package dev.autospinner.client.ui

import dev.autospinner.client.net.Format
import dev.autospinner.client.net.Frame
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.FrameSource
import java.io.IOException

/** The windows of the app above the game. The functions are for the worker thread. */
interface Windows {
    /** Returns when the display shows [bar], and nothing is above the board without a [drawing]. An exception: nobody knows what the display shows. */
    fun show(bar: Bar, drawing: Drawing?)

    /** Returns when no pixel of the app is on the display. An exception as in [show]. */
    fun hide()

    /** Shows the bar again, after [hide] and after [away]. It does not wait. */
    fun unhide()

    /**
     * For a move: takes BOTH windows off the screen, so that no window of the app covers a part of the game and no tap can land on the bar. Returns after the display had the frames to follow.
     * Android has no call that says "the input system has forgotten the window": see `Overlay`. An exception as in [show]. [unhide] or the next [show] brings the bar back.
     */
    fun away()
}

/** The capture without our own windows: hide, capture, show again. When the windows cannot be hidden, there is no picture. */
class HiddenFrames(private val windows: Windows, private val source: FrameSource, private val clock: Clock, private val log: (String) -> Unit) : FrameSource {
    override fun capture(): Frame {
        val from = clock.now()
        val frame = try {
            windows.hide()
            val hidden = clock.now()
            source.capture().also { log("hide ${hidden - from} ms, stamp after ${it.takenMs - hidden} ms, picture after ${clock.now() - hidden} ms") }
        } finally {
            windows.unhide()
        }
        if (Lamp.isOn(frame)) throw IOException("the bar is still on it")
        return frame
    }

    override fun device() = source.device()
}

/**
 * A small square in one bright colour at the left end of the status line. It is there only for this check: a picture that shows it was taken while the bar was on the display, whatever the display said before.
 * The places are pixels of the screen (1080x2340).
 */
object Lamp {
    const val X = 8
    const val Y = Place.BAR_TOP + 8
    const val SIZE = 24
    const val COLOR = 0xFFFF00FF.toInt()
    private const val WIDTH = 540
    private const val HEIGHT = 1170
    private const val NEAR = 60

    /** Looks at four points inside the square, at half size as in the frame of the recorder. Another format is not examined: the service takes no plan and no GO from it. */
    fun isOn(frame: Frame): Boolean {
        if (frame.format != Format.RECORDER || frame.bytes.size != WIDTH * HEIGHT * 3) return false
        val quarter = SIZE / 4
        return listOf(X + quarter, X + 3 * quarter).all { x ->
            listOf(Y + quarter, Y + 3 * quarter).all { y ->
                val at = (y / 2 * WIDTH + x / 2) * 3
                fun level(i: Int) = frame.bytes[at + i].toInt() and 255
                level(0) > 255 - NEAR && level(1) < NEAR && level(2) > 255 - NEAR
            }
        }
    }
}

/** Where the windows are, in pixels of the screen. */
object Place {
    const val WIDTH = 1080
    const val BOARD_TOP = 1240
    const val BOARD_HEIGHT = 900

    /** 5 pixels below the board. The service reads no board pixel from row 1072 of the frame on (bridge/gate_area.py), which is row 2144 of the screen. */
    const val BAR_TOP = 2145
    const val BAR_HEIGHT = 195
}
