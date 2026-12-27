package dev.autospinner.client.ui

import dev.autospinner.client.net.Cell
import dev.autospinner.client.session.Tap
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Work order 150: which windows of the app are on the screen, where the handle of a folded bar is, the half second of the handle and of an unfold, and (review 150) the shield of the place of
 * a key that left and what `Panes` tells `Fingers`. No Android: [Panes], a list, and a clock that the test moves.
 */
class PanesTest {
    private val clock = PaneRig.Ticks()
    private val fingers = Fingers(clock)
    private val keys = KeyRest(clock)
    private val grip = KeyRest(clock)
    private val marks = KeyRest(clock)
    private val log = ArrayList<String>()

    /** The windows that the window manager cannot remove (work order 153): `remove` throws for them, and they stay. */
    private val stuck = HashSet<Pane>()
    private val glass = object : Glass {
        val on = LinkedHashSet<Pane>()
        val blank = LinkedHashSet<Pane>()
        override fun add(pane: Pane) {
            assertTrue("$pane is added twice", on.add(pane))
            log += "+$pane"
        }

        override fun remove(pane: Pane) {
            assertTrue("$pane is removed, and it is not there", pane in on)
            if (pane in stuck) throw IllegalArgumentException("$pane cannot be removed")
            on.remove(pane)
            log += "-$pane"
        }

        override fun blank(pane: Pane, on: Boolean) {
            if (on) blank += pane else blank -= pane
        }

        override fun later(ms: Long, then: () -> Unit) = clock.at(ms, then) // the main looper
    }
    private val panes = Panes(glass, fingers, keys, grip, marks, KeyRest(clock)) // the last one: the keys of the pane "Board" (work order 162), which `BoardPanesTest` proves

    private fun on() = glass.on.toSet().also { assertEquals("the class knows what the screen has", it, panes.on) }

    /** True: a real finger is down on a window of the app, as `Fingers` knows it. At least [Fingers.QUIET_MS] after the last touch. */
    private fun fingerIsDown() = fingers.quiet(0) == null

    // ---- the windows

    @Test
    fun `folded - the handle and the watcher are on the screen, the bar only as a shield for its half second, and the bar comes back as it was`() {
        panes.open()
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        panes.path(true)
        assertEquals(setOf(Pane.WATCHER, Pane.BAR, Pane.PATH), on())
        panes.fold()
        assertEquals("no path; the window of the bar is still there, as the shield of its place", setOf(Pane.WATCHER, Pane.BAR, Pane.HANDLE), on())
        assertEquals(setOf(Pane.BAR), panes.shields)
        assertTrue(panes.folded)
        clock.pass(KeyRest.DEAD_MS)
        assertEquals("no bar and no path: a window that draws nothing would still take each touch of its frame", setOf(Pane.WATCHER, Pane.HANDLE), on())
        assertEquals(emptySet<Pane>(), panes.shields)
        panes.path(true)
        assertEquals("nothing above the board while the bar is folded", setOf(Pane.WATCHER, Pane.HANDLE), on())
        panes.fold() // the same view again
        assertEquals(setOf(Pane.WATCHER, Pane.HANDLE), on())
        panes.bar()
        assertEquals("the bar is back; the window of the handle is still there, as the shield of its place", setOf(Pane.WATCHER, Pane.HANDLE, Pane.BAR), on())
        assertEquals(setOf(Pane.HANDLE), panes.shields)
        assertFalse(panes.folded)
        clock.pass(KeyRest.DEAD_MS)
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        panes.close()
        assertEquals(emptySet<Pane>(), on())
        assertEquals(listOf("+WATCHER", "+BAR", "+PATH", "-PATH", "+HANDLE", "-BAR", "+BAR", "-HANDLE", "-BAR", "-WATCHER"), log)
    }

    @Test
    fun `a picture and a move are refused while the bar is folded - the handle stays for a picture, and for a move every window but the watcher leaves all the same`() {
        panes.open()
        assertTrue("the bar is on the screen: a picture can be taken (the bar then draws nothing)", panes.picture())
        panes.fold()
        clock.pass(KeyRest.DEAD_MS)
        log.clear()
        assertFalse("folded: no picture", panes.picture())
        assertEquals("nothing was added or removed for it", emptyList<String>(), log)
        assertEquals(setOf(Pane.WATCHER, Pane.HANDLE), on())
        assertFalse("folded: no move", panes.away())
        assertEquals("and no window of the app but the watcher is on the screen after the call", setOf(Pane.WATCHER), on())
        panes.back()
        assertEquals("after it the handle is back, not the bar", setOf(Pane.WATCHER, Pane.HANDLE), on())
        // not folded: as before this order
        panes.bar()
        clock.pass(KeyRest.DEAD_MS)
        panes.path(true)
        assertTrue(panes.away())
        assertEquals("during a move no window of the app is on the screen: the watcher is outside of it", setOf(Pane.WATCHER), on())
        assertTrue("the picture after the move brings the bar back", panes.picture())
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        assertTrue(panes.away())
        panes.back()
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        // a closed overlay: nothing comes, and nothing is permitted
        panes.close()
        for (call in listOf<() -> Any>({ panes.fold() }, { panes.bar() }, { panes.path(true) }, { panes.back() })) call()
        assertEquals(listOf(emptySet<Pane>(), false, false), listOf(on(), panes.picture(), panes.away()))
    }

