package dev.autospinner.client.test

import dev.autospinner.client.net.Device
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.root.Golden
import dev.autospinner.client.root.Timing
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.FrameSource
import dev.autospinner.client.session.Played
import dev.autospinner.client.session.TouchPlayer
import dev.autospinner.client.ui.Bar
import dev.autospinner.client.ui.Drawing
import dev.autospinner.client.ui.Fingers
import dev.autospinner.client.ui.Hand
import dev.autospinner.client.ui.Helpers
import dev.autospinner.client.ui.KeyRest
import dev.autospinner.client.ui.Moves
import dev.autospinner.client.ui.Windows
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.IOException

/** The test screen with fakes for each lock, for the guard and for the helper: what is played, and above all what is not. No Android. */
class TrialTest {
    /** A clock that only the test moves. */
    private class Hours : Clock {
        var time = START
        override fun now() = time
        override fun sleep(ms: Long) = pass(ms)
        fun pass(ms: Long) {
            time += ms
        }
    }

    private val clock = Hours()
    private val fingers = Fingers(clock)
    private val log = ArrayList<String>()
    private val lines = ArrayList<String>()

    // the locks and the guard
    private var overlay = false
    private var resumed = true
    private var focused = true
    private var ours = true
    private var covers = true
    private val front = object : Front {
        override fun ours() = ours
        override fun resumed() = resumed
        override fun focused() = focused
        override fun covers() = covers
    }
    private val guard = Guard({ overlay }, front)

