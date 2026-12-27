package dev.autospinner.client.ui

import android.view.MotionEvent
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * What a finger does on the panel of the rules (work order 178): it taps a key, or it drags the rows. Plain numbers in pixels of the window of the panel, and times of one clock, so a JVM test does here what the phone
 * does: [RulesView] gives it each touch of its window and draws the rows where [offset] says. It asks for no key and knows no rule.
 *
 * - **A tap** is a touch whose finger stays within [SLOP] pixels of the place where it came down. The key of THAT place is meant, and the list does not move at all.
 * - **A drag** is each other touch, and it is one for good: it never marks a key, also when the finger comes back to the place where it began. The rows follow a drag that began on them, from the first to the last one and not
 *   further. One that began on the head or on the note moves nothing.
 * - A finger that leaves the glass while it drags lets the list run on, slower and slower ([BRAKE]). One that rests first leaves it where it is. **A touch that comes down while the list still runs only stops it:** it
 *   marks nothing. It can go on as a drag. So does a touch in the first [STILL_MS] after the list has stopped by itself: the finger was on its way when the list still ran.
 * - **A second finger** ends the touch: the list stands still, and nothing counts until all fingers are up.
 * - **The panel leaves** ([set] with null): the list stops, and nothing of a touch counts any more, also not of one that is still down when the panel comes back. The panel opens at the top of its list.
 * - The next view of the same panel (a mark, the switch "no Go") leaves the rows where they are on the screen, also when a note comes above them: then its place covers a part of them. That place stays until the panel
 *   leaves, also when the note goes, so no mark moves the rows.
 *
 * The main thread only.
 */
class PanelHand {
    private var lines: PanelLines? = null // null: the panel is not on the screen
    private var noted = false // a note has its place

    /** How many pixels of the list are above the window of the rows. */
    var offset = 0
        private set

    /** The list runs by itself: [pass] says how far it has come. */
    var runs = false
        private set
    private var from = 0
    private var since = 0L
    private var speed = 0f // pixels in a millisecond, more of the list above for a number above 0
    private var stood: Long? = null // when the list stopped by itself

    // the touch that is under way
    private var dead = true // nothing of it counts any more
    private var key = NONE // the key that it means, as long as it is a tap
    private var rows = false // it began on the window of the rows
    private var drags = false
    private var x0 = 0f
    private var y0 = 0f
    private var last = 0f // where the finger was when the list followed it last
    private val way = ArrayDeque<Pair<Long, Float>>() // where it was in the last [LOOK_MS]

    /** The first row of pixels of the window of the rows. */
    val top get() = PanelPlace.top(noted)

    /** How many lines of keys are not whole above the window of the rows, and below it. */
    val above get() = lines?.tops.orEmpty().count { it < offset }
    val below get() = lines?.tops.orEmpty().count { it + PanelPlace.LINE > offset + PanelPlace.BOTTOM - top }

    /** The panel that is on the screen from now on; null: none is, or only the shield of its place. A panel with another list is another panel: it begins at its top too, and no touch of before counts for it. */
    fun set(panel: Panel?) {
        val before = lines
        val now = panel?.let(::PanelLines)
        lines = now
        if (now == null || before == null || now.height != before.height || now.keys.size != before.keys.size) {
            offset = 0
            runs = false
            stood = null
            dead = true
            noted = panel?.note != null
        } else if (panel.note != null && !noted) {
            noted = true
            offset += PanelPlace.NOTE
            from += PanelPlace.NOTE // a list that runs goes on from there
        }
    }

    /** How far the list can go. A place behind its end (a note came above a short list) is no wrong place, but no drag brings it there. */
    private fun within(to: Int) = to.coerceIn(0, maxOf(offset, lines!!.height - (PanelPlace.BOTTOM - top)).coerceAtLeast(0))

    /** The list runs until this time. */
    fun pass(ms: Long) {
        if (!runs) return
        val t = (ms - since).coerceAtLeast(0).toFloat()
        val end = abs(speed) / BRAKE
        val to = from + (if (t < end) speed * t * (1 - t / (2 * end)) else speed * end / 2).roundToInt()
        val now = within(to)
        runs = t < end && now == to
        offset = now
        if (!runs) stood = minOf(ms, since + end.toLong())
    }