    @Test
    fun `whatever the order of the calls is - the rules of the windows and of the shields hold, and a finger on the bar is known exactly until its window leaves`() {
        val calls = listOf<Pair<String, () -> Any>>(
            "fold" to { panes.fold() }, "bar" to { panes.bar() }, "path on" to { panes.path(true) }, "path off" to { panes.path(false) }, "picture" to { panes.picture() }, "away" to { panes.away() }, "back" to { panes.back() },
            "200 ms" to { clock.pass(200) }, "half a second" to { clock.pass(KeyRest.DEAD_MS) },
            // work order 153: the panel of the rules comes and goes with a view. Its keys are set after it came, as `Overlay.show` does it
            "rules on" to { panes.rules(true).also { marks.set(listOf(Key("a value", Tap.Mark("a row", "a value")))) } }, "rules off" to { panes.rules(false) },
            // work order 172: the line at the top of the screen comes and goes with a view
            "line on" to { panes.result(true) }, "line off" to { panes.result(false) },
        )
        // The rules: the watcher from open to close; never two windows that take a tap for the app; folded, no path and no bar but the shield; only the watcher after `away`; no handle
        // on a picture; a shield draws nothing (the bar) and takes no tap; and review 150, H1, for the finger.
        var walked = 0
        fun walk(depth: Int, done: List<Int>) {
            if (depth == 0) return
            for (i in calls.indices) {
                // each walk begins at an open overlay with a real finger that is down on the bar, and makes its calls again: `Panes` has no copy
                panes.close()
                clock.pass(KeyRest.DEAD_MS) // the timers of the walk before this one
                fingers.up()
                panes.open()
                keys.set(bar("Fold", "Stop"))
                fingers.down()
                clock.pass(Fingers.QUIET_MS)
                log.clear()
                var said: Any = Unit
                for (j in done + i) said = calls[j].second()
                val way = (done + i).joinToString(", ") { calls[it].first }
                val now = on()
                val shields = panes.shields
                assertTrue(way, Pane.WATCHER in now)
                assertTrue("$way: a shield is on the screen", now.containsAll(shields))
                assertFalse("$way: two windows that take a tap for the app", Pane.BAR in now - shields && Pane.HANDLE in now - shields)
                if (panes.folded) assertFalse(way, Pane.BAR in now - shields || Pane.PATH in now || Pane.HANDLE in shields)
                if (!panes.folded) assertFalse(way, Pane.HANDLE in now - shields || Pane.BAR in shields)
                assertEquals("$way: the shield of the bar draws nothing, and nothing else is blank", shields - Pane.HANDLE, glass.blank - Pane.RESULT)
                // Work order 172: the line at the top. Never while the bar is folded; it draws nothing from a picture on until the bar is back, a move begins or the next view comes; it is no shield, and it is the
                // ONE window beside the watcher that is there after `away`
                if (panes.folded) assertFalse("$way: a line beside the handle", Pane.RESULT in now)
                assertTrue("$way: the line is on the screen", Pane.RESULT in now || Pane.RESULT !in glass.blank)
                assertFalse("$way: the line is no shield", Pane.RESULT in shields)
                if (calls[i].first == "picture" && said == true) assertEquals("$way: no line on a picture", Pane.RESULT in now, Pane.RESULT in glass.blank)
                if (calls[i].first in setOf("back", "away", "line on")) assertFalse("$way: the line draws", Pane.RESULT in glass.blank)
                if (calls[i].first == "line on") assertEquals(way, !panes.folded, Pane.RESULT in now)
                if (calls[i].first == "line off") assertFalse(way, Pane.RESULT in now)
                if (Pane.BAR in shields) assertEquals("$way: no key of the shield of the bar takes a tap, also not Stop", listOf(false, false), listOf(keys.takes(0), keys.takes(1)))
                if (Pane.HANDLE in shields) assertFalse("$way: the shield of the handle takes no tap", grip.takes(0))
                // Work order 153: the panel of the rules. Never while the bar is folded; as a shield it takes no tap; after the call that brings it, it is there, and after the call that
                // sends it away it shows nothing. For a picture and for a move it has left the screen (the rows of `away` and `picture` below say that nothing else is there).
                if (panes.folded) assertFalse("$way: a panel of the rules beside the handle", Pane.RULES in now)
                if (Pane.RULES in shields) assertFalse("$way: the shield of the panel takes no tap", marks.takes(0))
                if (calls[i].first == "rules on") assertEquals(way, !panes.folded, Pane.RULES in now - shields)
                if (calls[i].first == "rules off") assertFalse(way, Pane.RULES in now - shields)
                when (calls[i].first) {
                    "away" -> assertEquals(way, setOf(Pane.WATCHER), now - Pane.RESULT)
                    "fold" -> assertTrue(way, now - Pane.BAR == setOf(Pane.WATCHER, Pane.HANDLE))
                    "back", "bar" -> assertTrue(way, (if (panes.folded) Pane.HANDLE else Pane.BAR) in now - shields)
                    "picture" -> if (said == true) assertEquals("$way: for a picture the bar and the watcher, a path that `Overlay` then takes away, and no handle", setOf(Pane.WATCHER, Pane.BAR), now - Pane.PATH - Pane.RESULT) else assertTrue(way, panes.folded)
                }
                // Review 150, H1: the finger on the bar is forgotten when the window of the bar has left the screen, and at no other moment
                assertEquals("$way: the finger that is down on the bar is known (the bar left the screen: ${"-BAR" in log})", "-BAR" !in log, fingerIsDown())
                walked++
                walk(depth - 1, done + i)
            }
        }
        walk(4, emptyList())
        assertEquals(13 + 169 + 2197 + 28561, walked)
    }

    // ---- a real finger and the windows (review 150, H1)

    @Test
    fun `a finger that is down on the bar stays known through each view of the bar, each picture and each call that removes no window`() {
        panes.open()
        fingers.down() // a thumb that rests on the bar
        // the test of the review: before, each view forgot the finger, and the next move was played
        panes.bar()
        clock.pass(Fingers.QUIET_MS)
        assertEquals("a view of the bar removed no window: the finger is still down", null, fingers.quiet(Moves.WAIT_MS))
        // each call that leaves the window of the bar on the screen, in the order of a turn: the views, the path, a picture and the bar after it
        for ((name, call) in listOf<Pair<String, () -> Any>>(
            "bar" to { panes.bar() }, "path on" to { panes.path(true) }, "bar" to { panes.bar() }, "path off" to { panes.path(false) }, "picture" to { panes.picture() }, "back" to { panes.back() },
            "open" to { panes.open() }, "picture" to { panes.picture() }, "back" to { panes.back() }, "bar" to { panes.bar() },
        )) {
            call()
            assertTrue("after `$name` the bar is on the screen", Pane.BAR in on())
            assertTrue("after `$name` the finger is still down on the bar", fingerIsDown())
        }
        assertEquals("the bar never left", listOf("+WATCHER", "+BAR", "+PATH", "-PATH"), log)
        fingers.up()
        clock.pass(Fingers.QUIET_MS)
        assertFalse("its UP ends it", fingerIsDown())
    }

