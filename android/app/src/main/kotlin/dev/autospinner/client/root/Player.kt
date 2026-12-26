package dev.autospinner.client.root

import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.session.Played

/** The steady clock of the phone in nanoseconds (`SystemClock.elapsedRealtimeNanos`), and a wait on it. */
interface Ticker {
    fun nanos(): Long

    /** Returns when [nanos] is [ns] or later, never before. */
    fun until(ns: Long)
}

/** Puts one event into Android. False or an exception: the event did not go in. */
fun interface Injector {
    fun inject(kind: Char, x: Int, y: Int): Boolean
}

/** The size of the primary display now, as Android itself says it (not a text of a tool, not a number of the app). Null or an exception: not known. */
fun interface Display {
    fun size(): Size?
}

data class Size(val width: Int, val height: Int)

/** The rectangle that the finger must not leave; all four edges belong to it. */
data class Area(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    fun has(x: Int, y: Int) = x in left..right && y in top..bottom
}

/**
 * The times of one touch that was injected completely, measured by the helper on its steady clock.
 * [plannedMs]: the time of the UP in the list. [realUs]: from directly before the DOWN to directly after the UP. [latestUs]: the largest time that one event went in after its planned time.
 * [shortestUs], [longestUs]: the times between two injections that follow each other. The shortest one is in practice the time before the UP: each list has its UP at the time of its last MOVE.
 * [moveGapUs]: the shortest time before a MOVE (work order 137): the number that says how close two events came that the game reads as a move of the finger.
 */
data class Timing(val downMs: Long, val upMs: Long, val plannedMs: Long, val realUs: Long, val latestUs: Long, val shortestUs: Long, val longestUs: Long, val moveGapUs: Long = 0) {
    /** Why this touch does not count as played on time, or null. Both ends of the pipe ask this. */
    fun late(): String? = when {
        latestUs > Player.EVENT_LATE_MS * 1_000 -> "one event was ${ms(latestUs)} ms late (the limit is ${Player.EVENT_LATE_MS} ms)"
        realUs > (plannedMs + Player.TOTAL_LATE_MS) * 1_000 -> "the touch took ${ms(realUs)} ms for a list of $plannedMs ms (the limit is ${Player.TOTAL_LATE_MS} ms more)"
        realUs > Player.LONGEST_MS * 1_000 || upMs - downMs > Player.LONGEST_MS -> "the touch took ${ms(realUs)} ms: more than the ${Player.LONGEST_MS} ms that the service allows"
        else -> null
    }

    private fun ms(us: Long) = "${us / 1_000}.${(us % 1_000).toString().padStart(3, '0')}"

    fun words() = "$downMs $upMs $plannedMs $realUs $latestUs $shortestUs $longestUs $moveGapUs"

    companion object {
        /** The text of an uncertain result that is only late. [dev.autospinner.client.session.Played.Uncertain] has one text and no kinds: this first word is the name. */
        const val LATE = "late"

        fun of(words: List<Long>) = if (words.size != 8 || words.any { it < 0 }) null else Timing(words[0], words[1], words[2], words[3], words[4], words[5], words[6], words[7])
    }
}

/**
 * Plays one finished event list. This is the last check before Android, and it trusts nobody: only the board of this APK ([RootHelper.BOARD]), and only on the screen that the board belongs to.
 *
 * The timing: event k has the deadline (start of the DOWN) + (its time in the list), on the steady clock. A late wake does not move the later deadlines, so the delays do not add up.
 * After a late event the next ones are never closer than half of their pause in the list: no burst. The UP is in a `finally` block. It comes at the last point, as the UP of the touch tool does.
 */
class Player(private val ticker: Ticker, private val injector: Injector, private val display: Display) {
    /** The times of the last play, when the whole list went in. */
    var timing: Timing? = null
        private set

