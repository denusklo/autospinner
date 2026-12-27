package dev.autospinner.client.ui

import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.root.Timing
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.Played
import dev.autospinner.client.session.Tap
import dev.autospinner.client.session.TouchPlayer
import dev.autospinner.client.test.TestLog
import dev.autospinner.client.test.Trial
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.util.TreeMap

/** The finger of the app with fakes: a display, a helper, real fingers at chosen times. No Android. */
class MovesTest {
    /** A clock that only the test moves. [at]: what a real finger does at a time, while somebody waits. */
    private class Hours : Clock {
        var time = 50_000L
        val at = TreeMap<Long, () -> Unit>()
        override fun now() = time
        override fun sleep(ms: Long) = pass(ms)
        fun pass(ms: Long) {
            val end = time + ms
            while (at.isNotEmpty() && at.firstKey() <= end) {
                time = at.firstKey()
                at.remove(time)!!()
            }
            time = end
        }
    }

    private val clock = Hours()
    private val fingers = Fingers(clock)
    private val log = ArrayList<String>()
    private val lines = ArrayList<String>()
    private var noTouch = false
    private var onAway: () -> Unit = {}
    private var sees = true // the window outside the screen gets the DOWN of the helper
    private var helper: () -> Played = {
        val down = clock.now()
        if (sees) fingers.outside(Fingers.HELPER_DEVICE)
        clock.pass(800)
        Played.Sent(down, clock.now())
    }

    private val windows = object : Windows {
        override fun show(bar: Bar, drawing: Drawing?) {
            log += "show"
        }

        override fun hide() {
            log += "hide"
        }

        override fun unhide() {
            log += "unhide"
        }

        override fun away() {
            log += "away"
            clock.pass(50)
            onAway()
        }
    }