    @Test
    fun `a finger is forgotten only when its window has really left the screen - a move, the end of a shield, the end of the overlay`() {
        panes.open()
        // a move: the bar leaves under the finger, and its UP never comes
        fingers.down()
        clock.pass(Fingers.QUIET_MS)
        panes.away()
        assertFalse("the bar left the screen for the move: its finger is not known any more", fingerIsDown())
        panes.back()
        // a fold: the window of the bar stays for half a second, and so does the finger. Then the window leaves
        fingers.down()
        panes.fold()
        clock.pass(KeyRest.DEAD_MS - 1)
        assertTrue("the shield is the window of the bar: the finger on it is known", fingers.quiet(0) == null && Pane.BAR in on())
        clock.pass(1)
        assertEquals(setOf(Pane.WATCHER, Pane.HANDLE), on())
        clock.pass(Fingers.QUIET_MS)
        assertFalse("the shield left the screen", fingerIsDown())
        // the handle: a finger on it is known through the view of the unfold, until the shield of the handle leaves
        fingers.down(Pane.HANDLE)
        panes.bar()
        clock.pass(KeyRest.DEAD_MS - 1)
        assertTrue("the shield is the window of the handle: the finger on it is known", fingers.quiet(0) == null && Pane.HANDLE in on())
        clock.pass(1)
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        clock.pass(Fingers.QUIET_MS)
        assertFalse("the shield of the handle left the screen", fingerIsDown())
        // a picture removes the shield of the handle: a finger on it is forgotten then, a finger on the bar is not
        panes.fold()
        clock.pass(KeyRest.DEAD_MS)
        panes.bar()
        fingers.down(Pane.HANDLE)
        fingers.down(Pane.BAR)
        clock.pass(Fingers.QUIET_MS - 1)
        assertTrue("not folded: a picture is permitted", panes.picture())
        assertTrue("the finger on the bar is known through the picture", fingerIsDown())
        fingers.up(Pane.BAR)
        clock.pass(Fingers.QUIET_MS)
        assertFalse("the handle left for the picture, and the finger on the bar is up", fingerIsDown())
        // the end of the overlay
        fingers.down()
        clock.pass(Fingers.QUIET_MS)
        panes.close()
        assertFalse("the overlay ended: no window, no finger", fingerIsDown())
    }

    @Test
    fun `a shield that becomes its window again did not leave the screen - a finger on it stays known, and the end of the other window does not forget it`() {
        panes.open()
        panes.fold()
        clock.pass(100)
        fingers.down() // the second tap on the place of Fold lands on the shield, and the finger stays
        clock.pass(100)
        panes.bar() // the unfold comes before the half second of the shield is over: the window of the bar never left
        assertEquals(setOf(Pane.WATCHER, Pane.BAR, Pane.HANDLE), on())
        assertEquals("now the handle is the shield", setOf(Pane.HANDLE), panes.shields)
        clock.pass(KeyRest.DEAD_MS) // the shield of the handle leaves, and the first shield of the bar would have left
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        assertEquals("the bar never left the screen", 0, log.count { it == "-BAR" })
        assertTrue("the finger on the bar is known: the window of the handle left, not the window of the bar", fingerIsDown())
        assertEquals(null, fingers.quiet(Moves.WAIT_MS))
    }

    // ---- the place of a key that left (review 150, M1)

    private fun bar(vararg labels: String) = labels.map { Key(it, if (it == "Stop") Tap.Stop else Tap.Plan) }

    @Test
    fun `after the tap on Fold the window of the bar stays for half a second as the shield of its place - it draws nothing, no key of it takes a tap, and then it leaves`() {
        panes.open()
        keys.set(bar("Fold", "Plan", "Auto", "Stop"))
        clock.pass(KeyRest.DEAD_MS)
        assertEquals(listOf(true, true, true, true), (0..3).map(keys::takes))
        panes.fold()
        val from = clock.now()
        assertEquals("the handle is there at once, and the window of the bar did not leave", listOf("+WATCHER", "+BAR", "+HANDLE"), log)
        assertEquals(setOf(Pane.BAR), panes.shields)
        assertEquals("the shield draws nothing", setOf(Pane.BAR), glass.blank)
        assertTrue("it is the window of the bar, with its whole frame, and it takes each touch of that frame", Pane.BAR.touch && Pane.BAR in on())
        // the second tap on the place of Fold, or on any other key of the bar: for nobody
        for (ms in listOf(0L, 150L, 349L)) {
            clock.pass(ms)
            assertEquals("${clock.now() - from} ms after the fold: no key takes a tap, also not Stop", listOf(false, false, false, false), (0..3).map(keys::takes))
            assertEquals(setOf(Pane.WATCHER, Pane.BAR, Pane.HANDLE), on())
        }
        keys.set(bar("Fold", "Plan", "Auto", "Stop")) // a view of the bar that would come all the same: its keys do not count either
        assertEquals(listOf(false, false, false, false), (0..3).map(keys::takes))
        panes.fold() // the view of the fold one more time: the shield keeps its time
        assertEquals(KeyRest.DEAD_MS - 1, clock.now() - from)
        assertEquals("1 ms before the end", setOf(Pane.WATCHER, Pane.BAR, Pane.HANDLE), on())
        clock.pass(1)
        assertEquals("half a second after the fold the bar has left", setOf(Pane.WATCHER, Pane.HANDLE), on())
        assertEquals(listOf(emptySet<Pane>(), emptySet<Pane>()), listOf(panes.shields, glass.blank))
        assertEquals(listOf("+WATCHER", "+BAR", "+HANDLE", "-BAR"), log)
        clock.pass(60_000)
        panes.bar()
        assertEquals("the bar that comes back draws again", emptySet<Pane>(), glass.blank)
    }

    @Test
    fun `the time of a shield is its own - an unfold ends the shield of the bar, a second fold begins a new one, and the timer of the first one removes nothing`() {
        panes.open()
        panes.fold() // 0 ms: the bar is a shield until 500
        clock.pass(100)
        panes.bar() // 100 ms: the bar is the bar again; the handle is a shield until 600
        assertEquals(listOf(setOf(Pane.HANDLE), emptySet<Pane>()), listOf(panes.shields, glass.blank))
        clock.pass(100)
        panes.fold() // 200 ms: the bar is a shield until 700; the handle is the handle again
        assertEquals(listOf(setOf(Pane.BAR), setOf(Pane.BAR)), listOf(panes.shields, glass.blank))
        clock.pass(300) // 500 ms: the timer of the first shield
        assertEquals("the first timer is not for this shield", setOf(Pane.WATCHER, Pane.BAR, Pane.HANDLE), on())
        clock.pass(100) // 600 ms: the timer of the shield of the handle
        assertEquals("the handle is no shield any more: its timer removes nothing", setOf(Pane.WATCHER, Pane.BAR, Pane.HANDLE), on())
        clock.pass(99)
        assertEquals(setOf(Pane.WATCHER, Pane.BAR, Pane.HANDLE), on())
        clock.pass(1) // 700 ms
        assertEquals(setOf(Pane.WATCHER, Pane.HANDLE), on())
        assertEquals("no window was added or removed twice", listOf("+WATCHER", "+BAR", "+HANDLE", "-BAR"), log)
    }