    /**
     * [Played.NotSent] only when nothing was injected. No DOWN after [downBeforeMs]. [Played.Sent] only when the whole list went in on time ([Timing.late] is null).
     * A whole list that was late is [Played.Uncertain] with a text that starts with [Timing.LATE]: the route was played, but the game can have ended the move or seen another speed.
     */
    fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
        timing = null
        (whyNot(events) ?: whyNotHere(events))?.let { return Played.NotSent(it) }
        val down = ticker.nanos()
        if (down / NS_IN_MS > downBeforeMs) return Played.NotSent("too late for the DOWN")
        var last = down
        var latest = 0L
        var shortest = Long.MAX_VALUE
        var beforeMove = Long.MAX_VALUE
        var longest = 0L
        var at = events.first()
        var fault: String? = null
        val released: Boolean
        try {
            if (!injector.inject('d', at.x, at.y)) fault = "Android did not take the DOWN"
            for (i in 1 until events.size) {
                if (fault != null) break
                val next = events[i]
                val due = down + next.ms * NS_IN_MS
                ticker.until(maxOf(due, last + (next.ms - events[i - 1].ms) * NS_IN_MS / 2))
                val now = ticker.nanos()
                if (now - last > LONGEST_GAP_NS) fault = "a gap of more than 1 s before event $i"
                else if (now - down > LAST_MS * NS_IN_MS) fault = "the touch took more than $LAST_MS ms"
                else {
                    latest = maxOf(latest, now - due)
                    shortest = minOf(shortest, now - last)
                    if (next.kind == 'm') beforeMove = minOf(beforeMove, now - last)
                    longest = maxOf(longest, now - last)
                    last = now
                    if (next.kind == 'm') {
                        if (injector.inject('m', next.x, next.y)) at = next else fault = "Android did not take the MOVE $i"
                    }
                }
            }
        } catch (e: Throwable) {
            fault = "${e.javaClass.simpleName} during the touch"
        } finally {
            released = release(at)
        }
        val up = ticker.nanos()
        if (!released) return Played.Uncertain("Android did not take the UP: the finger can still be down. ${fault.orEmpty()}")
        if (fault == null && up - last > LONGEST_GAP_NS) fault = "the UP took more than 1 s"
        if (fault != null) return Played.Uncertain("$fault. The finger is up")
        val times = Timing(down / NS_IN_MS, up / NS_IN_MS, events.last().ms.toLong(), (up - down) / 1_000, latest / 1_000, shortest / 1_000, longest / 1_000, beforeMove / 1_000)
        timing = times
        return times.late()?.let { Played.Uncertain("${Timing.LATE}: $it. The whole list was played, and the finger is up") } ?: Played.Sent(times.downMs, times.upMs)
    }

    /** The screen now must be the one that the board of this APK belongs to. A screen that cannot be read counts as wrong. */
    private fun whyNotHere(events: List<TouchEvent>): String? {
        val size = try {
            display.size()
        } catch (_: Throwable) {
            null
        } ?: return "the size of the screen cannot be read"
        return when {
            size != RootHelper.SCREEN -> "the screen is ${size.width}x${size.height}: the board of this app is for ${RootHelper.SCREEN.width}x${RootHelper.SCREEN.height}"
            events.dropLast(1).any { it.x !in 0 until size.width || it.y !in 0 until size.height } -> "a point is not on the screen"
            else -> null
        }
    }

    private fun release(at: TouchEvent): Boolean {
        repeat(UP_TRIES) {
            try {
                if (injector.inject('u', at.x, at.y)) return true
            } catch (_: Throwable) {
                // an UP that did not go in is tried again: a second UP does nothing
            }
        }
        return false
    }

    companion object {
        const val NS_IN_MS = 1_000_000L

        /** The move time of the game. A touch that is still not complete then gets its UP at once: the game has ended the move. */
        const val LAST_MS = 5_000

        /** The longest list, and the longest real touch that is called sent: what the service allows for a move of [LAST_MS] (`route_limit.limit_ms`: the move time less 150 ms; `bridge/core.py`, `result`). */
        const val LONGEST_MS = LAST_MS - 150

        /** The longest pause in a list. Every profile of the tools is below it (the longest is a rest of 400 ms). */
        const val LONGEST_PAUSE_MS = 500

        /** The shortest pause before a MOVE: the pause of the profile fast-hold. A shorter one is not proven on the game. */
        const val SHORTEST_PAUSE_MS = 8

        /** The service makes 626 events at most. */
        const val MOST_EVENTS = 1_000

        /** A real gap above this ends the touch: UP and a fault. It is above [LONGEST_PAUSE_MS], so a list that passes the list rule cannot fail here by its own pause. */
        const val LONGEST_GAP_MS = 1_000

        /** Later than this after its planned time, and the touch is not called sent: the pause of fast-hold, so each event goes in before the planned time of the next one. */
        const val EVENT_LATE_MS = 8

        /** The whole touch longer than its list by more than this, and it is not called sent. */
        const val TOTAL_LATE_MS = 8
        private const val LONGEST_GAP_NS = LONGEST_GAP_MS * NS_IN_MS
        private const val UP_TRIES = 3

        /** The reason why this list is never played, or null. The app asks it before the list goes out, the helper asks it again. */
        fun whyNot(events: List<TouchEvent>): String? {
            val steps = events.zipWithNext { a, b -> b.ms - a.ms }
            return when {
                events.size > MOST_EVENTS -> "the list has more than $MOST_EVENTS events"
                events.size < 3 || events.first().kind != 'd' || events.last().kind != 'u' || events.subList(1, events.size - 1).any { it.kind != 'm' } -> "the list is not one DOWN, the moves and one UP"
                events.dropLast(1).any { !RootHelper.BOARD.has(it.x, it.y) } -> "a point is not on the board"
                events.first().ms != 0 || steps.any { it < 0 } -> "the time of the list goes back"
                events.last().ms > LONGEST_MS -> "the list is longer than $LONGEST_MS ms"
                steps.dropLast(1).any { it < SHORTEST_PAUSE_MS } -> "a pause before a MOVE is shorter than $SHORTEST_PAUSE_MS ms"
                steps.any { it > LONGEST_PAUSE_MS } -> "a pause of the list is longer than $LONGEST_PAUSE_MS ms"
                else -> null
            }
        }
    }
}