    private val moves = Moves(windows, fingers, object : TouchPlayer {
        override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
            log += "play $downBeforeMs at ${clock.now() - START}"
            return helper()
        }
    }, clock, { noTouch }) { lines += it }

    private fun move(): Played {
        moves.ready()
        return moves.play(emptyList(), 77)
    }

    private fun notSent(played: Played) = (played as Played.NotSent).why
    private fun uncertain(played: Played) = (played as Played.Uncertain).why

    @Test
    fun `both windows leave the screen before the helper plays, and the bar comes back after the UP`() {
        val played = move() as Played.Sent
        assertEquals(listOf("away", "play 77 at 50", "unhide"), log)
        assertEquals(listOf(START + 50, START + 850), listOf(played.downMs, played.upMs))
        assertNull(moves.doubt)
        assertEquals(
            listOf("move: waited 0 ms for the fingers", "move: the windows are away 50 ms after MOVING", "move: the app saw no real finger and 1 DOWN of the helper", "move: sent, DOWN 50 ms after MOVING, DOWN to UP 800 ms"),
            lines,
        )
    }

    @Test
    fun `a finger on the bar delays the move until it is up and the bar was quiet for the stated time`() {
        fingers.down() // Stop or Go itself, not yet lifted
        clock.at[START + 200] = { fingers.up() }
        assertTrue(move() is Played.Sent)
        assertEquals(listOf("away", "play 77 at ${200 + Fingers.QUIET_MS + 50}", "unhide"), log)
        assertEquals("move: waited ${200 + Fingers.QUIET_MS} ms for the fingers", lines.first())
    }

    @Test
    fun `a tap or a touch of the game a moment before delays the move - the bar cannot see that finger lift`() {
        for (touch in listOf<() -> Unit>({ fingers.down(); fingers.up() }, { fingers.outside(FINGER) }, { fingers.outside(Fingers.HELPER_DEVICE) })) { // the last one: a tool of the PC, not this app
            log.clear()
            touch()
            clock.pass(Fingers.QUIET_MS - 120)
            val from = clock.now()
            assertTrue(move() is Played.Sent)
            assertEquals("the helper is asked ${120 + 50} ms later", "play 77 at ${from - START + 120 + 50}", log[1])
            clock.pass(Fingers.QUIET_MS)
        }
        log.clear()
        assertTrue(move() is Played.Sent)
        assertEquals("an old touch delays nothing", listOf("away", "play 77 at ${clock.now() - 800 - START}", "unhide"), log)
    }

    @Test
    fun `a finger that stays on the bar - the move does not start, the helper is not asked, and the bar stays`() {
        fingers.down()
        val from = clock.now()
        assertEquals(Moves.FINGER, notSent(move()))
        assertEquals(emptyList<String>(), log)
        assertEquals("it waits, but not for ever", Moves.WAIT_MS, clock.now() - from)
        assertTrue(lines.last().startsWith("move: not sent"))
    }

    @Test
    fun `a finger that lifts too late, or fingers that never rest - not sent`() {
        fingers.down()
        clock.at[START + Moves.WAIT_MS - Fingers.QUIET_MS + 1] = { fingers.up() }
        assertEquals(Moves.FINGER, notSent(move()))
        assertTrue("it does not wait for what cannot come in time", clock.now() - START < Moves.WAIT_MS - Fingers.QUIET_MS + 20)
        clock.pass(Fingers.QUIET_MS)
        val from = clock.now()
        fingers.outside(FINGER)
        for (ms in 300..Moves.WAIT_MS step 300) clock.at[from + ms] = { fingers.outside(FINGER) }
        assertEquals(Moves.FINGER, notSent(move()))
        assertEquals(emptyList<String>(), log)
    }

    @Test
    fun `a finger that comes while the bar goes away - not sent, the helper is not asked, the bar comes back`() {
        for (touch in listOf<() -> Unit>({ fingers.down() }, { fingers.outside(FINGER) }, { fingers.outside(Fingers.HELPER_DEVICE) }, { fingers.down(); fingers.gone(Pane.BAR) })) {
            log.clear()
            onAway = touch
            assertEquals(Moves.CAME, notSent(move()))
            assertEquals(listOf("away", "unhide"), log)
            onAway = {}
            fingers.up()
            clock.pass(Fingers.QUIET_MS)
        }
    }

    @Test
    fun `a real finger that the windows saw during a sent move makes it uncertain, by name`() {
        val sent = helper
        helper = { sent().also { fingers.outside(FINGER) } }
        val why = uncertain(move())
        assertTrue(why, why.startsWith("touched: "))
        assertEquals("touched", moves.doubt)
        assertEquals(listOf("away", "play 77 at 50", "unhide"), log)
        assertEquals(listOf("move: the app saw a real finger and 1 DOWN of the helper", "move: uncertain (touched): $why"), lines.takeLast(2))
        moves.forget()
        assertNull(moves.doubt)
    }

    @Test
    fun `the DOWN of the helper itself is no real finger, but a second touch of its device during the move is one`() {
        assertTrue(move() is Played.Sent)
        assertEquals(1, fingers.own())
        val sent = helper
        helper = { sent().also { fingers.outside(Fingers.HELPER_DEVICE) } } // a tool of the PC touches at the same time
        assertTrue(uncertain(move()).startsWith("touched: "))
        assertEquals(2, fingers.own())
        helper = sent
        assertTrue("each move counts from zero", move() is Played.Sent)
        assertEquals(1, fingers.own())
    }

    @Test
    fun `a move that the app did not see stays sent, and the log says that the app was blind`() {
        sees = false
        assertTrue(move() is Played.Sent)
        assertNull(moves.doubt)
        assertTrue(lines.toString(), "move: the app saw no real finger and 0 DOWN of the helper (BLIND: it cannot see a finger during a move)" in lines)
        helper = { Played.NotSent("too late for the DOWN") }
        lines.clear()
        move()
        assertFalse("nothing was injected: nothing to see", lines.any { "BLIND" in it })
    }

    @Test
    fun `what the helper says when it is not sent stays what it is - not sent, a fault, late by its name, an exception`() {
        val no = Played.NotSent("too late for the DOWN")
        helper = { no }
        assertSame(no, move())
        assertNull("nothing was injected: nothing to look at", moves.doubt)
        val fault = Played.Uncertain("Android did not take the MOVE 7. The finger is up")
        helper = { fault }
        assertSame(fault, move())
        assertEquals("fault", moves.doubt)
        val late = Played.Uncertain("late: one event was 31.200 ms late (the limit is 20 ms). The whole list was played, and the finger is up")
        helper = { late.also { fingers.outside(FINGER) } }
        assertSame("the reason of the helper stays", late, move())
        assertEquals("late", moves.doubt)
        clock.pass(Fingers.QUIET_MS)
        helper = { throw IllegalStateException("x") }
        assertEquals("IllegalStateException", uncertain(move()))
        assertEquals("fault", moves.doubt)
        assertEquals("the bar comes back each time", 4, log.count { it == "unhide" })
        assertNull("the next move begins without the old doubt", moves.also { helper = { no } }.also { move() }.doubt)
    }

    @Test
    fun `NO TOUCH - not sent, the helper is never asked to play, and the windows stay`() {
        noTouch = true
        fingers.down() // it does not wait for a finger either
        val from = clock.now()
        assertEquals(Moves.NO_TOUCH, notSent(move()))
        assertEquals(emptyList<String>(), log)
        assertEquals(from, clock.now())
        noTouch = false
        fingers.up()
        clock.pass(Fingers.QUIET_MS)
        assertTrue("the switch counts for each move", move() is Played.Sent)
    }

    @Test
    fun `windows that do not go away - not sent`() {
        onAway = { throw IllegalStateException("The display does not follow the overlay") }
        assertEquals("The windows of the app did not go away", notSent(move()))
        assertEquals(listOf("away", "unhide"), log)
    }

    @Test
    fun `no move without the look at the fingers, and one look is for one move`() {
        assertTrue(moves.play(emptyList(), 77) is Played.NotSent)
        assertTrue(move() is Played.Sent)
        assertTrue(moves.play(emptyList(), 77) is Played.NotSent)
        assertEquals(1, log.count { it.startsWith("play") })
    }

    // ---- the fingers

    @Test
    fun `the fingers - quiet at once when nothing was seen, and the number changes with each touch`() {
        assertEquals(0L, fingers.quiet(0))
        fingers.down()
        assertNull(fingers.quiet(0))
        fingers.up()
        fingers.outside(FINGER)
        assertEquals(3L, fingers.seen())
        assertNull("it cannot be quiet in this time", fingers.quiet(Fingers.QUIET_MS - 1))
        assertEquals(3L, fingers.quiet(Fingers.QUIET_MS))
        assertEquals(START + Fingers.QUIET_MS, clock.now())
        fingers.down()
        fingers.gone(Pane.BAR) // its UP never comes
        assertEquals(4L, fingers.quiet(Fingers.QUIET_MS))
        fingers.outside(Fingers.HELPER_DEVICE)
        assertEquals("the helper does not play now: this is a touch like each other", "5 0", "${fingers.seen()} ${fingers.own()}")
        fingers.moving(true)
        fingers.outside(Fingers.HELPER_DEVICE)
        fingers.outside(FINGER)
        fingers.moving(false)
        assertEquals("6 1", "${fingers.seen()} ${fingers.own()}")
    }

    @Test
    fun `the fingers - the touches of the game have a number of their own, and no touch of the bar, no UP and no DOWN of the helper changes it`() {
        fun changes(what: () -> Unit) = fingers.game().let { before -> what(); fingers.game() != before }
        for (pane in listOf(Pane.BAR, Pane.HANDLE, Pane.RULES, Pane.BOARD)) assertFalse("$pane", changes { fingers.down(pane); fingers.up(pane); fingers.gone(pane) })
        assertTrue(changes { fingers.outside(4) })
        assertTrue("before a move a touch of that device is no touch of this app", changes { fingers.outside(Fingers.HELPER_DEVICE) })
        fingers.moving(true)
        assertFalse("the helper plays", changes { fingers.outside(Fingers.HELPER_DEVICE) })
        assertTrue(changes { fingers.outside(4) })
    }

    @Test
    fun `the fingers - the bar and the handle are counted apart, and the end of one window says nothing about a finger on the other`() {
        // Review 150: for half a second after a fold or an unfold both windows are on the screen, and one of them leaves then
        fingers.down(Pane.BAR)
        fingers.down(Pane.HANDLE)
        clock.pass(Fingers.QUIET_MS)
        fingers.gone(Pane.HANDLE)
        assertNull("the finger on the bar is still down", fingers.quiet(0))
        fingers.down(Pane.HANDLE)
        fingers.up(Pane.HANDLE)
        assertNull("the UP of the handle is not the UP of the bar", fingers.quiet(Fingers.QUIET_MS))
        fingers.gone(Pane.BAR)
        assertEquals(4L, fingers.quiet(0))
        fingers.down(Pane.HANDLE)
        clock.pass(Fingers.QUIET_MS)
        fingers.gone(Pane.BAR)
        fingers.up(Pane.BAR)
        assertNull("and the end of the bar says nothing about a finger on the handle", fingers.quiet(Fingers.QUIET_MS))
        fingers.up(Pane.HANDLE)
        assertEquals(7L, fingers.quiet(Fingers.QUIET_MS))
    }

    // ---- the times of the helper (work order 137)

    /** A finger that measures, as the helper of a game move ([Helpers]). */
    private inner class Measured(var times: Timing?, val played: () -> Played) : TouchPlayer, Timed {
        override val lastTiming get() = times
        override fun play(events: List<TouchEvent>, downBeforeMs: Long) = played()
    }

    private fun helperLines(finger: TouchPlayer): List<String> {
        val out = ArrayList<String>()
        val game = Moves(windows, fingers, finger, clock, { false }) { out += it }
        game.ready()
        game.play(emptyList(), 77)
        return out.filter { it.startsWith("move: helper") }
    }

    @Test
    fun `a game move - one line of the log has the times that the helper measured, in the words of the test screen`() {
        val times = Timing(START + 50, START + 850, 792, 800_400, 3_000, 700, 10_300, 5_700)
        val line = "move: helper: planned 792 ms, real 800.400 ms, largest lateness 3.000 ms, smallest gap before a MOVE 5.700 ms, gaps 0.700 to 10.300 ms, DOWN to UP 800 ms"
        assertEquals(listOf(line), helperLines(Measured(times) { Played.Sent(START + 50, START + 850) }))
        for (part in Trial.numbers(times).split(", ")) assertTrue("the words of the test screen: $part", part in line)
        assertTrue("the gap before the UP does not stand for the gap before a MOVE", "smallest gap before a MOVE 5.700 ms" in line && "gaps 0.700 to" in line)
        assertEquals("a whole list that was late has its times too", listOf(line), helperLines(Measured(times) { Played.Uncertain("late: x") }))
        assertEquals("a touch without times says so", listOf("move: helper: no times"), helperLines(Measured(null) { Played.Uncertain("x") }))
        assertEquals("nothing was played: no line, and no number of an older touch", emptyList<String>(), helperLines(Measured(times) { Played.NotSent("x") }))
        val throws = object : TouchPlayer, Timed {
            override val lastTiming: Timing? get() = throw IllegalStateException()
            override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played = Played.Sent(clock.now(), clock.now())
        }
        lines.clear()
        val game = Moves(windows, fingers, throws, clock, { false }) { lines += it }
        game.ready()
        assertTrue("the line of the log never changes what the move was", game.play(emptyList(), 77) is Played.Sent)
        assertTrue("move: helper: no times" in lines)
        assertEquals("a finger that does not measure (the test screen writes this line itself)", emptyList<String>(), helperLines(object : TouchPlayer {
            override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played = Played.Sent(clock.now(), clock.now())
        }))
    }

    // ---- the helper line in the private log file of the app (review 137, M2)

    @Test
    fun `the helper line of each game move goes to the private log file - no other line, nothing before the UP, and a write that fails changes no move and is not tried again`() {
        val folder = File("build/tmp/moves-keep-${System.nanoTime()}").apply { mkdirs() }
        try {
            val file = File(folder, TestLog.NAME)
            val times = Timing(START + 50, START + 850, 792, 800_400, 3_000, 700, 10_300, 5_700)
            var to = folder // where the overlay writes
            val wrote = ArrayList<Boolean>()
            // the log of the overlay, as `OverlayService` makes it: logcat (here [lines]), then the keeper. [log] gets `folder` each time the keeper asks for the folder of the file
            val game = Moves(windows, fingers, Measured(times) { log += "UP"; clock.pass(800); Played.Sent(START + 50, START + 850) }, clock, { false }) { line ->
                lines += line
                wrote += Moves.keep({ log += "folder"; to }, line, clock)
            }
            game.ready()
            assertTrue(game.play(emptyList(), 77) is Played.Sent)
            val helper = "move: helper: ${Moves.times(times)}"
            assertEquals("one line, with the time of the phone clock, as each line of that file", listOf("${clock.now()} game: $helper"), file.readLines())
            assertEquals("the file is asked for only after the UP: no write can delay the DOWN or an event of the move", listOf("away", "UP", "folder", "unhide"), log)
            assertEquals("each other line of the log is refused before the file", listOf(helper), lines.filterIndexed { i, _ -> wrote[i] })
            assertTrue("lines came before the play and after it", lines.indexOf(helper) in 2 until lines.size - 1)
            // a second move: one line more
            game.ready()
            game.play(emptyList(), 77)
            assertEquals(2, file.readLines().size)
            // the file cannot be written (its folder is a file): the move is what it was, logcat has the line, nothing is thrown
            to = file
            lines.clear()
            wrote.clear()
            game.ready()
            assertTrue("a failed write never makes a sent move not sure", game.play(emptyList(), 77) is Played.Sent)
            assertNull(game.doubt)
            assertEquals(listOf(helper), lines.filter { it.startsWith(Moves.HELPER) })
            assertEquals("one try for the line, and it failed", listOf(false), wrote.filterIndexed { i, _ -> lines[i].startsWith(Moves.HELPER) })
            assertEquals(2, file.readLines().size)
            // the folder is good again: the next line is written, and the lost one does not come back
            to = folder
            clock.pass(1_000)
            assertTrue(Moves.keep({ to }, "${Moves.HELPER}no times", clock))
            assertEquals(listOf("${clock.now()} game: move: helper: no times"), file.readLines().drop(2))
            // the keeper itself: only the helper line, one line for one call, and a folder that cannot be asked is a failed write too
            var asked = 0
            for (other in listOf("IDLE wave 1  no_damage", "move: sent, DOWN 0 ms after MOVING, DOWN to UP 800 ms", "move: not sent: x", "hide 0 ms", "", " ${Moves.HELPER}x")) {
                assertFalse(other, Moves.keep({ asked++; to }, other, clock))
            }
            assertEquals("no other line asks for the folder, and none is written", listOf(0, 3), listOf(asked, file.readLines().size))
            assertFalse(Moves.keep({ throw IllegalStateException("no folder") }, "${Moves.HELPER}x", clock))
            assertTrue(Moves.keep({ to }, "${Moves.HELPER}two\nlines", clock))
            assertEquals(listOf(4, "${clock.now()} game: move: helper: two lines"), file.readLines().let { listOf(it.size, it.last()) })
            assertFalse("the size rule of the file is the one of the test screen", File(file.path + ".old").exists())
        } finally {
            folder.deleteRecursively()
        }
    }

    // ---- the keys

    /** Three keys of a bar. A label with `-` at its front is grey. */
    private fun keys(vararg labels: String) = labels.map { Key(it.removePrefix("-"), if (it.startsWith("-")) null else if (it == "Stop") Tap.Stop else Tap.Plan) }

    @Test
    fun `a key takes no tap in the first half second after it came alive or changed - Stop always does`() {
        val rest = KeyRest(clock)
        assertFalse(rest.takes(0))
        rest.set(keys("Yes", "-No", "Stop"))
        assertEquals(listOf(false, false, true), (0..2).map(rest::takes))
        clock.pass(KeyRest.DEAD_MS)
        assertEquals(listOf(true, false, true), (0..2).map(rest::takes))
        rest.set(keys("Yes", "-No", "Stop")) // the same keys again
        assertTrue(rest.takes(0))
        rest.set(keys("Go", "No", "Stop")) // Go in the place of Yes, and No came alive
        clock.pass(KeyRest.DEAD_MS - 1)
        assertEquals(listOf(false, false, true), (0..2).map(rest::takes))
        clock.pass(1)
        assertEquals(listOf(true, true, true), (0..2).map(rest::takes))
        rest.set(keys("-Go", "No", "-Stop")) // Go is grey while the app works
        clock.pass(5_000)
        assertEquals(listOf(false, true, false), (0..2).map(rest::takes))
        rest.set(keys("Go", "No", "Stop")) // and alive again, for another plan: the same name, but nobody has read this path
        assertEquals(listOf(false, true, true), (0..2).map(rest::takes))
        clock.pass(KeyRest.DEAD_MS)
        assertTrue(rest.takes(0))
        assertFalse(rest.takes(3))
    }

    @Test
    fun `a Stop in the place of Back waits its half second - the second tap of a double tap on Back does not drop the path, and each other Stop counts at once`() {
        // Issue #134 (review 153, L4)
        val rest = KeyRest(clock)
        val back = listOf(Key("Use", Tap.Clear), Key("Back", Tap.Back))
        val path = listOf(Key("Go", Tap.Plan), Key("Stop", Tap.Stop))
        rest.set(back)
        clock.pass(KeyRest.DEAD_MS)
        assertTrue("the tap on Back", rest.takes(1))
        rest.set(path)
        assertFalse("the second tap, on the same place", rest.takes(1))
        clock.pass(300)
        rest.set(path) // the same view again keeps the time
        clock.pass(KeyRest.DEAD_MS - 301)
        assertFalse(rest.takes(1))
        clock.pass(1)
        assertTrue(rest.takes(1))
        rest.set(listOf(Key("Go", null), Key("Stop", Tap.Stop)))
        assertTrue("the same Stop in the next view", rest.takes(1))
        // a Stop that is dead after Back, and comes with the next tap: something is under way then, and it counts at once
        rest.set(back)
        rest.set(listOf(Key("Plan", Tap.Plan), Key("Stop", null)))
        rest.set(path)
        assertTrue(rest.takes(1))
        // and after an unfold no key of before counts
        rest.set(back)
        rest.set(path)
        rest.forget()
        rest.set(path)
        assertTrue(rest.takes(1))
    }

    private companion object {
        const val START = 50_000L
        const val FINGER = 4 // the device number of a touch screen
    }
}