    @Test
    fun `a shield is never on a picture and never there during a move`() {
        // the shield of the bar exists only while the bar is folded: no picture. For a move it leaves with each other window, and it does not come back
        panes.open()
        panes.fold()
        log.clear()
        assertFalse("folded: no picture, and the shield stays for its time", panes.picture())
        assertEquals(listOf(emptyList<String>(), setOf(Pane.BAR)), listOf(log, panes.shields))
        assertFalse("folded: no move", panes.away())
        assertEquals("the shield left with each other window", listOf(setOf(Pane.WATCHER), emptySet<Pane>(), emptySet<Pane>()), listOf(on(), panes.shields, glass.blank))
        panes.back()
        assertEquals("the handle is back, the shield is not", setOf(Pane.WATCHER, Pane.HANDLE), on())
        clock.pass(KeyRest.DEAD_MS) // the timer of the shield that the move removed
        assertEquals(setOf(Pane.WATCHER, Pane.HANDLE), on())
        // the shield of the handle exists only while the bar is not folded: a picture removes it first, whatever its time says
        panes.bar()
        assertEquals(setOf(Pane.HANDLE), panes.shields)
        clock.pass(KeyRest.DEAD_MS - 1)
        log.clear()
        assertTrue("not folded: a picture is permitted, 1 ms before the end of the shield", panes.picture())
        assertEquals("no window of the handle is on the screen for the picture", listOf(setOf(Pane.WATCHER, Pane.BAR), listOf("-HANDLE"), emptySet<Pane>()), listOf(on(), log, panes.shields))
        clock.pass(1) // its timer
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        // and a move removes it too
        panes.fold()
        clock.pass(KeyRest.DEAD_MS)
        panes.bar()
        assertTrue("not folded: the move is permitted", panes.away())
        assertEquals(listOf(setOf(Pane.WATCHER), emptySet<Pane>()), listOf(on(), panes.shields))
        panes.back()
        clock.pass(KeyRest.DEAD_MS)
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        // the end of the overlay removes a shield, and the keys of the next overlay are not those of a shield
        panes.fold()
        panes.close()
        assertEquals(listOf(emptySet<Pane>(), emptySet<Pane>(), emptySet<Pane>()), listOf(on(), panes.shields, glass.blank))
        panes.open()
        keys.set(bar("Fold", "Plan"))
        clock.pass(KeyRest.DEAD_MS)
        assertEquals(listOf(true, true), listOf(keys.takes(0), keys.takes(1)))
    }

    @Test
    fun `after the tap on the handle the window of the handle stays for half a second as the shield of its place - it keeps its square, takes no tap, and then it leaves`() {
        panes.open()
        panes.fold()
        clock.pass(60_000)
        assertTrue(grip.takes(0))
        log.clear()
        panes.bar()
        assertEquals("the bar is there at once, and the window of the handle did not leave", listOf("+BAR"), log)
        assertEquals(setOf(Pane.HANDLE), panes.shields)
        assertEquals("the handle keeps its picture: its square is what the check of a picture looks for", emptySet<Pane>(), glass.blank)
        assertFalse("a second tap on the handle is for nobody", grip.takes(0))
        clock.pass(KeyRest.DEAD_MS - 1)
        assertFalse("1 ms before the end", grip.takes(0))
        assertEquals("1 ms before the end", setOf(Pane.WATCHER, Pane.BAR, Pane.HANDLE), on())
        clock.pass(1)
        assertEquals("half a second after the tap the handle has left", setOf(Pane.WATCHER, Pane.BAR), on())
        assertEquals(listOf("+BAR", "-HANDLE"), log)
        assertFalse("no handle, no tap", grip.takes(0))
    }

    // ---- the half second

    @Test
    fun `the handle takes no tap in its first half second on the screen, each time it comes`() {
        panes.open()
        assertFalse("no handle, no tap", grip.takes(0))
        panes.fold()
        assertFalse(grip.takes(0))
        clock.pass(KeyRest.DEAD_MS - 1)
        assertFalse(grip.takes(0))
        clock.pass(1)
        assertTrue(grip.takes(0))
        panes.fold() // the view of the fold again: the handle did not leave the screen, and its time goes on
        assertTrue(grip.takes(0))
        panes.bar()
        clock.pass(60_000)
        panes.fold() // the second fold
        assertFalse("the handle is new on the screen", grip.takes(0))
        clock.pass(KeyRest.DEAD_MS)
        assertTrue(grip.takes(0))
        // a move that was refused took the handle away: when it is back, it is new on the screen
        panes.away()
        panes.back()
        assertFalse(grip.takes(0))
        clock.pass(KeyRest.DEAD_MS)
        assertTrue(grip.takes(0))
        // a handle that is a shield and becomes the handle again (a fold in the half second after an unfold) is new too
        panes.bar()
        clock.pass(200)
        panes.fold()
        assertEquals(listOf(Pane.HANDLE in on(), Pane.HANDLE in panes.shields, grip.takes(0)), listOf(true, false, false))
        clock.pass(KeyRest.DEAD_MS - 1)
        assertFalse("its half second runs from the second fold, not from the first one", grip.takes(0))
        clock.pass(1)
        assertTrue(grip.takes(0))
    }

    @Test
    fun `after an unfold no key of the bar takes a tap for half a second, also a key with the same name as before the fold - Stop is free, as always`() {
        panes.open()
        keys.set(bar("Fold", "Plan", "Auto", "Stop"))
        clock.pass(KeyRest.DEAD_MS)
        assertEquals(listOf(true, true, true, true), (0..3).map(keys::takes))
        panes.fold()
        clock.pass(60_000) // the user walks through the game
        panes.bar()
        keys.set(bar("Fold", "Plan", "Auto", "Stop")) // the same keys: `Overlay` sets them directly after `bar()`
        assertEquals("the bar came on the screen now: nobody has read it", listOf(false, false, false, true), (0..3).map(keys::takes))
        clock.pass(KeyRest.DEAD_MS - 1)
        assertEquals(listOf(false, false, false, true), (0..3).map(keys::takes))
        clock.pass(1)
        assertEquals(listOf(true, true, true, true), (0..3).map(keys::takes))
        // a bar that only comes back after a picture or a move is not an unfold: the rule of the keys is the one of before this order
        panes.away()
        panes.bar()
        keys.set(bar("Fold", "Plan", "Auto", "Stop"))
        assertEquals(listOf(true, true, true, true), (0..3).map(keys::takes))
        // an unfold while the bar is still the shield of its place: the same window, and its keys are new all the same
        panes.fold()
        clock.pass(200)
        assertEquals(listOf(false, false, false, false), (0..3).map(keys::takes))
        panes.bar()
        keys.set(bar("Fold", "Plan", "Auto", "Stop"))
        assertEquals("the keys of a bar that was a shield begin their half second with the unfold", listOf(false, false, false, true), (0..3).map(keys::takes))
        clock.pass(KeyRest.DEAD_MS - 1)
        assertEquals(listOf(false, false, false, true), (0..3).map(keys::takes))
        clock.pass(1)
        assertEquals(listOf(true, true, true, true), (0..3).map(keys::takes))
    }

