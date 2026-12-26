package dev.autospinner.client.test

import dev.autospinner.client.net.Device
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.root.RootHelper
import dev.autospinner.client.root.Timing
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.Played
import dev.autospinner.client.session.TouchPlayer
import dev.autospinner.client.ui.Bar
import dev.autospinner.client.ui.Fingers
import dev.autospinner.client.ui.Helpers
import dev.autospinner.client.ui.KeyRest
import dev.autospinner.client.ui.Moves
import dev.autospinner.client.ui.Tone
import dev.autospinner.client.ui.Windows

/**
 * The app has two ways to a touch: the overlay (a session, a plan and a GO of the PC, above the game) and the test screen (two fixed lists into our own screen, no PC). They never exist at the
 * same time. This class holds the two locks of the settings screen:
 *
 * - The key of the test screen is dead while the overlay runs and until the worker of a closed overlay has ended ([overlay]), and it opens nothing when the settings screen is not the whole screen or the
 *   tap on it is not a proof of that ([invite]).
 * - "Start overlay" is dead while a test screen is open, or its worker has not ended ([whyNoOverlay]).
 *
 * The test screen opens only after a tap on that key in this app process ([enter]): a start by another way, and a screen that Android makes again by itself, end at once.
 */
class Ways {
    private var invited = false
    private val open = HashSet<Any>()
    private var workers = 0 // of overlays: the one that runs, and one that was closed and has not ended

    /**
     * The worker of an overlay begins. It ends some seconds after "Close overlay": it first ends the move that has started, and its root helper. Until the caller calls the answer, no test screen opens: before
     * issue #112 it opened, and the start of its helper failed with "A root helper is in use already".
     */
    @Synchronized
    fun overlay(): () -> Unit {
        workers++
        return { synchronized(this) { workers-- } }
    }

    /**
     * The key of the settings screen. Null: the test screen may open, one time. Else the reason why the key opens nothing.
     * [notWhole]: why the settings screen is not the whole screen ([Whole]), or why the tap on the key does not prove it ([KeyTap]); null when both say yes.
     */
    @Synchronized
    fun invite(overlayRuns: Boolean, notWhole: String?): String? {
        if (overlayRuns || workers > 0) return OVERLAY_RUNS
        if (notWhole != null) return "$SETTINGS_NOT_WHOLE: $notWhole"
        invited = true
        return null
    }

    /** The settings screen is in front again: a tap on the key that opened no screen does not count any more. */
    @Synchronized
    fun lapse() {
        invited = false
    }

    /** A test screen starts. False: nobody tapped the key for it, or the overlay runs. Then it must end at once, and it is not open. */
    @Synchronized
    fun enter(screen: Any, overlayRuns: Boolean): Boolean {
        val asked = invited
        invited = false
        if (!asked || overlayRuns || workers > 0) return false
        open += screen
        return true
    }

    /** The test screen has gone, and its worker has ended: no touch of it is under way. */
    @Synchronized
    fun leave(screen: Any) {
        open -= screen
    }

    /** Null: the overlay may start. Else the reason why "Start overlay" is dead. */
    @Synchronized
    fun whyNoOverlay(): String? = if (invited || open.isNotEmpty()) TEST_OPEN else null

    companion object {
        /** The one object of the app process. */
        val app = Ways()
        const val OVERLAY_RUNS = "Close overlay first, and wait some seconds until its last move is over. The test screen and the overlay never run at the same time"
        const val SETTINGS_NOT_WHOLE = "The test screen opens only from a settings screen that is the whole screen (no floating window, no split screen, no keyboard)"
        const val TEST_OPEN = "Close the test screen first, and wait until its last touch is over. The overlay and the test screen never run at the same time"
    }
}

/** What Android says about our own app at this moment. Each function is cheap and waits for nothing: [Guard] asks them directly before the helper plays. */
interface Front {
    /** Android names our process as the one in front (importance "foreground": it has the screen that the user sees and uses). */
    fun ours(): Boolean

    /** The test screen is resumed. */
    fun resumed(): Boolean

    /** The window of the test screen has the input focus: no dialog, no shade and no other app is above it. */
    fun focused(): Boolean

    /** The pad of the test screen (a view that no touch can change) covers the whole board rectangle, so no key can be below a point of a list. */
    fun covers(): Boolean

    /**
     * Null: the window of the test screen IS THE WHOLE SCREEN at this moment, not moved and not scaled ([Whole]). Else the reason.
     * [covers] alone uses the numbers of the layout, and a window that is shown smaller or at another place can have the layout numbers of a whole screen.
     */
    fun whole(): String?
}

