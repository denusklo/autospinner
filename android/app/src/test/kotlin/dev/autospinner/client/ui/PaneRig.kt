package dev.autospinner.client.ui

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.Device
import dev.autospinner.client.net.FakeService
import dev.autospinner.client.net.Format
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.Request
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.FrameSource
import dev.autospinner.client.session.Played
import dev.autospinner.client.session.Tap
import dev.autospinner.client.session.TouchPlayer
import java.io.File
import java.util.Collections

/**
 * The whole app without Android, with the REAL rules of the windows (review 150, H1 and M1). Of the app: `Client`, the state machine, the HTTP client, `Moves`, `HiddenFrames`, `Fingers`,
 * `KeyRest` and `Panes`. Made up: the service (it answers with rows of recorded conversations), the helper (pictures of 2 bytes, a finger that writes down that it played), the clock, and the
 * glass, which is the list of the windows that are on the screen.
 *
 * [Screen] makes the calls of `Overlay` to `Panes`, in the order of `Overlay`, without the views and without the wait for the display. [overlayCalls] reads the calls from the source of
 * `Overlay`, and a test compares them with the list that [Screen] is written for. The tests of `ClientTest` and `MovesTest` have a made-up [Windows]: they cannot see what `Panes` does to a
 * finger.
 *
 * One thread: the worker of [run] makes each call, also the taps of [user], which is called inside `show` as the user who sees the bar.
 */
class PaneRig(act: (Int, Request) -> Act, noTouch: Boolean = false) {
    /** A clock that only the test moves. [at]: what happens at a later time, while somebody waits ([sleep]). */
    class Ticks : Clock {
        @Volatile private var time = 1_000_000L
        private val due = ArrayList<Pair<Long, () -> Unit>>()
        override fun now() = time
        override fun sleep(ms: Long) = pass(ms)

        /** [what] happens [ms] from now. */
        fun at(ms: Long, what: () -> Unit) {
            due += (time + ms) to what
        }

        fun pass(ms: Long) {
            val end = time + ms
            while (true) {
                val next = due.filter { it.first <= end }.minByOrNull { it.first } ?: break
                due.remove(next)
                time = maxOf(time, next.first)
                next.second()
            }
            time = end
        }
    }

    val clock = Ticks()
    val fingers = Fingers(clock)
    val keys = KeyRest(clock)
    val grip = KeyRest(clock)

    /** In their order: each window that came (`+BAR`) or left (`-BAR`), each bar that was shown (its status line, or `HANDLE`), `capture`, `UP`, and what a test writes. */
    val log: MutableList<String> = Collections.synchronizedList(ArrayList())

    /** The log of the phone. */
    val lines: MutableList<String> = Collections.synchronizedList(ArrayList())

    /** The windows that are on the screen. */
    val on = LinkedHashSet<Pane>()

    /** The windows that draw nothing. */
    val blank = LinkedHashSet<Pane>()

    /** When each window left the screen (the time of the clock), in the order of the log. */
    val left = ArrayList<Pair<Pane, Long>>()
    private val glass = object : Glass {
        override fun add(pane: Pane) {
            check(on.add(pane)) { "$pane is added twice" }
            log += "+$pane"
        }

        override fun remove(pane: Pane) {
            check(on.remove(pane)) { "$pane is removed, and it is not there" }
            log += "-$pane"
            left += pane to clock.now()
        }

        override fun blank(pane: Pane, on: Boolean) {
            if (on) blank += pane else blank -= pane
        }

        override fun later(ms: Long, then: () -> Unit) = clock.at(ms, then) // the main looper: here it runs when the clock of the test passes that time
    }
    val panes = Panes(glass, fingers, keys, grip)

    /** The calls of `Overlay` to `Panes` (see [overlayCalls]). */
    private inner class Screen : Windows {
        override fun show(bar: Bar, drawing: Drawing?) {
            if (!panes.open) throw IllegalStateException("closed")
            if (bar.folded) {
                panes.fold()
            } else {
                panes.bar()
                keys.set(listOfNotNull(bar.fold) + bar.keys + listOfNotNull(bar.enemy)) // as `BarView.set`: Fold has the first place of the list
                panes.path(drawing != null)
            }
            log += if (bar.folded) "HANDLE" else bar.status
            views++
            user(bar)
        }

        override fun hide() {
            if (!panes.open || !panes.picture()) throw IllegalStateException("no picture")
            panes.path(false)
        }

        override fun unhide() = panes.back()

        override fun away() {
            val free = panes.away()
            if (!panes.open || !free) throw IllegalStateException("no move")
        }
    }

    private var number = 0
    private val hand = Hand(object : FrameSource {
        override fun capture(): Frame {
            log += "capture"
            return Frame(byteArrayOf(9, (++number).toByte()), clock.now(), device(), Format.RECORDER).also { clock.pass(100) }
        }

        override fun device() = Device(true, true, "1080x2340")
    }, object : TouchPlayer {
        override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
            val down = clock.now()
            fingers.outside(Fingers.HELPER_DEVICE) // the watcher sees the DOWN of the helper
            clock.pass(events.last().ms.toLong())
            log += "UP"
            return Played.Sent(down, clock.now())
        }
    }) { log += "helper closed" }

    val service = FakeService(act = act)
    private val client = Client(service.bridge(), Form("127.0.0.1", "1", "x".repeat(24), noTouch = noTouch), Screen(), Helpers { hand }, clock, fingers) { lines += it }

    /** The user: called for each bar that the display shows, on the thread of the worker. */
    var user: (Bar) -> Unit = {}

    /** How many bars the display has shown. */
    var views = 0
        private set

    /** The phase of the view that the display shows (the first word of its line in the log of the phone). */
    val phase: String get() = lines.last { " wave " in it && !it.startsWith("move") }.substringBefore(' ')

    /** As `OverlayService`: the windows open, then the worker runs until [close]. */
    fun run() {
        panes.open()
        service.use { client.run() }
    }

    fun close() = client.close()
    fun tap(tap: Tap) = client.tap(tap)

    /** The tap of a key reaches the state machine, without the half second of the key (as the tests of `ClientTest` do it). */
    fun key(bar: Bar, label: String) = bar.keys.single { it.label == label }.tap.let { it != null && client.tap(it) }

    /**
     * A click on the key [label] of [bar], as `BarView` passes it on: only when the half second of that key is over ([KeyRest.takes]), and only when the key is alive. Fold is at place 0 of
     * the list of the keys, each other key behind it. True: the state machine took the tap.
     */
    fun press(bar: Bar, label: String): Boolean {
        val all = listOfNotNull(bar.fold) + bar.keys + listOfNotNull(bar.enemy)
        val i = all.indexOfFirst { it.label == label }
        val tap = all[i].tap ?: return false
        return keys.takes(i) && client.tap(tap)
    }

    /** A click on the handle, as `HandleView` passes it on: only when its half second is over. */
    fun pressHandle() = grip.takes(0) && client.tap(Tap.Unfold)
    fun alive(bar: Bar) = bar.keys.filter { it.tap != null }.map { it.label }
    val touches get() = log.count { it == "UP" }

    /** What the service heard about each touch. */
    fun told() = service.seen.filter { it.call == "result" }.map { it.fields["touch"] }

    companion object {
        fun source(name: String) = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "android/app/src/main/kotlin/dev/autospinner/client/ui/$name") }.first { it.isFile }.readText()

        /** Each call of `Overlay` to `Panes`, in the order of the source. */
        fun overlayCalls() = Regex("""panes\.(\w+)\(""").findAll(source("Overlay.kt")).map { it.groupValues[1] }.toList()
    }
}