    // ---- where the windows are

    private class Box(val left: Int, val top: Int, val right: Int, val bottom: Int) {
        fun meets(o: Box) = left < o.right && o.left < right && top < o.bottom && o.top < bottom

        /** The free pixels between two boxes that do not meet (the larger of the two directions). */
        fun gap(o: Box) = maxOf(o.left - right, left - o.right, o.top - bottom, top - o.bottom)
    }

    private fun box(pane: Pane) = Box(pane.left, pane.top, pane.left + pane.width, pane.top + pane.height)

    @Test
    fun `each window has exactly its frame - the handle is 240 x 40 at the top edge, the watcher is outside the screen, and the others are where they were`() {
        assertEquals(listOf(170, 0, 240, 40), Pane.HANDLE.let { listOf(it.left, it.top, it.width, it.height) })
        assertEquals(listOf(Handle.LEFT, Handle.TOP, Handle.WIDTH, Handle.HEIGHT), Pane.HANDLE.let { listOf(it.left, it.top, it.width, it.height) })
        assertEquals(listOf(0, 2145, 1080, 195), Pane.BAR.let { listOf(it.left, it.top, it.width, it.height) })
        assertEquals(listOf(0, 1240, 1080, 900), Pane.PATH.let { listOf(it.left, it.top, it.width, it.height) })
        assertEquals("the first column outside the right edge", listOf(1080, 0, 1, 1), Pane.WATCHER.let { listOf(it.left, it.top, it.width, it.height) })
        assertEquals(listOf("autospinner watcher", "autospinner bar", "autospinner path", "autospinner handle", "autospinner rules", "autospinner board", "autospinner result"), Pane.entries.map { it.title })
        // what takes a touch: the bar, the handle and the panel of the rules, inside their frames. The path and the watcher take none. The path and the panel do not ask for the touches of other windows
        // (then the pane "Board" of work order 162, as the panel of the rules, and the line at the top of work order 172, as the path)
        assertEquals(listOf(false, true, false, true, true, true, false), Pane.entries.map { it.touch })
        assertEquals(listOf(true, true, false, true, false, false, false), Pane.entries.map { it.watch })
        val screen = Box(0, 0, 1080, 2340)
        for (pane in Pane.entries - Pane.WATCHER) box(pane).let { assertTrue("$pane", it.left >= 0 && it.top >= 0 && it.right <= screen.right && it.bottom <= screen.bottom) }
        assertFalse(box(Pane.WATCHER).meets(screen))
        // the handle is far from the board, from the place of the bar, and from each pixel that the helper may touch
        val board = Box(Cell(0, 0).x - Cell.SIZE / 2, Cell(0, 0).y - Cell.SIZE / 2, Cell(5, 4).x + Cell.SIZE / 2, Cell(5, 4).y + Cell.SIZE / 2)
        assertTrue(box(Pane.HANDLE).gap(board) >= 1200 && box(Pane.HANDLE).gap(box(Pane.BAR)) >= 2100)
        // `Overlay` makes each window from these numbers, and from nothing else
        fun source(name: String) = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "android/app/src/main/kotlin/dev/autospinner/client/ui/$name") }.first { it.isFile }.readText()
        val overlay = source("Overlay.kt")
        assertTrue("the frame of a window is the frame of its `Pane`", "pane.width, pane.height, pane.left, pane.top, LayoutParams.TYPE_APPLICATION_OVERLAY," in overlay)
        assertTrue("what a window does with a touch is what its `Pane` says", "(if (pane.touch) 0 else LayoutParams.FLAG_NOT_TOUCHABLE) or (if (pane.watch) LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH else 0)," in overlay)
        assertEquals("one place makes a window", 1, Regex("""LayoutParams\(\s""").findAll(overlay).count())
        assertEquals("one place adds a view", 1, Regex("""manager\.addView\(""").findAll(overlay).count())
        // the handle draws the square that the check of a picture looks for, at the place where the check looks
        val handle = source("HandleView.kt")
        assertTrue("the handle has the square of the lamp colour at the place of `Lamp.HANDLE`", "addView(View(context).apply { setBackgroundColor(Lamp.COLOR) }, LayoutParams(Lamp.SIZE, Lamp.SIZE).apply { leftMargin = Lamp.HANDLE.x - Handle.LEFT; topMargin = Lamp.HANDLE.y - Handle.TOP })" in handle)
        assertTrue("a tap on the handle counts only after its half second", "setOnClickListener { if (rest.takes(0)) onTap() }" in handle)
        // each of the two windows tells `Fingers` its own touches, by its own name (review 150: the two are counted apart)
        for ((text, pane) in listOf(handle to "HANDLE", source("BarView.kt") to "BAR", source("RulesView.kt") to "RULES")) {
            assertTrue("the DOWN of $pane", "MotionEvent.ACTION_DOWN -> fingers.down(Pane.$pane)" in text)
            assertTrue("the UP of $pane", "MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> fingers.up(Pane.$pane)" in text)
            assertEquals("no other call says that a finger is down or up", listOf(1, 1), listOf(Regex("""fingers\.down\(""").findAll(text).count(), Regex("""fingers\.up\(""").findAll(text).count()))
        }
        // the keys of the bar ask the half second: Fold has the first place of the list, each other key the place after it. The eight places of the row are those of `Bar.places`
        // (work order 153)
        val bar = source("BarView.kt")
        for (line in listOf("val all = bar.places.take(PLACES)", "rest.set(first + all)", "if (rest.takes(first.size + i)) onTap(tap)", "bar.fold?.let { key -> set(fold, key.label, key.tap?.let { tap -> { if (rest.takes(0)) onTap(tap) } }) }", "const val PLACES = 8")) assertTrue(line, line in bar)
        // an unfold begins the half second of each key before the keys of the new view are set
        val show = overlay.substringAfter("override fun show(").substringBefore("override fun")
        assertTrue("the half second begins before the keys are set", show.indexOf("panes.bar()") in 0 until show.indexOf("this.bar.set(bar)"))
        // and the two locks of a folded bar are in the calls for a picture and for a move
        assertTrue("`hide` gives no picture from a folded bar", "if (!panes.picture()) return@onMain done(false)" in overlay.substringAfter("override fun hide()").substringBefore("override fun"))
        assertTrue("`away` gives no move from a folded bar", Regex("""val free = panes\.away\(\).*\r?\n\s+afterFrames\(AWAY_FRAMES\) \{ done\(free\) }""").containsMatchIn(overlay.substringAfter("override fun away()").substringBefore("private fun")))
        // Review 150, M1: the shield. The time of `Panes` is a delayed post of the main looper (never sooner), the shield of the bar draws nothing and the handle is not asked to, and the bar
        // that comes back after a picture does not make a shield draw again
        assertTrue("the end of a shield comes from the main looper", Regex("""override fun later\(ms: Long, then: \(\) -> Unit\) \{\r?\n\s+main\.postDelayed\(then, ms\)""").containsMatchIn(overlay))
        assertTrue("the bar draws nothing as a shield", "if (pane == Pane.BAR) bar.content.alpha = if (on) 0f else 1f" in overlay)
        assertTrue("the panel of the rules draws nothing as a shield", "if (pane == Pane.RULES) rules.alpha = if (on) 0f else 1f" in overlay)
        assertEquals("the handle is never asked to draw nothing: two lines set what a shield draws", 2, Regex("""alpha = if \(on\) 0f else 1f""").findAll(overlay).count())
        assertTrue("`unhide` leaves a shield blank", "if (Pane.BAR !in panes.shields) bar.content.alpha = 1f" in overlay.substringAfter("override fun unhide()").substringBefore("override fun"))
        assertEquals("the three places that set what the bar draws: the shield, a picture, the bar after it", 3, Regex("""bar\.content\.alpha = """).findAll(overlay).count())
        // `Fingers.gone` has one caller, in `Panes`, behind the check that the window was on the screen (review 150, H1)
        val panesSource = source("Panes.kt")
        assertEquals("one place tells `Fingers` that a window has gone", 1, listOf("Panes.kt", "Overlay.kt", "BarView.kt", "HandleView.kt", "RulesView.kt", "Moves.kt", "Client.kt").sumOf { Regex("""fingers\.gone\(""").findAll(source(it)).count() })
        val take = panesSource.substringAfter("private fun take(pane: Pane) {").substringBefore("\n    }")
        assertTrue("a window that is not on the screen ends `take` before anything else", take.trimStart().startsWith("if (pane !in there) return"))
        assertTrue("`gone` comes after the removal", take.indexOf("glass.remove(pane)") in 0 until take.indexOf("fingers.gone(pane)"))
    }

    // ---- work order 153: the panel of the rules

    private val value = listOf(Key("a value", Tap.Mark("a row", "a value")))

    @Test
    fun `the panel of the rules - it comes with a view, its keys wait their half second each time it comes, and it leaves as the shield of its place`() {
        panes.open()
        panes.rules(false) // a view without a panel: nothing comes, and nothing leaves
        assertEquals(listOf(setOf(Pane.WATCHER, Pane.BAR), emptySet<Pane>()), listOf(on(), panes.shields))
        panes.rules(true)
        marks.set(value)
        assertEquals("the panel is beside the bar, which has the keys that close it", setOf(Pane.WATCHER, Pane.BAR, Pane.RULES), on())
        assertFalse("no tap on a value in the first half second", marks.takes(0))
        clock.pass(KeyRest.DEAD_MS - 1)
        assertFalse(marks.takes(0))
        clock.pass(1)
        assertTrue(marks.takes(0))
        panes.rules(true) // the next view of the panel (another mark): the window stays, and its keys stay alive
        marks.set(value)
        assertEquals(listOf(true, listOf("+WATCHER", "+BAR", "+RULES")), listOf(marks.takes(0), log))
        // a view without the panel (Back, Use): the window stays for half a second as the shield of its place. It draws nothing, and no key of it takes a tap
        panes.rules(false)
        assertEquals(listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.RULES), setOf(Pane.RULES), setOf(Pane.RULES), false), listOf(on(), panes.shields, glass.blank.toSet(), marks.takes(0)))
        panes.rules(false) // each later view without a panel: the shield keeps its time
        clock.pass(KeyRest.DEAD_MS - 1)
        assertEquals("499 ms", listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.RULES), false), listOf(on(), marks.takes(0)))
        clock.pass(1)
        assertEquals("500 ms: the place belongs to the game again", listOf(setOf(Pane.WATCHER, Pane.BAR), emptySet<Pane>(), emptySet<Pane>()), listOf(on(), panes.shields, glass.blank.toSet()))
        assertEquals(listOf("+WATCHER", "+BAR", "+RULES", "-RULES"), log)
        // a panel that comes back inside the half second is the same window: it shows again, its keys wait again, and the timer of the shield removes nothing
        panes.rules(true)
        marks.set(value)
        clock.pass(KeyRest.DEAD_MS)
        panes.rules(false)
        clock.pass(200)
        log.clear()
        panes.rules(true)
        marks.set(value)
        assertEquals(listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.RULES), emptySet<Pane>(), emptySet<Pane>(), false, emptyList<String>()), listOf(on(), panes.shields, glass.blank.toSet(), marks.takes(0), log))
        clock.pass(300) // the end of the old shield
        assertEquals(listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.RULES), false), listOf(on(), marks.takes(0)))
        clock.pass(200)
        assertTrue(marks.takes(0))
        // never beside the handle: a fold removes the panel at once, and no panel comes while the bar is folded
        panes.fold()
        assertEquals(setOf(Pane.WATCHER, Pane.BAR, Pane.HANDLE), on())
        panes.rules(true)
        assertFalse(Pane.RULES in on())
        panes.bar()
        panes.rules(true)
        panes.close()
        assertEquals(emptySet<Pane>(), on())
        panes.rules(true) // a closed overlay: nothing comes
        assertEquals(emptySet<Pane>(), on())
    }

    @Test
    fun `a shield that Android does not remove at its end does not end the app - the window stays, and the next picture and the next move ask again`() {
        // Issue #134: the timer runs on the main thread, and an exception there ends the app, perhaps in the middle of a move
        fun refused(call: () -> Unit) = org.junit.Assert.assertThrows(IllegalArgumentException::class.java) { call() }.message
        panes.open()
        panes.rules(true)
        panes.rules(false)
        stuck += Pane.RULES
        clock.pass(KeyRest.DEAD_MS) // the end of the shield: nothing is thrown
        assertEquals("the shield stays", listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.RULES), setOf(Pane.RULES), setOf(Pane.RULES)), listOf(on(), panes.shields, glass.blank))
        assertEquals("no picture with it", "RULES cannot be removed", refused { panes.picture() })
        assertEquals("and no move", "RULES cannot be removed", refused { panes.away() })
        stuck.clear()
        assertTrue(panes.picture())
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        // the bar after Fold: the unfold makes the shield the bar again
        panes.fold()
        stuck += Pane.BAR
        clock.pass(KeyRest.DEAD_MS)
        assertEquals(listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.HANDLE), setOf(Pane.BAR)), listOf(on(), panes.shields))
        panes.bar()
        assertEquals(setOf(Pane.HANDLE), panes.shields)
        stuck.clear()
        clock.pass(KeyRest.DEAD_MS)
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
    }

    @Test
    fun `the panel of the rules is never on a picture and never there during a move - and a panel that cannot be removed ends the call with an exception`() {
        panes.open()
        // the panel itself, and its shield: a picture removes the window first, whatever its time says, and the panel does not come back by itself after it
        for (shield in listOf(false, true)) {
            panes.rules(true)
            if (shield) panes.rules(false)
            log.clear()
            assertTrue("a picture is permitted", panes.picture())
            assertEquals("shield: $shield", listOf(setOf(Pane.WATCHER, Pane.BAR), listOf("-RULES"), emptySet<Pane>(), emptySet<Pane>()), listOf(on(), log, panes.shields, glass.blank.toSet()))
            panes.back()
            clock.pass(KeyRest.DEAD_MS) // the timer of the shield that the picture removed
            assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        }
        // a move: every window but the watcher leaves, the panel too
        for (shield in listOf(false, true)) {
            panes.rules(true)
            if (shield) panes.rules(false)
            panes.path(true)
            assertTrue("the move is permitted", panes.away())
            assertEquals("shield: $shield", listOf(setOf(Pane.WATCHER), emptySet<Pane>()), listOf(on(), panes.shields))
            panes.back()
            assertEquals("after the move the bar is back, and no panel", setOf(Pane.WATCHER, Pane.BAR), on())
        }
        // a finger that is down on the panel is known until the window of the panel has left the screen
        panes.rules(true)
        fingers.down(Pane.RULES)
        clock.pass(Fingers.QUIET_MS)
        panes.bar()
        panes.rules(true)
        assertTrue("each view of the panel: the finger stays known", fingerIsDown())
        panes.rules(false)
        assertTrue("the shield is the same window: the finger stays known", fingerIsDown())
        clock.pass(KeyRest.DEAD_MS)
        assertTrue("the window left, and the UP of that finger never comes: it can still be on the glass (work order 178)", fingerIsDown() && fingers.rests())
        fingers.down() // the next touch of a real finger, here on the bar: Android tells a window of the app this DOWN only when no other finger is on the glass
        fingers.up()
        clock.pass(Fingers.QUIET_MS)
        assertFalse("then it is up", fingerIsDown() || fingers.rests())
        // a window that the window manager cannot remove: no picture and no move. The exception comes before anything else has changed
        panes.rules(true)
        panes.path(true)
        stuck += Pane.RULES
        log.clear()
        for (call in listOf<() -> Any>({ panes.picture() }, { panes.away() })) {
            assertEquals("RULES cannot be removed", org.junit.Assert.assertThrows(IllegalArgumentException::class.java) { call() }.message)
            assertEquals("the panel is still on the screen, and so is each other window", listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.RULES, Pane.PATH), emptyList<String>()), listOf(on(), log))
        }
        stuck.clear()
        assertTrue(panes.away())
    }

    @Test
    fun `the frame of the panel - from above the team row down to the bar, over the whole board, and beside no key of the enemy above row 970`() {
        assertEquals(listOf(0, 970, 1080, 1175), Pane.RULES.let { listOf(it.left, it.top, it.width, it.height) })
        assertEquals(listOf(Place.RULES_TOP, Place.RULES_HEIGHT), listOf(Pane.RULES.top, Pane.RULES.height))
        assertEquals("no row between the panel and the bar: a slip beside a key lands on a window of the app", Pane.BAR.top, Pane.RULES.top + Pane.RULES.height)
        assertFalse(box(Pane.RULES).meets(box(Pane.BAR)) || box(Pane.RULES).meets(box(Pane.HANDLE)))
        val panel = box(Pane.RULES)
        fun inside(b: Box) = b.left >= panel.left && b.top >= panel.top && b.right <= panel.right && b.bottom <= panel.bottom
        val battle = gameKeys.filter { it.screen == "battle" }.associateBy { it.name }
        assertTrue("the team row and the board are under the panel, whole", inside(battle.getValue("team").box) && inside(battle.getValue("board").box))
        assertTrue("the path window is inside it too", inside(box(Pane.PATH)))
        assertEquals("of the other keys of the battle screen only the lowest rows of the enemy are under it", listOf("enemy"), (battle.values - battle.getValue("team") - battle.getValue("board")).filter { it.box.meets(panel) }.map { it.name })
        assertEquals("the enemy from its first row to row 970 stays free", 330, battle.getValue("enemy").box.top)
        // the portraits begin at row 1008 and their round marks at row 980 (the builder of order 153 read them on recorded frames): the panel begins above both
        assertTrue(Place.RULES_TOP < 980)
    }

    /** One key of the game on a recorded screen, as the builder read it from the capture (pixels of the screen, about 10 pixels exact). */
    private class GameKey(val screen: String, val name: String, val box: Box)

    private fun key(screen: String, name: String, left: Int, top: Int, right: Int, bottom: Int) = GameKey(screen, name, Box(left, top, right, bottom))

    /**
     * The keys of the game near the top edge and at the bottom edge of each screen of the walk to the free stage and of the battle (local captures of the phone session of 2026-12-25, folder
     * `1.3`: g01 to g14, and the board). The title screen is not in the list: its whole screen is one key ("tap to enter"), and no window can be beside it.
     */
    private val gameKeys = listOf(
        // the city, 古神遺跡 and 活動 (g02, g04, g05): the header, the map or the list, the row of five keys
        key("city", "name of the player", 35, 55, 400, 118), key("city", "level", 40, 128, 395, 178), key("city", "picture of the leader", 455, 40, 625, 200), key("city", "coins", 680, 58, 930, 118),
        key("city", "menu", 940, 45, 1052, 118), key("city", "map or list", 0, 250, 1080, 2100),
        key("city", "隊伍", 15, 2140, 185, 2340), key("city", "背包", 195, 2140, 360, 2340), key("city", "BATTLE", 395, 2100, 690, 2340), key("city", "商店", 735, 2140, 900, 2340), key("city", "召喚", 910, 2140, 1075, 2340),
        // 心動之約, 邂逅地點 (g03)
        key("venue", "?", 845, 40, 935, 135), key("venue", "X", 965, 40, 1055, 135), key("venue", "map", 0, 560, 1080, 2100),
        key("venue", "古神遺跡", 15, 2150, 190, 2340), key("venue", "任務", 200, 2150, 360, 2340), key("venue", "精靈觀測", 400, 2100, 680, 2340), key("venue", "活動技能", 700, 2150, 880, 2340), key("venue", "召喚", 900, 2150, 1075, 2340),
        // 召喚師自設關卡 and 創作者頁 (g06, g07): the other header
        key("creator", "name of the player", 22, 66, 400, 130), key("creator", "picture of the leader", 455, 12, 625, 165), key("creator", "menu", 945, 52, 1052, 112),
        key("creator", "隊伍", 15, 2140, 185, 2340), key("creator", "BATTLE", 395, 2100, 690, 2340), key("creator", "召喚", 910, 2140, 1075, 2340), key("creator", "row of a slot", 50, 2100, 1030, 2200),
        // the window of a slot (g08) and the editor (g09)
        key("slot", "開始編輯", 180, 1420, 480, 1530), key("slot", "取消", 600, 1420, 900, 1530),
        key("editor", "進入預覽", 0, 240, 260, 300), key("editor", "gear", 1000, 250, 1075, 310), key("editor", "發佈", 720, 2010, 1000, 2090),
        // 戰鬥準備 (g10, g11, g14)
        key("prepare", "name of the player", 22, 66, 400, 130), key("prepare", "picture of the leader", 455, 12, 625, 165), key("prepare", "menu", 945, 52, 1052, 112),
        key("prepare", "flag", 30, 2100, 130, 2290), key("prepare", "three items", 175, 2180, 560, 2280), key("prepare", "確定", 755, 2180, 1030, 2290),
        // 選擇戰友 (g12, g13)
        key("ally", "back", 62, 35, 155, 130), key("ally", "order", 670, 45, 935, 125), key("ally", "filter", 955, 45, 1040, 130), key("ally", "cards", 60, 2105, 1030, 2270),
        // the battle of the free stage (g14-end and each later capture)
        key("battle", "離開預覽", 0, 262, 320, 322), key("battle", "gear", 975, 250, 1075, 320), key("battle", "enemy", 0, 330, 1080, 1040), key("battle", "team", 0, 1050, 1080, 1215),
        key("battle", "board", 0, 1240, 1080, 2140), key("battle", "重置技能", 385, 2165, 695, 2225),
    )

    @Test
    fun `the handle covers no key of the game on the recorded screens of the walk and of the battle - the bar covers keys on six of the eight`() {
        val handle = box(Pane.HANDLE)
        val bar = box(Pane.BAR)
        assertEquals("keys under the handle", emptyList<String>(), gameKeys.filter { it.box.meets(handle) }.map { "${it.screen}: ${it.name}" })
        // The nearest key on each screen, in pixels: 15 at least (the name of the player below the handle, and the box of the round Back key of 選擇戰友 to its left).
        val nearest = gameKeys.groupBy { it.screen }.mapValues { (_, keys) -> keys.minOf { it.box.gap(handle) } }
        assertEquals(mapOf("city" to 15, "venue" to 435, "creator" to 26, "slot" to 1380, "editor" to 200, "prepare" to 26, "ally" to 15, "battle" to 222), nearest)
        // Before this order: what the bar covers. This is why the owner had to close the overlay before each battle.
        val under = gameKeys.filter { it.box.meets(bar) }.groupBy({ it.screen }, { it.name })
        assertEquals(
            mapOf(
                "city" to listOf("隊伍", "背包", "BATTLE", "商店", "召喚"), "venue" to listOf("古神遺跡", "任務", "精靈觀測", "活動技能", "召喚"), "creator" to listOf("隊伍", "BATTLE", "召喚", "row of a slot"),
                "prepare" to listOf("flag", "three items", "確定"), "ally" to listOf("cards"), "battle" to listOf("重置技能"),
            ),
            under,
        )
    }

    @Test
    fun `the line at the top of the screen covers no key of the battle - outside of a battle it covers the header, so it goes with the fold`() {
        // Work order 172. In a battle nothing of the game is under it (`ResultLineTest` has the rows). It takes no touch: a tap on the header reaches the game all the same
        val line = box(Pane.RESULT)
        assertEquals(emptyList<String>(), gameKeys.filter { it.screen == "battle" && it.box.meets(line) }.map { it.name })
        assertEquals(setOf("city", "venue", "creator", "prepare", "ally"), gameKeys.filter { it.box.meets(line) }.map { it.screen }.toSet())
    }

    @Test
    fun `the place of the key Fold has keys of the game under it on five kinds of screen, and the shield of the bar covers the whole of it`() {
        // Review 150, M1. `BarView`: the key Fold is 120 pixels wide at the right end of the status line, 3 pixels from the edge, from 5 pixels below the top of the bar, 67 pixels high
        val view = PaneRig.source("BarView.kt")
        for (line in listOf("const val STATUS_HEIGHT = 77", "const val FOLD_WIDTH = 120", "line.addView(fold, LayoutParams(FOLD_WIDTH, STATUS_HEIGHT - 10).apply { gravity = Gravity.END or Gravity.TOP; topMargin = 5; rightMargin = 3 })")) assertTrue(line, line in view)
        val fold = Box(Place.WIDTH - 3 - 120, Place.BAR_TOP + 5, Place.WIDTH - 3, Place.BAR_TOP + 5 + 77 - 10)
        assertEquals(listOf(957, 2150, 1077, 2217), listOf(fold.left, fold.top, fold.right, fold.bottom))
        // why a second tap on this place must not reach the game: 召喚 opens the summon screen, 確定 enters the battle
        assertEquals(
            listOf("city: 召喚", "venue: 召喚", "creator: 召喚", "creator: row of a slot", "prepare: 確定", "ally: cards"),
            gameKeys.filter { it.box.meets(fold) }.map { "${it.screen}: ${it.name}" },
        )
        // the shield is the window of the bar itself, so the whole place of Fold, and of each other key of the bar, is inside its frame
        val shield = box(Pane.BAR)
        assertTrue(shield.left <= fold.left && shield.top <= fold.top && shield.right >= fold.right && shield.bottom >= fold.bottom)
        assertTrue("the window of the bar takes each touch of its frame", Pane.BAR.touch)
    }
}
