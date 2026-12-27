package dev.autospinner.client.ui

import dev.autospinner.client.net.Cell
import dev.autospinner.client.session.BoardTap
import dev.autospinner.client.session.Tap
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Work order 162: the window of the pane "Board" follows each rule of the panel of the rules (`PanesTest` has those of the panel and of the other windows). No Android: [Panes], a list of windows, and a
 * clock that the test moves. The pane has no veil over the board, so "never on a picture" is the rule that counts most.
 */
class BoardPanesTest {
    private val clock = PaneRig.Ticks()
    private val fingers = Fingers(clock)
    private val keys = KeyRest(clock)
    private val marks = KeyRest(clock)
    private val signs = KeyRest(clock)
    private val log = ArrayList<String>()
    private val stuck = HashSet<Pane>()
    private val on = LinkedHashSet<Pane>()
    private val blank = LinkedHashSet<Pane>()
    private val panes = Panes(object : Glass {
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

        override fun later(ms: Long, then: () -> Unit) = clock.at(ms, then)
    }, fingers, keys, KeyRest(clock), marks, signs)
    private val part = listOf(Key("Heart 0", BoardTap.Type('h')))
    private val value = listOf(Key("a value", Tap.Mark("a row", "a value")))

    private fun screen() = on.toSet().also { assertEquals("the class knows what the screen has", it, panes.on) }

    @Test
    fun `the pane comes with a view, its keys wait their half second each time it comes, and it leaves as the shield of its place`() {
        panes.open()
        panes.board(true)
        signs.set(part)
        assertEquals("beside the bar, which has the keys that close it", setOf(Pane.WATCHER, Pane.BAR, Pane.BOARD), screen())
        clock.pass(KeyRest.DEAD_MS - 1)
        assertFalse("no tap in the first half second", signs.takes(0))
        clock.pass(1)
        assertTrue(signs.takes(0))
        panes.board(true) // the next view of the pane: the window stays, and its keys stay alive
        signs.set(part)
        assertTrue(signs.takes(0))
        panes.board(false)
        assertEquals("Use or Back: the window stays, draws nothing and takes no tap for the app", listOf(setOf(Pane.BOARD), setOf(Pane.BOARD), false), listOf(panes.shields, blank.toSet(), signs.takes(0)))
        clock.pass(KeyRest.DEAD_MS - 1)
        assertEquals(setOf(Pane.WATCHER, Pane.BAR, Pane.BOARD), screen())
        clock.pass(1)
        assertEquals("then its place belongs to the game", listOf(setOf(Pane.WATCHER, Pane.BAR), emptySet<Pane>(), emptySet<Pane>()), listOf(screen(), panes.shields, blank.toSet()))
        assertEquals(listOf("+WATCHER", "+BAR", "+BOARD", "-BOARD"), log)
        // never beside the handle, and a closed overlay has none
        panes.board(true)
        panes.fold()
        assertFalse(Pane.BOARD in screen())
        panes.board(true)
        assertFalse("no pane while the bar is folded", Pane.BOARD in screen())
        panes.bar()
        panes.board(true)
        panes.close()
        panes.board(true)
        assertEquals(emptySet<Pane>(), screen())
    }