    /**
     * One touch of the window: [action] is `MotionEvent.getActionMasked`, [x] and [y] are its place in the window (they can be outside of it: the window of the first finger gets the whole touch), [ms] is its time. Returns
     * the number of the key for which this touch is a tap: its place in [Panel.keys], or their number for the switch "no Go"; else [NONE]. That comes with the UP only.
     */
    fun touch(action: Int, x: Float, y: Float, ms: Long): Int {
        when (action) {
            MotionEvent.ACTION_DOWN -> {
                pass(ms)
                dead = lines == null
                key = if (dead || runs || stood.let { it != null && ms - it < STILL_MS }) NONE else at(x, y)
                runs = false
                rows = y >= top && y < PanelPlace.BOTTOM
                drags = false
                x0 = x
                y0 = y
                way.clear()
                way += ms to y
            }
            MotionEvent.ACTION_MOVE -> follow(x, y, ms)
            MotionEvent.ACTION_UP -> {
                follow(x, y, ms)
                val tapped = if (dead || drags) NONE else key
                if (!dead && drags && rows) run(ms)
                dead = true
                return tapped
            }
            else -> dead = true // a second finger, or Android takes the touch away
        }
        return NONE
    }

    private fun follow(x: Float, y: Float, ms: Long) {
        if (dead) return
        way += ms to y
        while (way.first().first < ms - LOOK_MS) way.removeFirst()
        if (!drags) {
            if (abs(x - x0) <= SLOP && abs(y - y0) <= SLOP) return
            drags = true
            stood = null // the list is where this finger leaves it
            last = y0 + (y - y0).coerceIn(-SLOP, SLOP) // the list follows from here: it does not jump by the way that a tap has free
        }
        if (!rows) return
        val to = (last - y).toInt()
        last -= to
        offset = within(offset + to)
    }

    /**
     * The finger has left the glass in a drag: the list runs on with the speed of its last [LOOK_MS]. Not when it cannot go that way: the list fits, or it stands at that end. Nothing moves then, and after a slip of the
     * finger the next tap must count at once (review 178, L3).
     */
    private fun run(ms: Long) {
        val (first, at) = way.first()
        if (ms <= first) return
        speed = ((at - way.last().second) / (ms - first)).coerceIn(-FASTEST, FASTEST)
        if (abs(speed) < SLOWEST || within(offset + if (speed > 0) 1 else -1) == offset) return
        from = offset
        since = ms
        runs = true
    }

    /** The number of the key at this place of the window, or [NONE]. A key of which less than the half can be seen takes no tap: he cannot read it, and he meant the one beside it. */
    private fun at(x: Float, y: Float): Int {
        if (PanelPlace.NO_GO.has(x, y)) return lines!!.keys.size
        if (y < top || y >= PanelPlace.BOTTOM) return NONE
        val i = lines!!.keys.indexOfFirst { it.has(x, y - top + offset) }
        val seen = if (i < 0) 0 else minOf(lines!!.keys[i].bottom - offset, PanelPlace.BOTTOM - top) - maxOf(lines!!.keys[i].top - offset, 0)
        return if (2 * seen >= PanelPlace.LINE) i else NONE
    }

    companion object {
        const val NONE = -1

        /** So far can the finger of a tap move, in each direction: 1.5 mm on the one screen. Android itself has 22 pixels there (8 dp). */
        const val SLOP = 24f

        /** The speed of the list, in pixels in a millisecond: below the first number a drag ends where it is, and the second one is the most. Each millisecond takes [BRAKE] of it, so the fastest one stops after 1.6 s. */
        const val SLOWEST = 0.3f
        const val FASTEST = 8f
        const val BRAKE = 0.005f

        /** So long before the UP the way of the finger counts for the speed. A finger that rests for this time has none. */
        const val LOOK_MS = 100L

        /** So long after the list has stopped by itself no touch marks a key: about the time from the thought "stop" to the finger on the glass. Who reads the key first needs longer. */
        const val STILL_MS = 250L
    }
}
