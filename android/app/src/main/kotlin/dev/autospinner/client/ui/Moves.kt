package dev.autospinner.client.ui

import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.root.Timing
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.Played
import dev.autospinner.client.session.TouchPlayer
import dev.autospinner.client.test.TestLog
import java.io.File

/**
 * The finger of the app: the one of the root helper, and around it what the app itself can do and know about a move. The worker thread only.
 *
 * - NO TOUCH (the switch of the settings screen): [Played.NotSent], and the helper is never asked to play.
 * - [ready], in the phase MOVING and before the last look of the state machine at Stop: no move while a real finger is on the bar or was seen less than [Fingers.QUIET_MS] ago. It waits for that,
 *   [WAIT_MS] at most. The bar still has its key Stop then. A finger that stays: [Played.NotSent]. So is one that was on a panel when its window left, until the next touch ([Fingers.rests]).
 * - [play]: the bar and the path leave the screen before the helper plays, and the bar comes back after the UP. So nothing of the app is above the board when the touch comes, and no tap can land on the bar while
 *   the finger moves. ONE window stays, by the word of the owner: the line at the top of the screen (work order 172, [Pane.RESULT]). It takes no touch; Android then marks the touch as "partly covered" (0x2), as
 *   a finger of the owner while the bar is there. A touch that the bar saw while it went away: [Played.NotSent], because nobody would see that finger lift.
 * - A move is [Played.Uncertain] when the helper says so (a fault; `late: ...`, the whole list but not on time), and also when the helper said `sent` but the windows of the app saw a real finger
 *   between [ready] and the UP, or a second touch of the helper's device ([TOUCHED]). The state machine then tells the service `uncertain`, auto stops, and the bar is brown.
 *
 * What the app sees during a move comes from the small window outside the screen ([Fingers]). The log says for each move if that window saw the DOWN of the helper. When it did not, the app was
 * blind for that move: then "hands off" is a rule that only the user can keep. A finger that was on the game before the move and stays there is never seen.
 *
 * The log also has one line for each move with the times that the helper measured ([times]), when the finger is one that measures ([Timed]: the helper of a game move). The test screen writes this line
 * itself, for its own finger. The overlay also keeps this one line in the private log file of the app ([keep]): logcat is a ring, not a record.
 */
class Moves(private val windows: Windows, private val fingers: Fingers, private val player: TouchPlayer, private val clock: Clock, private val noTouch: () -> Boolean, private val log: (String) -> Unit = {}) : TouchPlayer {
    private class Ready(val fromMs: Long, val why: String?, val mark: Long)

    private var ready: Ready? = null

    /** One word for the bar and the log: why the last move is not sure ([TOUCHED], [LATE], [FAULT]). Null: it is sure, or there was none. */
    @Volatile
    var doubt: String? = null
        private set

    /** The app starts something new: the doubt of the last move is not shown any more. */
    fun forget() {
        doubt = null
    }

    /** Called when the state machine says MOVING. It changes nothing on the screen. */
    fun ready() {
        doubt = null
        val from = clock.now()
        if (noTouch()) {
            ready = Ready(from, NO_TOUCH, 0)
            return
        }
        val mark = fingers.quiet(WAIT_MS)
        ready = Ready(from, if (mark != null) null else if (fingers.rests()) PANEL else FINGER, mark ?: 0)
        log("move: waited ${clock.now() - from} ms for the fingers")
    }