/**
 * The guard in code: nothing is played when the overlay runs, when the test screen of OUR app is not the screen in front with the window focus, or when its window is not the whole screen
 * (a split screen, a floating window, a window that is moved or scaled: the helper touches places of the real display). It does not depend on the care of the user.
 *
 * [why] asks the app side. It waits for nothing, and [Gate] asks it again as the last thing before the root helper gets the list.
 * [why] with a [Device] judges the phone-state check of the root helper (awake, the game, the display). That check costs some `dumpsys` calls, so [Trial] asks it before the windows go away.
 * The helper of work order 124 can say "the game is in front" or not, and nothing else: it cannot name our package. So "OUR app is in front" comes from Android inside the app ([Front]),
 * and the helper only adds that the game is NOT the focused window.
 */
class Guard(private val overlayRuns: () -> Boolean, private val front: Front) {
    fun why(): String? = when {
        overlayRuns() -> Ways.OVERLAY_RUNS
        !front.resumed() -> NOT_RESUMED
        !front.focused() -> NO_FOCUS
        !front.ours() -> NOT_OURS
        else -> front.whole()?.let { "$NOT_WHOLE: $it" } ?: if (front.covers()) null else NOT_COVERED
    }

    fun why(device: Device): String? = when {
        !device.awake -> ASLEEP
        device.gameForeground -> GAME
        device.display != SCREEN -> "The root helper reads the screen as ${device.display.take(20)}. The lists are for $SCREEN"
        else -> null
    }

    companion object {
        const val NOT_RESUMED = "The test screen is not in front"
        const val NO_FOCUS = "The test screen does not have the window focus: a dialog or another window is above it"
        const val NOT_OURS = "Android does not name this app as the app in front"
        const val NOT_COVERED = "The pad of the test screen does not cover the board rectangle"
        const val NOT_WHOLE = "The test screen is not the whole screen"
        const val ASLEEP = "The root helper says: the screen is off"
        const val GAME = "The root helper says: the game is in front. The test screen never plays there"
        val SCREEN = "${RootHelper.SCREEN.width}x${RootHelper.SCREEN.height}"
    }
}

/**
 * The last thing before the root helper. It lets through only one of the two constant lists, and only when [Guard.why] is null at this moment: the windows of the app are away then, and the DOWN
 * is the next thing that happens. Everything else is [Played.NotSent], and the helper is not asked.
 * [still]: the Yes of this play still counts (the screen was not paused after it, [Desk.still]).
 */
class Gate(private val helper: TouchPlayer, private val guard: Guard, private val still: () -> Boolean = { true }) : TouchPlayer {
    override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
        if (Lists.entries.none { it.events == events }) return Played.NotSent(NOT_A_LIST)
        if (!still()) return Played.NotSent(VOID)
        guard.why()?.let { return Played.NotSent(it) }
        return helper.play(events, downBeforeMs)
    }

    companion object {
        const val NOT_A_LIST = "This is not one of the two lists of the test screen"
        const val VOID = "The test screen was paused after this Yes: it does not count any more. Ask again"
    }
}

/**
 * One question before each play, and one play for one Yes. Main thread only, but for the answer of [still].
 * Yes takes no tap in the first [KeyRest.DEAD_MS] after the question came: a second tap on the screen must not answer a question that the user did not read.
 * Each of the two taps (on the list and on Yes) must be a proof that the window is the whole screen ([KeyTap]): a tap that is not one asks nothing and plays nothing, and [why] says it.
 */
class Desk(private val clock: Clock) {
    /** The list that the open question names. */
    var asked: Lists? = null
        private set

    /** A play is under way. */
    var busy = false
        private set
    private var since = 0L

    /** Why the last tap on a list or on Yes did not count as a proof, for the screen. Null: it counted, or it was not judged. */
    var why: String? = null
        private set

    @Volatile
    private var pauses = 0

    /** False: no question now. A play is under way, or [tap] is not a proof ([why]). */
    fun ask(list: Lists, tap: KeyTap?): Boolean {
        why = null
        if (busy) return false
        why = KeyTap.why(tap)
        if (why != null) {
            asked = null
            return false
        }
        asked = list
        since = clock.now()
        return true
    }

    fun no() {
        asked = null
    }

    /** The screen is not in front any more: the question is gone, and a Yes whose play has not reached the helper does not count any more ([still]). */
    fun paused() {
        asked = null
        pauses++
    }

    /**
     * The list to play now, or null: no question is open, a play is under way, the question is too young, or [tap] is not a proof. A tap that is not a proof also ends the question ([why]):
     * one question has one answer.
     */
    fun yes(tap: KeyTap?): Lists? {
        why = null
        val list = asked ?: return null
        if (busy || clock.now() - since < KeyRest.DEAD_MS) return null
        asked = null
        why = KeyTap.why(tap)
        if (why != null) return null
        busy = true
        return list
    }