    @Test
    fun `never on a picture and never there during a move, also as a shield - and a pane that cannot be removed ends the call with an exception`() {
        panes.open()
        for (shield in listOf(false, true)) for (call in listOf<Pair<Set<Pane>, () -> Boolean>>(setOf(Pane.WATCHER, Pane.BAR) to { panes.picture() }, setOf(Pane.WATCHER) to { panes.away() })) {
            panes.board(true)
            if (shield) panes.board(false)
            assertTrue(call.second())
            assertEquals("shield: $shield", listOf(call.first, emptySet<Pane>(), emptySet<Pane>()), listOf(screen(), panes.shields, blank.toSet()))
            panes.back()
            clock.pass(KeyRest.DEAD_MS)
            assertEquals("it does not come back by itself", setOf(Pane.WATCHER, Pane.BAR), screen())
        }
        // a finger that is down on the pane is known until the window has left the screen
        panes.board(true)
        fingers.down(Pane.BOARD)
        clock.pass(Fingers.QUIET_MS)
        panes.board(false)
        assertEquals("the shield is the same window", null, fingers.quiet(0))
        clock.pass(KeyRest.DEAD_MS)
        assertTrue("the window left, and nobody hears the UP: it counts as down until the next touch, as on the panel of the rules (work order 178)", fingers.quiet(0) == null && fingers.rests())
        fingers.outside(4)
        clock.pass(Fingers.QUIET_MS)
        assertTrue("a touch of the game says that it is up", fingers.quiet(0) != null)
        // the window manager cannot remove it: no picture and no move
        panes.board(true)
        panes.path(true)
        stuck += Pane.BOARD
        log.clear()
        for (call in listOf<() -> Any>({ panes.picture() }, { panes.away() })) {
            assertEquals("BOARD cannot be removed", assertThrows(IllegalArgumentException::class.java) { call() }.message)
            assertEquals("no other window has changed", listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.BOARD, Pane.PATH), emptyList<String>()), listOf(screen(), log))
        }
    }

    @Test
    fun `from the panel of the rules to the pane and back - of the two windows only the one that came takes a tap, and each has its own half second`() {
        panes.open()
        panes.rules(true)
        marks.set(value)
        clock.pass(KeyRest.DEAD_MS)
        panes.rules(false) // the key Board: one view takes the panel away and brings the pane
        panes.board(true)
        signs.set(part)
        assertEquals(listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.RULES, Pane.BOARD), setOf(Pane.RULES)), listOf(screen(), panes.shields))
        assertEquals("neither the panel that left nor the pane that came", listOf(false, false), listOf(marks.takes(0), signs.takes(0)))
        clock.pass(KeyRest.DEAD_MS)
        assertEquals("the shield of the panel left, and the end of it did not make the keys of the pane wait again", listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.BOARD), true), listOf(screen(), signs.takes(0)))
        panes.board(false)
        panes.rules(true)
        marks.set(value)
        assertEquals(listOf(setOf(Pane.BOARD), false, false), listOf(panes.shields, marks.takes(0), signs.takes(0)))
        assertTrue(panes.picture())
        assertEquals("both leave for a picture", setOf(Pane.WATCHER, Pane.BAR), screen())
    }

    @Test
    fun `whatever the order of the calls is - the rules of the pane hold beside those of the other windows, and a finger on the bar is known exactly until its window leaves`() {
        val calls = listOf<Pair<String, () -> Any>>(
            "fold" to { panes.fold() }, "bar" to { panes.bar() }, "path on" to { panes.path(true) }, "picture" to { panes.picture() }, "away" to { panes.away() }, "back" to { panes.back() },
            "half a second" to { clock.pass(KeyRest.DEAD_MS) }, "rules on" to { panes.rules(true).also { marks.set(value) } }, "rules off" to { panes.rules(false) },
            "board on" to { panes.board(true).also { signs.set(part) } }, "board off" to { panes.board(false) },
        )
        var walked = 0
        fun walk(depth: Int, done: List<Int>) {
            if (depth == 0) return
            for (i in calls.indices) {
                panes.close()
                clock.pass(KeyRest.DEAD_MS)
                fingers.up()
                panes.open()
                fingers.down()
                clock.pass(Fingers.QUIET_MS)
                log.clear()
                var said: Any = Unit
                for (j in done + i) said = calls[j].second()
                val way = (done + i).joinToString(", ") { calls[it].first }
                val now = screen()
                val shields = panes.shields
                assertTrue("$way: a shield is on the screen", now.containsAll(shields))
                assertEquals("$way: each shield but the handle draws nothing, and nothing else is blank", shields - Pane.HANDLE, blank)
                if (panes.folded) assertFalse("$way: a pane beside the handle", Pane.BOARD in now)
                if (Pane.BOARD in shields) assertFalse("$way: the shield of the pane takes no tap", signs.takes(0))
                when (calls[i].first) {
                    "board on" -> assertEquals(way, !panes.folded, Pane.BOARD in now - shields)
                    "board off" -> assertFalse(way, Pane.BOARD in now - shields)
                    "away" -> assertEquals(way, setOf(Pane.WATCHER), now)
                    "picture" -> if (said == true) assertEquals(way, setOf(Pane.WATCHER, Pane.BAR), now - Pane.PATH) else assertTrue(way, panes.folded)
                }
                assertEquals("$way: the finger that is down on the bar", "-BAR" !in log, fingers.quiet(0) == null)
                walked++
                walk(depth - 1, done + i)
            }
        }
        walk(4, emptyList())
        assertEquals(11 + 121 + 1331 + 14641, walked)
    }

    @Test
    fun `the frame of the pane is the frame of the panel of the rules - the team row and the whole board are under it, and the enemy is free`() {
        assertEquals(listOf(0, 970, 1080, 1175), Pane.BOARD.let { listOf(it.left, it.top, it.width, it.height) })
        assertEquals("no row between the pane and the bar", Pane.BAR.top, Pane.BOARD.top + Pane.BOARD.height)
        assertTrue("it takes each touch of its frame", Pane.BOARD.touch)
        val board = PadPlace.cell(Cell(0, 0)).let { a -> PadPlace.cell(Cell(5, 4)).let { b -> listOf(a.left + Pane.BOARD.left, a.top + Pane.BOARD.top, b.right + Pane.BOARD.left, b.bottom + Pane.BOARD.top) } }
        assertEquals("the 30 cells of the pane are the 30 cells of the game", listOf(0, 1240, 1080, 2140), board)
        for (c in listOf(Cell(0, 0), Cell(3, 1), Cell(5, 4))) PadPlace.cell(c).let { assertEquals("the middle of $c", listOf(c.x, c.y), listOf((it.left + it.right) / 2, (it.top + it.bottom) / 2 + Pane.BOARD.top)) }
    }

    @Test
    fun `the overlay and the view - the shield draws nothing, each touch is told, and a tap is a DOWN and an UP on one part after its half second`() {
        val overlay = PaneRig.source("Overlay.kt")
        for (line in listOf("private val board = BoardView(context, fingers, signs, onTap)", "if (pane == Pane.BOARD) board.blank(on)", "panes.board(bar.pad != null)", "board.set(bar.pad)", "Pane.BOARD -> board")) assertTrue(line, line in overlay)
        val show = overlay.substringAfter("override fun show(").substringBefore("override fun")
        assertTrue("the half second begins before the keys are set", show.indexOf("panes.board(bar.pad != null)") in 0 until show.indexOf("board.set(bar.pad)"))
        val view = PaneRig.source("BoardView.kt")
        for (line in listOf(
            "alpha = if (on) 0f else 1f", "MotionEvent.ACTION_DOWN -> fingers.down(Pane.BOARD)", "MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> fingers.up(Pane.BOARD)", "rest.set(pad.keys.map { Key(it.name, it.tap) })",
            "MotionEvent.ACTION_DOWN -> down = PadPlace.at(e.x, e.y)", "if (i >= 0 && i == down && rest.takes(i)) pad?.keys?.get(i)?.tap?.let(onTap)", "return true // also between two keys", "pen.draw(canvas, PadDrawing.pane(it))",
        )) assertTrue(line, line in view)
        assertEquals("the pane passes a tap on at one place", 1, Regex("""onTap\)""").findAll(view.substringAfter("override fun onTouchEvent")).count())
    }
}
