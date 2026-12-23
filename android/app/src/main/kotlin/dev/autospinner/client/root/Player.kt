package dev.autospinner.client.root

import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.session.Played

/** The steady clock of the phone in nanoseconds (`SystemClock.elapsedRealtimeNanos`), and a wait on it. */
interface Ticker {
    fun nanos(): Long
    fun sleep(ms: Long)
}

/** Puts one event into Android. False or an exception: the event did not go in. */
fun interface Injector {
    fun inject(kind: Char, x: Int, y: Int): Boolean
}

/** The rectangle that the finger must not leave; all four edges belong to it. */
data class Area(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    fun has(x: Int, y: Int) = x in left..right && y in top..bottom
}

/**
 * Plays one finished event list. The timing is that of `drag.py` over USB: wait the pause of the list, inject, and never make up for a delay, so two events are never closer than the list says.
 * The UP is in a `finally` block. It comes at the last point, as the UP of the touch tool does.
 */
class Player(private val ticker: Ticker, private val injector: Injector) {
    /** The times between the injections of the last play, in microseconds. */
    var gapsUs = emptyList<Long>()
        private set

    /** [Played.NotSent] only when nothing was injected. No DOWN after [downBeforeMs]. */
    fun play(events: List<TouchEvent>, area: Area, downBeforeMs: Long): Played {
        gapsUs = emptyList()
        whyNot(events, area)?.let { return Played.NotSent(it) }
        val down = ticker.nanos()
        if (down / NS_IN_MS > downBeforeMs) return Played.NotSent("too late for the DOWN")
        val times = ArrayList<Long>(events.size)
        times += down
        var at = events.first()
        var fault: String? = null
        val released: Boolean
        try {
            if (!injector.inject('d', at.x, at.y)) fault = "Android did not take the DOWN"
            for (i in 1 until events.size) {
                if (fault != null) break
                val next = events[i]
                val pause = next.ms - events[i - 1].ms
                if (pause > 0) ticker.sleep(pause.toLong())
                val now = ticker.nanos()
                if (now - times.last() > LONGEST_GAP_NS) fault = "a gap of more than 1 s before event $i"
                else if (now - down > LAST_MS * NS_IN_MS) fault = "the touch took more than $LAST_MS ms"
                else {
                    times += now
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
        gapsUs = times.zipWithNext { a, b -> (b - a) / 1_000 }
        if (!released) return Played.Uncertain("Android did not take the UP: the finger can still be down. ${fault.orEmpty()}")
        if (fault == null && up - times.last() > LONGEST_GAP_NS) fault = "the UP took more than 1 s"
        return if (fault == null) Played.Sent(down / NS_IN_MS, up / NS_IN_MS) else Played.Uncertain("$fault. The finger is up")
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
        const val LONGEST_MS = 5_000 // the move time of the game
        const val LONGEST_GAP_MS = 1_000

        /** Small delays add up on a busy phone. A slow touch still plays the planned route, so it is not cut before the game itself has ended the move for sure. */
        const val LAST_MS = LONGEST_MS + 1_000
        private const val LONGEST_GAP_NS = LONGEST_GAP_MS * NS_IN_MS
        private const val UP_TRIES = 3

        /** The reason why this list is never played, or null. */
        fun whyNot(events: List<TouchEvent>, area: Area): String? {
            val steps = events.zipWithNext { a, b -> b.ms - a.ms }
            return when {
                events.size < 3 || events.first().kind != 'd' || events.last().kind != 'u' || events.subList(1, events.size - 1).any { it.kind != 'm' } -> "the list is not one DOWN, the moves and one UP"
                events.dropLast(1).any { !area.has(it.x, it.y) } -> "a point is not on the board"
                events.first().ms != 0 || steps.any { it < 0 } -> "the time of the list goes back"
                events.last().ms > LONGEST_MS -> "the list is longer than $LONGEST_MS ms"
                steps.any { it > LONGEST_GAP_MS } -> "a pause of the list is longer than $LONGEST_GAP_MS ms"
                else -> null
            }
        }
    }
}