    /** Ask it directly after [yes]. The answer says, on any thread and at any later time: the screen was not paused since then. */
    fun still(): () -> Boolean {
        val at = pauses
        return { at == pauses }
    }

    /** The play has ended. The next one needs a new question. */
    fun done() {
        busy = false
    }
}

/**
 * One play of the test screen, on its worker thread. The way to the touch is the one of a real move: [Moves.ready] (the real fingers), [Moves.play] (both windows away, the helper, the bar back),
 * with [Fingers] and the windows of `Overlay`. In front of the helper stands [Gate].
 *
 * It has no network, no token, no plan and no state machine. It does not know the settings: the stored NO TOUCH box is not read and never changed (the question on the screen is the permission).
 */
class Trial(
    private val windows: Windows,
    fingers: Fingers,
    private val helpers: Helpers,
    private val clock: Clock,
    private val guard: Guard,
    private val timing: () -> Timing?,
    private val log: (String) -> Unit,
) {
    @Volatile
    private var still: () -> Boolean = { true }
    private val moves = Moves(windows, fingers, Gate(helpers, guard) { still() }, clock, { false }, log)

    /** Puts the bar TEST on the display and starts the root helper (the phone can ask for root now). Returns the text for the screen. */
    fun begin(): String {
        try {
            windows.show(BAR, null)
        } catch (e: Exception) {
            keep(e)
            return said("The bar TEST is not on the display (${e.message}). Nothing can be played")
        }
        val device = try {
            helpers.device() // it starts a helper when none lives, also when the screen is not in front yet
        } catch (e: Exception) {
            keep(e)
            return said(e.message ?: NO_ANSWER)
        }
        return said(guard.why(device) ?: guard.why() ?: READY)
    }

    /**
     * Plays [list] one time, or nothing. Returns the text for the screen.
     * [still]: the Yes still counts. A play can wait behind the start of the helper (the root question); a screen that was paused in that time plays nothing when it is back.
     */
    fun play(list: Lists, still: () -> Boolean = { true }): String {
        this.still = still
        log("play ${list.name}: asked (${list.events.size} events, ${list.ms} ms)")
        (if (still()) whyNot() else Gate.VOID)?.let { return said("play ${list.name}: $NOTHING: $it") }
        moves.ready()
        val played = moves.play(list.events, clock.now() + DOWN_WITHIN_MS)
        val times = if (played is Played.NotSent) null else timing() // the helper was asked: its numbers are of this play
        val result = when (played) {
            is Played.Sent -> "sent"
            is Played.Uncertain -> "uncertain (${moves.doubt}): ${played.why.take(TEXT)}"
            is Played.NotSent -> "$NOTHING: ${played.why.take(TEXT)}"
        }
        val after = if (played is Played.NotSent) "" else " | at the end: " + (guard.why() ?: "the test screen is still in front")
        return said("play ${list.name}: $result | helper: ${times?.let(::numbers) ?: "no times"}$after")
    }

    /** The guard of the app, then the phone-state check of the helper (it starts a helper when none lives). Null: a play may begin. */
    private fun whyNot(): String? = guard.why() ?: try {
        guard.why(helpers.device())
    } catch (e: Exception) {
        keep(e)
        e.message ?: NO_ANSWER
    }

    private fun keep(e: Exception) {
        if (e is InterruptedException) Thread.currentThread().interrupt()
    }

    private fun said(text: String) = text.also(log)

    companion object {
        /**
         * No DOWN later than this after the windows began to go away: then the helper refuses ("too late for the DOWN"). It is the longest time between the last look of the guard and the
         * touch. Emulator: the windows were away after 39 to 51 ms, the look of the guard took 1 to 3 ms, and the DOWN was at the screen 46 to 64 ms after the start of this time.
         * NOT measured on the phone: a phone that needs longer plays nothing and says so ("too late for the DOWN").
         */
        const val DOWN_WITHIN_MS = 300L
        const val NOTHING = "nothing was played"
        const val READY = "Ready: the root helper answers. Choose a list"
        const val NO_ANSWER = "The root helper did not answer"
        private const val TEXT = 200

        /** The bar of the test screen: one status line, no key. */
        val BAR = Bar("TEST | this bar has no key | it goes away while the helper plays: hands off until it is back", Tone.NORMAL, emptyList())

        /** The times of the helper for the log: the planned total, the real total, the largest lateness of one event, the gaps. */
        fun numbers(t: Timing) = "planned ${t.plannedMs} ms, real ${ms(t.realUs)} ms, largest lateness ${ms(t.latestUs)} ms, gaps ${ms(t.shortestUs)} to ${ms(t.longestUs)} ms, DOWN to UP ${t.upMs - t.downMs} ms"

        private fun ms(us: Long) = "${us / 1_000}.${(us % 1_000).toString().padStart(3, '0')}"
    }
}
