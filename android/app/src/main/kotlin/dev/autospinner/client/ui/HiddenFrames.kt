package dev.autospinner.client.ui

import dev.autospinner.client.net.Format
import dev.autospinner.client.net.Frame
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.FrameSource
import java.io.IOException

/** The windows of the app above the game. The functions are for the worker thread. */
interface Windows {
    /**
     * Returns when the display shows [bar], and nothing is above the board without a [drawing]. The panel of the rules is on the screen exactly while [Bar.panel] is set (work order 153).
     * The pane "Board" is there exactly while [Bar.pad] is set (work order 162), and the line at the top of the screen exactly while [Bar.result] is set (work order 172). An exception: nobody knows what the
     * display shows.
     */
    fun show(bar: Bar, drawing: Drawing?)

    /**
     * Returns when no pixel of the app is on the display. The panel of the rules and the pane "Board" are REMOVED for it, as the path is. The bar and the line at the top draw nothing. An exception as in [show],
     * also when a window cannot be removed, and also while the bar is folded: the handle stays, and there is no picture.
     */
    fun hide()

    /** Shows the bar again, after [hide] and after [away] (the handle, when the bar is folded). It does not wait. */
    fun unhide()

    /**
     * For a move: takes the bar and the path off the screen, so that no tap can land on the bar and nothing is above the board. ONE window stays, by the word of the owner: the line at the top of the screen
     * ([Pane.RESULT], work order 172), which takes no touch. Returns after the display had the frames to follow.
     * Android has no call that says "the input system has forgotten the window": see `Overlay`. An exception as in [show]. [unhide] or the next [show] brings the bar back.
     * The panel of the rules and the pane "Board" leave too; a panel that cannot be removed is the exception, and no move follows.
     * Folded: the handle leaves the screen too, and then the exception comes all the same: no move begins from a folded bar.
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
        if (Lamp.isOn(frame, Lamp.HANDLE)) throw IOException("the handle of the bar is still on it")
        if (Lamp.isOn(frame, Lamp.RULES)) throw IOException("the panel of the rules is still on it")
        if (Lamp.isOn(frame, Lamp.RESULT)) throw IOException("the line at the top is still on it")
        return frame
    }

    override fun device() = source.device()
}

/**
 * A small square in one bright colour at the left end of the status line. It is there only for this check: a picture that shows it was taken while the bar was on the display, whatever the display said before.
 * The handle of a folded bar has the same square at its left end ([HANDLE], work order 150): a picture that shows the handle is thrown away in the same way.
 * The panel of the rules has its own square too ([RULES], work order 153): the panel is a window above the team and the board, and a picture of it must never be the picture of a plan.
 * The pane "Board" (work order 162) has the frame of that panel and the SAME square at the same place: one look finds both. The service looks for it too, because that pane has no veil.
 * The line at the top of the screen has its own square ([RESULT], work order 172), and the service looks for that one too.
 * The places are pixels of the screen (1080x2340).
 */
object Lamp {
    /** The upper left corner of a square, in pixels of the screen. */
    class Mark(val x: Int, val y: Int)

    const val X = 8
    const val Y = Place.BAR_TOP + 8
    const val SIZE = 24
    const val COLOR = 0xFFFF00FF.toInt()

    /** The square of the bar. */
    val BAR = Mark(X, Y)

    /** The square of the handle. */
    val HANDLE = Mark(Handle.LEFT + 8, Handle.TOP + 8)

    /**
     * The square of the panel of the rules and of the pane "Board": at its left edge, in the rows of the HP line of the team. The game draws the end of that line there on each recorded frame of a battle and a
     * part of a menu on the others. The check wants ALL four points inside [NEAR] levels of the lamp colour in each channel. In the 3,115 recorded frames (65 distinct sets of the four
     * points; `HiddenFramesTest` has them) the frame that comes nearest has a point that is 204 levels away in its worst channel, and the nearest single point is 121 levels away.
     * The same square at the top left corner of the panel would have scenery under it: 1,396 distinct sets, and the nearest frame 126 levels away.
     */
    val RULES = Mark(X, 1204)

    /**
     * The square of the line at the top of the screen (work order 172), at the left end of its window. The game draws its black ornament there. In the 3,183 recorded frames (19 distinct sets of the four points;
     * `HiddenFramesTest` has them) the frame that comes nearest has a point that is 220 levels away in its worst channel, and the nearest single point is 148 levels away.
     */
    val RESULT = Mark(ResultPlace.LEFT + 8, ResultPlace.TOP + 8)
    private const val WIDTH = 540
    private const val HEIGHT = 1170
    private const val NEAR = 60

    /** The four points of the frame that [isOn] reads for [mark]: column and row at half size. */
    fun points(mark: Mark): List<Pair<Int, Int>> {
        val quarter = SIZE / 4
        return listOf(mark.y + quarter, mark.y + 3 * quarter).flatMap { y -> listOf(mark.x + quarter, mark.x + 3 * quarter).map { x -> x / 2 to y / 2 } }
    }

    /** Looks at four points inside the square, at half size as in the frame of the recorder. Another format is not examined: the service takes no plan and no GO from it. */
    fun isOn(frame: Frame, mark: Mark = BAR): Boolean {
        if (frame.format != Format.RECORDER || frame.bytes.size != WIDTH * HEIGHT * 3) return false
        return points(mark).all { (x, y) ->
            val at = (y * WIDTH + x) * 3
            fun level(i: Int) = frame.bytes[at + i].toInt() and 255
            level(0) > 255 - NEAR && level(1) < NEAR && level(2) > 255 - NEAR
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

    /**
     * The panel of the rules (work order 153): from above the team row down to the bar, with no row between them, so a slip of the finger beside a key lands on a window of the app.
     * The pane "Board" has the same frame. The team row on the recorded frames of a battle (16 frames of 16 folders, by eye): the round marks above the portraits begin at row 980, the portraits at row 1008. The enemy and
     * its keys are above row 970 and stay free.
     */
    const val RULES_TOP = 970
    const val RULES_HEIGHT = BAR_TOP - RULES_TOP
}

/**
 * The handle of a folded bar (work order 150), in pixels of the screen: 240 x 40 at the top edge, from column 170. Its window has exactly this size, so a tap beside it goes to the game.
 *
 * Why there. The game has keys at the bottom edge of almost each screen outside a battle (the row 隊伍 to 召喚, 確定 of 戰鬥準備), on the whole map of a city, and in each list. The top 55
 * rows are a frame without a key on each recorded screen of the walk to a battle and of a battle (android/README.md has the table). The nearest keys: the name of the player from row 55
 * (15 rows below the handle), the round Back key of 選擇戰友 from column 62 to 155 (15 columns to the left), the picture of the leader from column 455 (45 columns to the right).
 * Outside a full-screen app the status bar of Android is above this place and takes its touches: the handle is reached in the game, not on the home screen (emulator, Android 10).
 */
object Handle {
    const val LEFT = 170
    const val TOP = 0
    const val WIDTH = 240
    const val HEIGHT = 40
    const val LABEL = "Autospinner"
}
