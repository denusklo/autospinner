package dev.autospinner.client.ui

import android.view.MotionEvent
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
 *
 * A REAL finger (work order 178): [down], [drag], [up] and [cancel], in pixels of the screen. The rig gives its touch to the windows as Android does, and does with it what the views do. [game] is what the game got.
 */
class PaneRig(act: (Int, Request) -> Act, noTouch: Boolean = false, get: (String) -> Act = FakeService.OLD, noGo: Boolean = false) {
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
    val marks = KeyRest(clock)
    val signs = KeyRest(clock)

    /** The finger on the panel of the rules and what the panel shows, as `RulesView` has them. */
    val roll = PanelHand()
    private var panel: Panel? = null
    private var shown: Bar? = null

    /** The windows that the window manager cannot remove (a test sets it): `remove` throws for them, and they stay on the screen. */
    val stuck = HashSet<Pane>()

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
            check(pane in on) { "$pane is removed, and it is not there" }
            if (pane in stuck) throw IllegalArgumentException("$pane cannot be removed")
            on.remove(pane)
            log += "-$pane"
            left += pane to clock.now()
            if (pane == Pane.RULES) set(null) // `RulesView.onDetachedFromWindow`
            if (window == pane) window = null // Android: "touched window was removed". The rest of that touch is for nobody
        }

        override fun blank(pane: Pane, on: Boolean) {
            if (on) blank += pane else blank -= pane
        }

        override fun later(ms: Long, then: () -> Unit) = clock.at(ms, then) // the main looper: here it runs when the clock of the test passes that time
    }
    val panes = Panes(glass, fingers, keys, grip, marks, signs)

    /** `RulesView.set`: its first two lines. */
    private fun set(panel: Panel?) {
        roll.set(panel)
        this.panel = panel
    }

    /** The calls of `Overlay` to `Panes` (see [overlayCalls]). */
    private inner class Screen : Windows {
        override fun show(bar: Bar, drawing: Drawing?) {
            if (!panes.open) throw IllegalStateException("closed")
            shown = bar
            if (bar.folded) {
                set(null)
                panes.fold()
            } else {
                panes.bar()
                keys.set(listOfNotNull(bar.fold) + bar.places) // as `BarView.set`: Fold has the first place of the list, then the eight places of the row
                panes.rules(bar.panel != null)
                panes.board(bar.pad != null)
                set(bar.panel)
                bar.panel?.let { panel -> marks.set(panel.rests) } // as `RulesView.set`
                bar.pad?.let { pad -> signs.set(pad.keys.map { Key(it.name, it.tap) }) } // as `BoardView.set`
                panes.result(bar.result != null)
                panes.path(drawing != null)
            }
            log += if (bar.folded) "HANDLE" else bar.status + (if (bar.panel != null) " +panel" else "") + if (bar.pad != null) " +pane" else "" // and `+line` for the line at the top (work order 172)
            if (bar.result != null) log += "+line ${ResultLine.text(bar.result)}"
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

    /** Called for each picture, with its number, directly after the helper took it: the windows are still hidden. */
    var onCapture: (Int) -> Unit = {}

    /** Called when the finger of the helper is down: no window that takes a touch is on the screen. */
    var onPlay: () -> Unit = {}
    private var number = 0
    private val hand = Hand(object : FrameSource {
        override fun capture(): Frame {
            log += "capture"
            onCapture(number + 1)
            return Frame(byteArrayOf(9, (++number).toByte()), clock.now(), device(), Format.RECORDER).also { clock.pass(100) }
        }

        override fun device() = Device(true, true, "1080x2340")
    }, object : TouchPlayer {
        override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
            val down = clock.now()
            fingers.outside(Fingers.HELPER_DEVICE) // the watcher sees the DOWN of the helper
            onPlay()
            clock.pass(events.last().ms.toLong())
            log += "UP"
            return Played.Sent(down, clock.now())
        }
    }) { log += "helper closed" }

    val service = FakeService(get = get, act = act)

    /** What the switch "no Go" stored, in its order (work order 172). */
    val kept = ArrayList<Boolean>()
    private val client = Client(service.bridge(), Form("127.0.0.1", "1", "x".repeat(24), noTouch = noTouch), Screen(), Helpers { hand }, clock, fingers, noGo, { kept += it }) { lines += it }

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
    fun tap(tap: Tap) = client.tap(tap).also { if (it) taps++ }

    /** How many taps the state machine took. */
    var taps = 0
        private set

    /** The tap of a key reaches the state machine, without the half second of the key (as the tests of `ClientTest` do it). */
    fun key(bar: Bar, label: String) = bar.keys.single { it.label == label }.tap.let { it != null && tap(it) }

    /**
     * A click on the key [label] of [bar], as `BarView` passes it on: only when the half second of that key is over ([KeyRest.takes]), and only when the key is alive. Fold is at place 0 of
     * the list of the keys, each other key behind it. True: the state machine took the tap.
     */
    fun press(bar: Bar, label: String): Boolean {
        val all = listOfNotNull(bar.fold) + bar.places
        val i = all.indexOfFirst { it.label == label }
        val tap = all[i].tap ?: return false
        return keys.takes(i) && tap(tap)
    }

    /** [what], [ms] later. */
    fun <T> after(ms: Long, what: () -> T): T {
        clock.pass(ms)
        return what()
    }

    /** A tap of a real finger on the value [label] of the row [title] of the panel in [bar], where it is on the screen now. True: the state machine took it. */
    fun mark(bar: Bar, title: String, label: String): Boolean {
        val panel = bar.panel ?: return false
        return poke(panel, panel.keys.indexOf(panel.rows.single { it.title == title }.lines.flatMap { it.keys }.single { it.label == label }))
    }

    /** A tap of a real finger on the switch "no Go" in the head of the panel. */
    fun flip(bar: Bar) = bar.panel != null && poke(bar.panel, bar.panel.keys.size)

    /** A tap of a real finger on the middle of the key number [i] of [panel]. True: the state machine took it. */
    fun poke(panel: Panel, i: Int): Boolean {
        val (x, y) = middle(panel, i)
        val before = taken
        down(x, y)
        up(x, y)
        return taken > before
    }

    /** The middle of the key number [i] of [panel] in pixels of the screen, where the list is now: it can be above or below the window of the rows. The last number is the switch "no Go". */
    fun middle(panel: Panel, i: Int): Pair<Int, Int> {
        val lines = PanelLines(panel)
        val (at, y) = if (i == lines.keys.size) PanelPlace.NO_GO to 0 else lines.keys[i] to roll.top - roll.offset
        return Pane.RULES.left + (at.left + at.right) / 2 to Pane.RULES.top + y + (at.top + at.bottom) / 2
    }

    // ---- a real finger, with the rules of Android 10 (InputDispatcher, `findTouchedWindowTargetsLocked`) for windows without FLAG_SPLIT_TOUCH: no window of the app has it

    /** What the game got of the real fingers. */
    val game = ArrayList<String>()

    /** How many taps of the real finger on the panel and on the keys of the bar the state machine took. */
    var taken = 0
        private set
    private var held = 0 // the fingers that are on the glass
    private var window: Pane? = null // the window of the app that has this touch until all fingers are up; null: the game ([ofGame]), or nobody
    private var ofGame = false
    private var pressed = -1 // the key of the bar on which the finger came down

    /** A finger comes down. The first one: the uppermost window that takes a touch there gets it, and each window above that one that asked for it hears "outside". Each further finger goes to the window of the first one. */
    fun down(x: Int, y: Int) {
        if (held++ > 0) return tell(MotionEvent.ACTION_POINTER_DOWN, x, y)
        for (pane in on.toList().reversed()) {
            if (pane.touch && x in pane.left until pane.left + pane.width && y in pane.top until pane.top + pane.height) {
                window = pane
                return tell(MotionEvent.ACTION_DOWN, x, y)
            }
            if (pane.watch) fingers.outside(SCREEN)
        }
        ofGame = true
        tell(MotionEvent.ACTION_DOWN, x, y)
    }

    /** The finger moves to this place: its window hears it, wherever the place is. */
    fun drag(x: Int, y: Int) = tell(MotionEvent.ACTION_MOVE, x, y)

    /** One finger leaves the glass. */
    fun up(x: Int, y: Int) {
        if (--held > 0) return tell(MotionEvent.ACTION_POINTER_UP, x, y)
        tell(MotionEvent.ACTION_UP, x, y)
        window = null
        ofGame = false
    }

    /** Android takes the touch away from its window (a gesture of the system). The finger is still on the glass. */
    fun cancel(x: Int, y: Int) {
        tell(MotionEvent.ACTION_CANCEL, x, y)
        window = null
        ofGame = false
    }

    /** What the view of the window does with it: `dispatchTouchEvent` of each view tells [fingers]; `RulesView.onTouchEvent`; a click on a key of the bar, as Android makes one. */
    private fun tell(action: Int, x: Int, y: Int) {
        if (ofGame) {
            game += "$action $x,$y"
            return
        }
        val pane = window ?: return
        if (action == MotionEvent.ACTION_DOWN) fingers.down(pane)
        if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) fingers.up(pane)
        if (pane == Pane.RULES) {
            val key = roll.touch(action, (x - pane.left).toFloat(), (y - pane.top).toFloat(), clock.now())
            if (marks.takes(key)) panel?.tap(key)?.let { if (tap(it)) taken++ }
        }
        if (pane == Pane.BAR) {
            val at = if (y >= pane.top + 77) x / 135 else if (y < pane.top + 77 && x >= 957) -2 else -1 // the row of eight keys, the key Fold (`BarView`)
            if (action == MotionEvent.ACTION_DOWN) pressed = at
            val bar = shown!!
            val key = if (action != MotionEvent.ACTION_UP || at != pressed || at == -1) null else if (at == -2) bar.fold else bar.places[at]
            val first = listOfNotNull(bar.fold).size
            if (key?.tap != null && keys.takes(if (at == -2) 0 else first + at) && tap(key.tap)) taken++
        }
    }

    /** A tap of a real finger on the key [label] of the bar that is shown. True: the state machine took it. */
    fun finger(label: String): Boolean {
        val i = shown!!.places.indexOfFirst { it.label == label }
        val before = taken
        down(135 * i + 67, Pane.BAR.top + 130)
        up(135 * i + 67, Pane.BAR.top + 130)
        return taken > before
    }

    /**
     * A finger on the middle of the part number [i] of the pane "Board", as `BoardView` passes it on: the part at that place of the window ([PadPlace.at]), only when the half second of that part is over,
     * and only when it is alive.
     */
    fun touch(bar: Bar, i: Int): Boolean {
        val at = PadPlace.keys[i].let { PadPlace.at((it.left + it.right) / 2f, (it.top + it.bottom) / 2f) }
        fingers.down(Pane.BOARD)
        fingers.up(Pane.BOARD)
        val tap = bar.pad?.keys?.get(at)?.tap ?: return false
        return signs.takes(at) && tap(tap)
    }

    /** A click on the handle, as `HandleView` passes it on: only when its half second is over. */
    fun pressHandle() = grip.takes(0) && tap(Tap.Unfold)
    fun alive(bar: Bar) = bar.keys.filter { it.tap != null }.map { it.label }
    val touches get() = log.count { it == "UP" }

    /** What the service heard about each touch. */
    fun told() = service.seen.filter { it.call == "result" }.map { it.fields["touch"] }

    companion object {
        /** A device that is the touch screen of a phone. */
        const val SCREEN = 4

        fun source(name: String) = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "android/app/src/main/kotlin/dev/autospinner/client/ui/$name") }.first { it.isFile }.readText()

        /** Each call of `Overlay` to `Panes`, in the order of the source. */
        fun overlayCalls() = Regex("""panes\.(\w+)\(""").findAll(source("Overlay.kt")).map { it.groupValues[1] }.toList()
    }
}