    // the helper
    private var phone = Device(true, false, "1080x2340")
    private var starts = 0
    private var start: () -> Unit = {}
    private var timing: Timing? = null
    private val played = ArrayList<List<TouchEvent>>()
    private var helper: (List<TouchEvent>, Long) -> Played = { events, _ ->
        val down = clock.now()
        fingers.outside(Fingers.HELPER_DEVICE) // the watcher sees the DOWN of the helper
        clock.pass(events.last().ms.toLong())
        timing = Timing(down, clock.now(), events.last().ms.toLong(), events.last().ms * 1_000L + 400, 391, 7_611, 8_402)
        Played.Sent(down, clock.now())
    }
    private val helpers = Helpers {
        starts++
        start()
        Hand(object : FrameSource {
            override fun capture(): Frame = throw IOException("the test screen takes no picture")
            override fun device(): Device {
                log += "state"
                return phone
            }
        }, object : TouchPlayer {
            override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
                log += "play ${downBeforeMs - clock.now()} ms before the limit"
                played += events
                return helper(events, downBeforeMs)
            }
        }) { log += "close" }
    }

    private var onAway: () -> Unit = {}
    private val windows = object : Windows {
        override fun show(bar: Bar, drawing: Drawing?) {
            log += "show ${bar.status.take(4)} keys=${bar.keys.size} drawing=$drawing"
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

    private val trial = Trial(windows, fingers, helpers, clock, guard, { timing }) { lines += it }

    private fun nothing(text: String, why: String, list: Lists = Lists.SHORT) = assertEquals("play ${list.name}: nothing was played: $why", text.substringBefore(" | "))

    // ---- a play

    @Test
    fun `a play goes the way of a real move - the state of the phone, the windows away, the helper, the bar back`() {
        val text = trial.play(Lists.SHORT)
        assertEquals("the DOWN has 1 s from the moment when the fingers were quiet; the windows took 50 ms of it", listOf("state", "away", "play 950 ms before the limit", "unhide"), log)
        assertSame("the constant itself goes to the helper", Lists.SHORT.events, played.single())
        assertEquals(
            "play SHORT: sent | helper: planned 1008 ms, real 1008.400 ms, largest lateness 0.391 ms, gaps 7.611 to 8.402 ms, DOWN to UP 1008 ms | at the end: the test screen is still in front",
            text,
        )
        assertEquals(
            listOf(
                "play SHORT: asked (128 events, 1008 ms)", "move: waited 0 ms for the fingers", "move: the windows are away 50 ms after MOVING", "move: the app saw no real finger and 1 DOWN of the helper",
                "move: sent, DOWN 50 ms after MOVING, DOWN to UP 1008 ms", text,
            ),
            lines,
        )
        log.clear()
        clock.pass(5_000)
        assertTrue(trial.play(Lists.LONG).startsWith("play LONG: sent | helper: planned 4368 ms, real 4368.400 ms"))
        assertSame(Lists.LONG.events, played.last())
        assertEquals("the helper lives: it is not started again", 1, starts)
    }

    @Test
    fun `begin - the bar TEST has no key, nothing is above the board, and the helper starts`() {
        assertEquals(Trial.READY, trial.begin())
        assertEquals(listOf("show TEST keys=0 drawing=null", "state"), log)
        assertEquals(1, starts)
        assertTrue(Trial.BAR.status.startsWith("TEST"))
        assertFalse(Trial.BAR.speedFree)
        assertEquals("nothing is played by a start", 0, played.size)
        focused = false
        assertEquals("the helper starts also then, and the screen says what is in the way", Guard.NO_FOCUS, trial.begin())
    }

    @Test
    fun `begin - no root, or no bar - the reason comes to the screen`() {
        start = { throw IOException("No root: denied, or the helper did not start") }
        assertEquals("No root: denied, or the helper did not start", trial.begin())
        start = {}
        assertEquals(Trial.READY, trial.begin())
        val broken = Trial(object : Windows by windows {
            override fun show(bar: Bar, drawing: Drawing?) {
                throw IllegalStateException("The display does not follow the overlay")
            }
        }, fingers, helpers, clock, guard, { timing }) {}
        assertEquals("The bar TEST is not on the display (The display does not follow the overlay). Nothing can be played", broken.begin())
    }

    // ---- the locks and the guard: what is never played

    @Test
    fun `the overlay runs - nothing is played, and nothing of the play begins`() {
        overlay = true
        nothing(trial.play(Lists.SHORT), Ways.OVERLAY_RUNS)
        assertEquals("no question to the helper, no window moves", emptyList<String>(), log)
        assertEquals(0, starts)
        overlay = false
        assertTrue(trial.play(Lists.SHORT).startsWith("play SHORT: sent"))
    }

    @Test
    fun `the overlay starts after the first look - the gate refuses directly before the helper, and the bar comes back`() {
        onAway = { overlay = true }
        nothing(trial.play(Lists.LONG), Ways.OVERLAY_RUNS, Lists.LONG)
        assertEquals(listOf("state", "away", "unhide"), log)
        assertEquals(0, played.size)
    }

    @Test
    fun `the app is not in front - nothing is played, for each sign of it`() {
        val signs = listOf<Pair<(Boolean) -> Unit, String>>(
            { on: Boolean -> resumed = on } to Guard.NOT_RESUMED, { on: Boolean -> focused = on } to Guard.NO_FOCUS,
            { on: Boolean -> ours = on } to Guard.NOT_OURS, { on: Boolean -> covers = on } to Guard.NOT_COVERED,
        )
        for ((set, why) in signs) {
            log.clear()
            set(false)
            nothing(trial.play(Lists.SHORT), why)
            assertEquals(why, emptyList<String>(), log)
            set(true)
        }
        assertEquals(0, played.size)
    }

    @Test
    fun `the app leaves the front while the windows go away - the gate refuses directly before the helper`() {
        val signs = listOf<Pair<(Boolean) -> Unit, String>>(
            { on: Boolean -> resumed = on } to Guard.NOT_RESUMED, { on: Boolean -> focused = on } to Guard.NO_FOCUS,
            { on: Boolean -> ours = on } to Guard.NOT_OURS, { on: Boolean -> covers = on } to Guard.NOT_COVERED,
        )
        for ((set, why) in signs) {
            log.clear()
            onAway = { set(false) }
            val text = trial.play(Lists.SHORT)
            nothing(text, why)
            assertTrue("nothing was injected: no times, also not the old ones", text.endsWith("| helper: no times"))
            assertEquals(why, listOf("state", "away", "unhide"), log)
            onAway = {}
            set(true)
            clock.pass(Fingers.QUIET_MS)
        }
        assertEquals(0, played.size)
    }

    @Test
    fun `the helper says that the screen is off, that the game is in front, or another screen - nothing is played`() {
        for ((device, why) in listOf(
            Device(false, false, "1080x2340") to Guard.ASLEEP,
            Device(true, true, "1080x2340") to Guard.GAME,
            Device(true, false, "2340x1080") to "The root helper reads the screen as 2340x1080. The lists are for 1080x2340",
            Device(true, false, "unknown") to "The root helper reads the screen as unknown. The lists are for 1080x2340",
        )) {
            log.clear()
            phone = device
            nothing(trial.play(Lists.SHORT), why)
            assertEquals("the windows stay, the helper is not asked to play", listOf("state"), log)
        }
        assertEquals(0, played.size)
    }

    @Test
    fun `no root helper - nothing is played, and the next play asks again`() {
        start = { throw IOException("No root: denied, or the helper did not start") }
        nothing(trial.play(Lists.SHORT), "No root: denied, or the helper did not start")
        start = { throw IOException("A root helper is in use already. Close it before a new start") } // the worker of an overlay that was closed still finishes its move
        nothing(trial.play(Lists.SHORT), "A root helper is in use already. Close it before a new start")
        assertEquals(emptyList<String>(), log)
        start = {}
        assertTrue(trial.play(Lists.SHORT).startsWith("play SHORT: sent"))
        assertEquals(3, starts)
    }

    // ---- the gate: only the two constants

    @Test
    fun `a list that is not one of the two constants is never played`() {
        var asked = 0
        val gate = Gate(object : TouchPlayer {
            override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played = Played.Sent(1, 2).also { asked++ }
        }, guard)
        val short = Lists.SHORT.events
        val others = listOf(
            emptyList(),
            short.dropLast(1),
            short + short.last(),
            short.toMutableList().also { it[5] = it[5].copy(x = it[5].x + 1) }, // one point, one pixel
            short.toMutableList().also { it[5] = it[5].copy(ms = it[5].ms + 1) }, // one time, one millisecond
            short.map { if (it.kind == 'u') it else it.copy(y = it.y - 400) }, // the same L on the enemy area
            Lists.LONG.events.reversed(),
            Golden.plans.first().events, // a real list of the tools, on the board
            Golden.plans.last().events,
        )
        for (list in others) assertEquals(Gate.NOT_A_LIST, (gate.play(list, Long.MAX_VALUE) as Played.NotSent).why)
        assertEquals(0, asked)
        for (list in Lists.entries) assertTrue(gate.play(list.events, Long.MAX_VALUE) is Played.Sent)
        assertTrue("the same events in another object are the constant too", gate.play(short.toList(), Long.MAX_VALUE) is Played.Sent)
        assertEquals(3, asked)
        overlay = true
        assertEquals("the guard also counts for a right list", Ways.OVERLAY_RUNS, (gate.play(short, Long.MAX_VALUE) as Played.NotSent).why)
        assertEquals(3, asked)
    }

    // ---- the answers of the helper

    @Test
    fun `late - the whole list, the reason, and the times of the helper`() {
        helper = { events, _ ->
            fingers.outside(Fingers.HELPER_DEVICE)
            timing = Timing(clock.now(), clock.now() + 4_381, events.last().ms.toLong(), 4_381_000, 12_345, 4_000, 20_345)
            Played.Uncertain("late: one event was 12.345 ms late (the limit is 8 ms). The whole list was played, and the finger is up")
        }
        assertEquals(
            "play LONG: uncertain (late): late: one event was 12.345 ms late (the limit is 8 ms). The whole list was played, and the finger is up | helper: planned 4368 ms, real 4381.000 ms, " +
                "largest lateness 12.345 ms, gaps 4.000 to 20.345 ms, DOWN to UP 4381 ms | at the end: the test screen is still in front",
            trial.play(Lists.LONG),
        )
    }

    @Test
    fun `a fault, and a refusal of the helper - no times, and never the times of an older play`() {
        assertTrue(trial.play(Lists.SHORT).contains("real 1008.400 ms"))
        clock.pass(1_000)
        helper = { _, _ -> Played.NotSent("too late for the DOWN") } // the real helper forgets its old times at each play; this fake keeps them, and the screen must not show them
        assertEquals("play SHORT: nothing was played: too late for the DOWN | helper: no times", trial.play(Lists.SHORT))
        timing = null
        helper = { _, _ -> Played.Uncertain("a gap of more than 1 s before event 11. The finger is up") }
        assertEquals("play SHORT: uncertain (fault): a gap of more than 1 s before event 11. The finger is up | helper: no times | at the end: the test screen is still in front", trial.play(Lists.SHORT))
    }

    @Test
    fun `a real finger during the list - touched, and the screen that left the front during the list is named`() {
        val sent = helper
        helper = { events, limit -> sent(events, limit).also { fingers.outside(FINGER) } }
        val text = trial.play(Lists.SHORT)
        assertTrue(text, text.startsWith("play SHORT: uncertain (touched): touched: the app saw a real finger on the screen during the move"))
        assertTrue(lines.toString(), "move: the app saw a real finger and 1 DOWN of the helper" in lines)
        clock.pass(Fingers.QUIET_MS)
        helper = { events, limit -> sent(events, limit).also { resumed = false } }
        assertTrue(trial.play(Lists.SHORT).endsWith(" | at the end: ${Guard.NOT_RESUMED}"))
    }

    @Test
    fun `a finger a moment before delays the list, and a finger that stays on the bar stops it - the rules of a real move`() {
        fingers.outside(FINGER) // the tap on Yes itself: the bar sees it, as it sees a tap on the game
        clock.pass(120)
        assertTrue(trial.play(Lists.SHORT).startsWith("play SHORT: sent"))
        assertEquals("move: waited ${Fingers.QUIET_MS - 120} ms for the fingers", lines[1])
        assertEquals("the limit for the DOWN counts from the end of this wait", "play 950 ms before the limit", log[2])
        log.clear()
        fingers.down()
        nothing(trial.play(Lists.SHORT), Moves.FINGER)
        assertEquals("the windows stay", listOf("state"), log)
    }

    @Test
    fun `the helper does not see its own touch - the log says BLIND`() {
        helper = { events, _ -> Played.Sent(clock.now(), clock.now() + events.last().ms) }
        assertTrue(trial.play(Lists.SHORT).startsWith("play SHORT: sent"))
        assertTrue(lines.toString(), lines.any { it.endsWith("0 DOWN of the helper (BLIND: it cannot see a finger during a move)") })
    }

    // ---- the two locks of the settings screen

    @Test
    fun `the key of the test screen is dead while the overlay runs`() {
        val ways = Ways()
        assertEquals(Ways.OVERLAY_RUNS, ways.invite(overlayRuns = true))
        assertFalse("and a dead key opens nothing", ways.enter(Any(), overlayRuns = false))
        assertNull(ways.whyNoOverlay())
    }

    @Test
    fun `the test screen opens only after a tap on its key, one time, and never beside the overlay`() {
        val ways = Ways()
        assertFalse("a start by another way, or a screen that Android made again", ways.enter(Any(), overlayRuns = false))
        assertNull(ways.invite(overlayRuns = false))
        assertTrue(ways.enter("first", overlayRuns = false))
        assertFalse("one tap opens one screen", ways.enter("second", overlayRuns = false))
        assertNull(ways.invite(overlayRuns = false))
        assertFalse("the overlay came between the tap and the screen", ways.enter("third", overlayRuns = true))
        ways.leave("first")
        assertNull("the screen that was refused is not open", ways.whyNoOverlay())
    }

    @Test
    fun `Start overlay is dead while the test screen is open or comes, and until its worker has ended`() {
        val ways = Ways()
        assertNull(ways.whyNoOverlay())
        ways.invite(overlayRuns = false)
        assertEquals("the key was tapped, the screen comes", Ways.TEST_OPEN, ways.whyNoOverlay())
        ways.lapse()
        assertNull("the settings screen is in front again and no test screen came", ways.whyNoOverlay())
        ways.invite(overlayRuns = false)
        assertTrue(ways.enter("a", overlayRuns = false))
        ways.lapse()
        assertEquals(Ways.TEST_OPEN, ways.whyNoOverlay())
        ways.invite(overlayRuns = false)
        assertTrue(ways.enter("b", overlayRuns = false))
        ways.leave("a")
        assertEquals("one screen is still open", Ways.TEST_OPEN, ways.whyNoOverlay())
        ways.leave("b")
        assertNull(ways.whyNoOverlay())
    }

    // ---- one question before each play

    @Test
    fun `one question before each play - Yes counts one time, not at once, and not during a play`() {
        val desk = Desk(clock)
        assertNull("no question, no play", desk.yes())
        assertTrue(desk.ask(Lists.LONG))
        clock.pass(KeyRest.DEAD_MS - 1)
        assertNull("a second tap on the screen does not answer a question that nobody read", desk.yes())
        assertEquals(Lists.LONG, desk.asked)
        clock.pass(1)
        assertEquals(Lists.LONG, desk.yes())
        assertTrue(desk.busy)
        assertNull("one Yes, one play", desk.yes())
        assertFalse("no question during a play", desk.ask(Lists.SHORT))
        assertNull(desk.asked)
        desk.done()
        clock.pass(60_000)
        assertNull("the next play needs a new question", desk.yes())
        assertTrue(desk.ask(Lists.SHORT))
        assertTrue("the last question counts", desk.ask(Lists.LONG))
        clock.pass(KeyRest.DEAD_MS)
        desk.no()
        assertNull(desk.yes())
        assertFalse(desk.busy)
    }

    private companion object {
        const val START = 70_000L
        const val FINGER = 4 // the device number of a touch screen
    }
}