    override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
        val r = ready ?: return said(Played.NotSent("The app was not ready for a move"), null)
        ready = null // one use
        if (r.why != null) return said(Played.NotSent(r.why), r)
        try {
            try {
                windows.away()
            } catch (e: Throwable) {
                if (e is InterruptedException) Thread.currentThread().interrupt()
                return said(Played.NotSent("The windows of the app did not go away"), r)
            }
            if (fingers.seen() != r.mark) return said(Played.NotSent(CAME), r)
            log("move: the windows are away ${clock.now() - r.fromMs} ms after MOVING")
            fingers.moving(true)
            val played = try {
                player.play(events, downBeforeMs)
            } catch (e: Throwable) {
                Played.Uncertain(e.javaClass.simpleName)
            } finally {
                fingers.moving(false)
            }
            val own = fingers.own()
            val touched = fingers.seen() != r.mark || own > 1
            log("move: the app saw ${if (touched) "a real finger" else "no real finger"} and $own DOWN of the helper" + if (own == 0 && played !is Played.NotSent) " (BLIND: it cannot see a finger during a move)" else "")
            if (played !is Played.NotSent && player is Timed) log("$HELPER${measured(player)?.let { times(it) } ?: "no times"}") // the helper was asked: its numbers are of this play
            return said(if (played is Played.Sent && touched) Played.Uncertain("$TOUCHED: the app saw a real finger on the screen during the move. The whole list was played") else played, r)
        } finally {
            windows.unhide()
        }
    }

    private fun measured(finger: Timed) = try {
        finger.lastTiming
    } catch (_: Throwable) {
        null // the line of the log must never change what the move was
    }

    private fun said(played: Played, r: Ready?): Played {
        when (played) {
            is Played.NotSent -> log("move: not sent: ${played.why.take(TEXT)}")
            is Played.Sent -> log("move: sent, DOWN ${r?.let { played.downMs - it.fromMs }} ms after MOVING, DOWN to UP ${played.upMs - played.downMs} ms")
            is Played.Uncertain -> {
                doubt = listOf(TOUCHED, LATE).firstOrNull { played.why.startsWith("$it:") } ?: FAULT
                log("move: uncertain ($doubt): ${played.why.take(TEXT)}")
            }
        }
        return played
    }

    companion object {
        const val WAIT_MS = 1_000L
        const val NO_TOUCH = "Nothing was played: the switch on the settings screen is on"
        const val FINGER = "A finger is on the bar, or the screen was touched a moment ago: no move"
        const val CAME = "A finger came on the screen while the bar went away: no move"

        /** The window of a panel left under a finger ([Fingers.rests]): the next tap of the user says that this finger is up. */
        const val PANEL = "A finger was on the panel when it closed: no move. Lift it, then tap again"

        /** The first word of [Played.Uncertain.why] when the app saw a finger. */
        const val TOUCHED = "touched"

        /** The first word of the helper for a whole list that was not on time (`Timing.LATE` in `root/`, work order 124). */
        const val LATE = "late"
        const val FAULT = "fault"
        private const val TEXT = 200

        /**
         * The times of the helper for the log, in the words of the test screen (`Trial.numbers`): the planned total, the real total, the largest lateness of one event, the smallest gap before a MOVE,
         * the shortest and the longest gap of all events (the shortest is the one before the UP), and DOWN to UP as the service gets it.
         */
        fun times(t: Timing) = "planned ${t.plannedMs} ms, real ${ms(t.realUs)} ms, largest lateness ${ms(t.latestUs)} ms, smallest gap before a MOVE ${ms(t.moveGapUs)} ms, " +
            "gaps ${ms(t.shortestUs)} to ${ms(t.longestUs)} ms, DOWN to UP ${t.upMs - t.downMs} ms"

        private fun ms(us: Long) = "${us / 1_000}.${(us % 1_000).toString().padStart(3, '0')}"

        /** The first words of the line with the times of the helper. [play] writes it after the UP, and it is the only line that [keep] takes. */
        const val HELPER = "move: helper: "

        /**
         * The overlay gives each line of its log to this function (review 137, M2). Only the line with the times of the helper for a game move ([HELPER]) goes to the private log file of the app
         * (`files/test-screen.log`, with its size rule: [KeyRefused.write]), as `TIME game: move: helper: ...`. True: this line was written.
         * - [play] writes this line after the UP. Each other line is refused here before the folder is asked, so no file is opened or written between MOVING and the UP: a write cannot delay a move.
         * - A write that fails is lost: nothing is thrown, nothing is tried again, and nothing is kept for later. An exception here would come out of [play] and make a move that was sent "not sure".
         *   logcat has the line all the same.
         * - It has the times of the helper only: no text of the PC, no address, no token.
         */
        fun keep(folder: () -> File, line: String, clock: Clock): Boolean {
            if (!line.startsWith(HELPER)) return false
            return try {
                KeyRefused.write(File(folder(), TestLog.NAME), "${clock.now()} game: $line")
                true
            } catch (_: Throwable) {
                false
            }
        }
    }
}
