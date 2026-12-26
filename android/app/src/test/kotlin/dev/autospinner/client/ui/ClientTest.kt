package dev.autospinner.client.ui

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.Device
import dev.autospinner.client.net.FakeService
import dev.autospinner.client.net.Format
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.Request
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.net.recorded
import dev.autospinner.client.root.Timing
import dev.autospinner.client.session.FrameSource
import dev.autospinner.client.session.Played
import dev.autospinner.client.session.Rig
import dev.autospinner.client.session.Tap
import dev.autospinner.client.session.TouchPlayer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.io.IOException
import java.util.Collections
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

/** The whole app without Android: the real state machine and HTTP client, a fake service, a fake display and a fake helper. One log for all of them. */
class ClientTest {
    @get:Rule val hang: Timeout = Timeout(5, TimeUnit.MINUTES) // for a deadlock only

    private val log: MutableList<String> = Collections.synchronizedList(ArrayList())
    private val lines: MutableList<String> = Collections.synchronizedList(ArrayList()) // the log of the phone
    private val clock = Rig.FakeClock()
    private val fingers = Fingers(clock)
    private var noTouch = false
    private var enemyRead = true
    private var number = 0
    private var open: () -> Hand = { hand }

    private val hand = Hand(object : FrameSource {
        override fun capture(): Frame {
            log += "capture"
            return Frame(byteArrayOf(9, (++number).toByte()), clock.now(), device(), Format.RECORDER).also { clock.pass(100) }
        }

        override fun device() = Device(true, true, "1080x2340")
    }, object : TouchPlayer {
        override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
            onPlay()
            val down = clock.now()
            clock.pass(events.last().ms.toLong())
            log += "UP"
            return Played.Sent(down, clock.now())
        }
    }) { log += "helper closed" }
    private var onPlay: () -> Unit = {}

    private inner class Display(private val user: (Bar, Drawing?) -> Unit) : Windows {
        @Volatile var closed = false
        override fun show(bar: Bar, drawing: Drawing?) {
            if (closed) throw IllegalStateException("closed")
            log += (if (bar.folded) "HANDLE" else bar.status) + (if (drawing != null) " +path" else "") // a folded bar is not on the screen: only its handle
            user(bar, drawing)
        }

        override fun hide() {
            if (closed) throw IllegalStateException("closed")
            log += "hide"
        }

        override fun unhide() {
            log += "unhide"
        }

        override fun away() {
            if (closed) throw IllegalStateException("closed")
            log += "away"
        }
    }

    /** What the bar said, without the other lines of the log. */
    private val said get() = log.toList().filter { it !in setOf("capture", "hide", "unhide", "away", "UP", "helper closed") }

    private fun client(act: (Int, Request) -> Act, user: Client.(Bar, Drawing?) -> Unit): Triple<Client, Display, FakeService> {
        lateinit var c: Client
        val display = Display { bar, drawing -> c.user(bar, drawing) }
        val service = FakeService(act = act)
        c = Client(service.bridge(), Form("127.0.0.1", "1", "x".repeat(24), noTouch = noTouch, enemyRead = enemyRead), display, Helpers { open() }, clock, fingers) { lines += it }
        return Triple(c, display, service)
    }

    private val rows = recorded("not_sent") // start, plan, ticket, confirm, result
    private fun Client.key(bar: Bar, label: String) = bar.keys.single { it.label == label }.tap.let { it != null && tap(it) }

    @Test
    fun `one overlay from start to end - Start by itself, each picture between hide and show, no window of the app on the screen at the touch, one touch`() {
        var ready = 0
        val times = Timing(1, 2, 3, 4_000, 5_000, 6_000, 7_000, 8_000)
        hand.timing = { times } // as the root helper measures its touch
        val same = recorded("preview").last { it.call == "result" }.answer
        val (c, _, service) = client({ i, r -> Act.Answer(200, if (r.call == "result") same else if (r.call == "session/stop") "{}" else rows[if (r.call == "plan") 1 else i].answer) }) { bar, _ ->
            when {
                bar.status == "Wave 1" -> assertTrue(key(bar, "Plan"))
                bar.keys[1].tap is Tap.Go && ++ready == 1 -> assertTrue(key(bar, "Go"))
                ready == 2 -> close()
            }
        }
        service.use { c.run() }
        assertEquals("session/start", service.calls.first())
        assertEquals("fast", service.seen.first().fields["speed"])
        val all = log.toList()
        all.indices.filter { all[it] == "capture" }.let { shots ->
            assertTrue(shots.size >= 3)
            for (i in shots) assertEquals(listOf("hide", "capture", "unhide"), all.subList(i - 1, i + 2))
        }
        assertEquals("one Go is one touch", 1, all.count { it == "UP" })
        assertEquals("both windows are away from before the DOWN until after the UP", listOf("away", "UP", "unhide"), all.subList(all.indexOf("UP") - 1, all.indexOf("UP") + 2))
        assertEquals(1, all.count { it == "away" })
        assertFalse("the bar of MOVING is never on the screen", all.any { "MOVING" in it })
        assertTrue(all.any { it.endsWith("+path") })
        assertEquals("helper closed", all.last())
        assertTrue(lines.toString(), "hide 0 ms, stamp after 0 ms, picture after 100 ms" in lines && lines.any { it.startsWith("MOVING wave 1") })
        assertTrue("the time from MOVING to the DOWN is in the log", lines.any { it.startsWith("move: sent, DOWN 0 ms after MOVING, DOWN to UP ") })
        assertEquals("work order 137: one line with the times of the helper for the one move of the game", listOf("move: helper: ${Moves.times(times)}"), lines.filter { it.startsWith("move: helper") })
        assertFalse(lines.any { "xxxx" in it || "127.0" in it })
    }

    @Test
    fun `Enemy read OFF through the whole app - the start says it to the PC, the first line says it in full one time, and each line has the short word`() {
        enemyRead = false
        val off = recorded("enemy_off") // the real service with OFF: start, plan
        var shown = 0
        val (c, _, service) = client({ i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else off[i].answer) }) { bar, _ ->
            when {
                ++shown > 30 || (shown > 1 && bar.keys[0].tap is Tap.Start) -> close() // the app does another thing, or the start failed: the test must not go on for ever
                bar.keys[0].tap == Tap.Plan -> assertTrue(key(bar, "Plan")) // the first rest of the session
                bar.keys[1].tap is Tap.Go -> close()
            }
        }
        service.use { c.run() }
        assertEquals(listOf("session/start", "plan", "session/stop"), service.calls)
        assertEquals(false, service.seen.first().fields["enemy_read"])
        assertEquals(listOf("no ER | Wave 1. Enemy read is OFF: you set the rules"), said.filter { "OFF" in it })
        assertTrue(said.toString(), said.size >= 5 && said.all { it.startsWith("no ER | ") })
    }

    @Test
    fun `the fold through the whole app - the key of the bar, the handle, and between them no picture, no window away, no touch, no call to the PC and no key that counts`() {
        // Work order 150. The user folds the bar at rest, walks through the game, and unfolds it on the board. Then Plan works as before.
        val taps = ArrayList<String>()
        var step = 0
        var mark = 0
        var between: List<String>? = null
        var refused: List<Any?>? = null
        var rest: Bar? = null
        var back: Bar? = null
        var callsAtFold = -1
        var shown = 0
        lateinit var seen: FakeService
        val (c, _, service) = client({ i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else rows[if (r.call == "plan") 1 else i].answer) }) { bar, drawing -> // no assertion here: the machine would go on after it
            when {
                ++shown > 30 -> close().also { taps += "too many views" } // the app does another thing: the test must not go on for ever
                bar.folded && step != 1 -> close().also { taps += "a folded bar that nobody asked for" }
                bar.folded -> {
                    step = 2
                    // each key that the bar had, the taps themselves past the bar, and the function that was the switch for the speed
                    refused = listOf(drawing, key(bar, "Plan"), key(bar, "Auto"), key(bar, "Stop"), tap(Tap.Plan), tap(Tap.Auto), tap(Tap.Stop), tap(Tap.Fold), speed(), bar.fold!!.tap, tap(Tap.Rules))
                    taps += "Unfold: ${tap(Tap.Unfold)}"
                }
                bar.status == "Wave 1" && step == 0 -> {
                    step = 1
                    rest = bar
                    mark = log.size
                    callsAtFold = seen.calls.size
                    taps += "Fold: ${bar.fold!!.tap?.let { tap(it) }}"
                }
                bar.status == "Wave 1" && step == 1 -> close().also { taps += "a bar that is not folded came after the Fold" } // review 150, L1: no wait for the time limit of the test
                bar.status == "Wave 1" && step == 2 -> {
                    step = 3
                    back = bar
                    between = log.toList().drop(mark)
                    taps += "calls between: ${seen.calls.size - callsAtFold}"
                    taps += "Plan: ${key(bar, "Plan")}"
                }
                bar.keys[1].tap is Tap.Go -> close()
                step > 0 && alive(bar).any { it != "Stop" } -> close().also { taps += "not expected: ${bar.status}" }
            }
        }
        seen = service
        service.use { c.run() }
        assertEquals(listOf("Fold: true", "Unfold: true", "calls between: 0", "Plan: true"), taps)
        assertEquals("the key Fold is alive at rest", Tap.Fold, rest!!.fold!!.tap)
        assertEquals("folded: nothing above the board, no key of the bar counts, and no tap past the bar counts", listOf<Any?>(null, false, false, false, false, false, false, false, null, null, false), refused)
        assertEquals("between the fold and the bar that came back: the handle, and nothing else (no hide, no capture, no away, no touch)", listOf("HANDLE", "Wave 1"), between)
        assertEquals("the bar is back as it was", listOf(rest!!.status, rest!!.tone, alive(rest!!)), listOf(back!!.status, back!!.tone, alive(back!!)))
        assertEquals(listOf("session/start", "plan", "session/stop"), service.calls)
        assertEquals("the picture of the plan after the unfold is taken as each picture: the bar hides, and the handle is not there", listOf("hide", "capture", "unhide"), log.toList().let { all -> all.subList(all.indexOf("capture") - 1, all.indexOf("capture") + 2) })
        assertEquals(0, touches())
        assertEquals("the log of the phone has the fold", 1, lines.count { it.startsWith("IDLE wave 1") && it.endsWith(" FOLDED") })
    }

    @Test
    fun `a display that did not follow the first views - the view of an unfold starts no session by itself, and the key Start does it`() {
        // Review 150, L4. The Start that "Start overlay" owes belongs to the first view. Before, it waited for the first view in OFF that the display showed. When the display followed
        // neither the first view nor the view of the fold, that was the view of the unfold: it called the PC and started a root helper.
        val unfolded = CountDownLatch(1)
        val last = java.util.concurrent.atomic.AtomicReference<Bar>()
        val (c, display, service) = client({ _, r -> Act.Answer(200, if (r.call == "session/start") rows[0].answer else "{}") }) { bar, _ ->
            last.set(bar)
            when (bar.status) {
                "Not connected" -> unfolded.countDown()
                "Wave 1" -> close()
            }
        }
        display.closed = true // the display does not follow
        service.use {
            val worker = thread { c.run() }
            fun rests() { // the worker waits for a tap (or has ended: then the checks below say why)
                while (worker.state != Thread.State.WAITING && worker.isAlive) Thread.yield()
            }
            try {
                rests() // the first view was thrown back
                assertTrue("Fold counts in OFF", c.tap(Tap.Fold))
                // the worker made the view of the fold, and the display threw it back too. The worker writes this list: each look at it is under its lock
                while (synchronized(lines) { lines.none { it.endsWith(" FOLDED") } } && worker.isAlive) Thread.yield()
                rests()
                display.closed = false // from now on the display follows
                assertTrue("the handle is the one key", c.tap(Tap.Unfold))
                assertTrue("the display shows the view of the unfold", unfolded.await(10, TimeUnit.SECONDS))
                rests()
                assertEquals("the view of the unfold started nothing", emptyList<String>(), service.calls)
                assertEquals("it is the first view that the display showed", listOf("Not connected"), said)
                assertTrue("the bar has its key Start", c.key(last.get(), "Start"))
            } finally {
                // A check that fails must not leave the worker behind: it waits for a tap for ever, inside the one lock of `Client.run`, and each later test of this JVM that
                // runs a client would wait for that lock until its own time limit.
                worker.join(10_000) // the good way ends by itself: the user closes the overlay at "Wave 1"
                if (worker.isAlive) {
                    c.close()
                    worker.join()
                }
            }
        }
        assertEquals(listOf("session/start", "session/stop"), service.calls)
        assertEquals(listOf("Not connected", "Starting. Allow root when the phone asks", "Wave 1"), said)
    }

    @Test
    fun `no root - a text, no call to the PC, and Start tries again`() {
        val rights = ArrayDeque(listOf(false, true))
        open = { if (rights.removeFirst()) hand else throw IOException("No root: denied") }
        var tries = 0
        val (c, _, service) = client({ i, _ -> Act.Answer(200, if (i == 0) rows[0].answer else "{}") }) { bar, _ ->
            if (bar.status.startsWith("No root")) {
                tries++
                assertTrue(key(bar, "Start"))
            }
            if (bar.status == "Wave 1") close()
        }
        service.use { c.run() }
        assertEquals(1, tries)
        assertEquals(listOf("session/start", "session/stop"), service.calls)
        assertTrue(log.toString(), "No root: denied [no_helper]" in log)
    }

    @Test
    fun `the overlay is closed while the finger moves - the UP comes, then the session and the helper end`() {
        lateinit var display: Display
        lateinit var c: Client
        onPlay = { // the main thread: OverlayService.onDestroy
            c.close()
            display.closed = true
        }
        val (client, windows, service) = client({ i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else rows[i].answer) }) { bar, _ -> if (bar.status == "Wave 1") key(bar, "Plan") else if (bar.keys[1].tap is Tap.Go) key(bar, "Go") }
        c = client
        display = windows
        service.use { c.run() }
        assertEquals(listOf("away", "UP", "unhide", "helper closed"), log.takeLast(4))
        assertEquals(listOf("confirm", "session/stop"), service.calls.takeLast(2))
    }

    @Test
    fun `the overlay is closed while the phone asks for root - the worker does not wait for the answer`() {
        val asks = CountDownLatch(1)
        open = {
            asks.countDown()
            CountDownLatch(1).await() // the user never answers
            hand
        }
        val (c, display, service) = client({ _, _ -> Act.Die }) { _, _ -> }
        service.use {
            val worker = thread { c.run() }
            asks.await()
            c.close()
            display.closed = true
            worker.join()
        }
        assertEquals(emptyList<String>(), service.calls)
    }

    @Test
    fun `Stop while the phone asks for root - back to rest, and the overlay lives`() {
        val asks = CountDownLatch(1)
        var tries = 0
        open = {
            if (++tries == 1) {
                asks.countDown()
                try {
                    CountDownLatch(1).await()
                } catch (_: InterruptedException) { // as RootHelper does it: a text, and the flag is set again
                    Thread.currentThread().interrupt()
                    throw IOException("No root: interrupted")
                }
            }
            hand
        }
        val (c, _, service) = client({ i, _ -> Act.Answer(200, if (i == 0) rows[0].answer else "{}") }) { bar, _ ->
            if (bar.status.startsWith("No root")) assertTrue(key(bar, "Start"))
            if (bar.status == "Wave 1") close()
        }
        service.use {
            val worker = thread { c.run() }
            asks.await()
            assertTrue(c.tap(Tap.Stop))
            worker.join()
        }
        assertEquals(2, tries)
        assertEquals(listOf("session/start", "session/stop"), service.calls)
    }

    @Test
    fun `the bar has no switch for the speed - the speed of the session is the choice of the settings screen, without a session and in one`() {
        // Work order 153: the key Fast / Full left the bar. What `OverlayService` still calls for it changes nothing, starts no session and answers "the tap did not count"
        val said = ArrayList<Boolean?>()
        val (c, _, service) = client({ _, r -> Act.Answer(200, if (r.call == "session/start") rows[0].answer else "{}") }) { bar, _ ->
            assertEquals("no key of the row has the speed", emptyList<String>(), bar.places.map { it.label }.filter { it == "Fast" || it == "Full" })
            assertEquals("eight places", 8, bar.places.size)
            said += speed()
            if (bar.status == "Wave 1") close()
        }
        service.use { c.run() }
        assertTrue(said.isNotEmpty() && said.all { it == null })
        assertEquals("one session, with the speed of the form", listOf("fast"), service.seen.filter { it.call == "session/start" }.map { it.fields["speed"] })
    }

    // ---- the move: real fingers, NO TOUCH

    private var last: Bar? = null
    private val auto = recorded("auto").filterIndexed { i, _ -> i != 1 && i != 2 } // without the first plan and the word about the enemy: start, wave step to auto, plan, ticket, confirm, result (again), result (same, auto may continue), plan, ...

    /** A user who taps [first] at "Wave 1", then Go one time if [go], and closes the overlay when the app waits for him again: [last] is that bar. So no test hangs when the app does another thing. */
    private fun user(first: String, go: Boolean, atGo: () -> Unit = {}): Client.(Bar, Drawing?) -> Unit {
        var step = 0
        return { bar, _ ->
            when {
                step == 0 && bar.status.endsWith("Wave 1") -> {
                    step = 1
                    assertTrue(key(bar, first))
                }
                step == 1 && go && bar.keys[1].tap is Tap.Go -> {
                    step = 2
                    assertTrue(key(bar, "Go"))
                    atGo()
                }
                step >= 1 && bar.keys.any { it.tap != null && it.label != "Stop" } -> {
                    last = bar
                    close()
                }
            }
        }
    }

    private fun alive(bar: Bar) = bar.keys.filter { it.tap != null }.map { it.label }
    private fun touches() = log.count { it == "UP" }
    private fun told(service: FakeService) = service.seen.filter { it.call == "result" }.map { it.fields["touch"] }

    @Test
    fun `a finger that stays on the bar when the move comes - no touch, and the service hears not_sent at once`() {
        val (c, _, service) = client({ i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else rows[i].answer) }, user("Plan", go = true) { fingers.down() }) // a second finger, or a thumb that rests on the bar
        service.use { c.run() }
        assertEquals(0, touches())
        assertFalse("the bar stays, with Stop", "away" in log)
        assertEquals(listOf("session/start", "plan", "ticket", "confirm", "result", "session/stop"), service.calls)
        assertEquals(listOf("not_sent"), told(service))
        assertEquals("W1 | ${Moves.FINGER} [not_sent]", last!!.status)
    }

    @Test
    fun `the tap on Go that is not lifted yet delays the move, and then it is played`() {
        val same = recorded("preview").last { it.call == "result" }.answer
        val (c, _, service) = client({ i, r -> Act.Answer(200, if (r.call == "result") same else if (r.call == "session/stop") "{}" else rows[if (r.call == "plan") 1 else i].answer) }, user("Plan", go = true) {
            fingers.down()
            fingers.up() // the click comes with the UP
        })
        service.use { c.run() }
        assertEquals(1, touches())
        assertEquals(listOf("sent"), told(service))
        assertTrue(lines.toString(), "move: waited ${Fingers.QUIET_MS - 100} ms for the fingers" in lines) // the picture took 100 ms
    }

    @Test
    fun `a real finger during a move in auto - the service hears uncertain, auto stops although the service would go on, and the bar is brown with the reason`() {
        assertTrue(auto[6].answer, "\"may_continue\": true" in auto[6].answer && "\"wave\": \"same\"" in auto[6].answer)
        onPlay = { fingers.outside(FINGER) } // the bar is away then: the window outside the screen tells it
        val (c, _, service) = client({ i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else auto[i].answer) }, user("Auto", go = false))
        service.use { c.run() }
        assertEquals(listOf("session/start", "session/wave", "plan", "ticket", "confirm", "result", "result", "session/stop"), service.calls)
        assertEquals(listOf("uncertain", "uncertain"), told(service))
        assertEquals(1, touches())
        assertEquals(listOf(Tone.LOOK, "W1 | Look at the game: the touch is not sure (touch: touched)"), listOf(last!!.tone, last!!.status))
        assertEquals(listOf("Plan", "Auto", "Next wave"), alive(last!!))
        assertTrue(lines.toString(), lines.any { it.startsWith("move: uncertain (touched)") })
    }

    @Test
    fun `the reason of a touch that was not sure is on the bar until the next step, and not on a later refusal`() {
        val unsure = recorded("uncertain") // start, plan, ticket, confirm, result (again), result (same)
        val refused = """{"refused":{"code":"unknown_rune","text":"ABORT=unknown-or-special at 3,2","cells":["3,2"],"again":"look"},"auto":null}"""
        onPlay = { fingers.outside(FINGER) }
        val brown = ArrayList<String>()
        var step = 0
        val (c, _, service) = client({ i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else if (i >= 6) refused else unsure[i].answer) }) { bar, _ ->
            when {
                step == 0 && bar.status == "Wave 1" -> key(bar, "Plan").also { step = 1 }
                step == 1 && bar.keys[1].tap is Tap.Go -> key(bar, "Go").also { step = 2 }
                step >= 2 && bar.tone == Tone.LOOK -> {
                    brown += bar.status
                    if (step++ == 2) assertTrue(key(bar, "Plan")) else close()
                }
                step >= 2 && bar.keys.any { it.tap != null && it.label != "Stop" } -> close()
            }
        }
        service.use { c.run() }
        assertEquals(listOf("W1 | Look at the game: the touch is not sure (touch: touched)", "W1 | Look at the game. A rune is not known. Look at the red cells."), brown)
        assertEquals(1, touches())
    }

    @Test
    fun `a move of the helper that was late - uncertain by its name, and auto stops`() {
        open = {
            Hand(hand.frames, object : TouchPlayer {
                override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
                    log += "UP"
                    return Played.Uncertain("late: the touch took 1200.000 ms for a list of 1136 ms (the limit is 40 ms more). The whole list was played, and the finger is up")
                }
            }, hand.close)
        }
        val (c, _, service) = client({ i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else auto[i].answer) }, user("Auto", go = false))
        service.use { c.run() }
        assertEquals(listOf("uncertain", "uncertain"), told(service))
        assertEquals(listOf(1, 1), listOf(touches(), service.calls.count { it == "plan" }))
        assertEquals(listOf(Tone.LOOK, "W1 | Look at the game: the touch is not sure (touch: late)"), listOf(last!!.tone, last!!.status))
    }

    @Test
    fun `auto without a doubt goes on - the same service, the same user, no finger`() {
        val (c, _, service) = client({ i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else auto[i].answer) }, user("Auto", go = false))
        service.use { c.run() }
        assertEquals(2, touches())
        assertEquals(listOf("sent", "sent", "sent", "sent"), told(service))
        assertEquals("the windows go and come for each move", listOf(2, 2), listOf(log.count { it == "away" }, log.indices.count { log[it] == "UP" && log[it - 1] == "away" && log[it + 1] == "unhide" }))
        assertEquals("the short text of the answer (`auto.phone`), not a text of the app", "W1 | The wave changed. Read the enemy, then tap Next wave.", last!!.status)
    }

    @Test
    fun `NO TOUCH - plan, ticket, picture and confirm as always, then not_sent - the helper never plays, and the bar says NO TOUCH in each line`() {
        noTouch = true
        val (c, _, service) = client({ i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else rows[i].answer) }, user("Plan", go = true))
        service.use { c.run() }
        assertEquals("the helper was asked to play", 0, touches())
        assertFalse("away" in log)
        assertEquals(listOf("session/start", "plan", "ticket", "confirm", "result", "session/stop"), service.calls)
        assertEquals(listOf("not_sent"), told(service))
        assertTrue(said.toString(), said.size >= 6 && said.all { it.startsWith("NO TOUCH | ") })
        assertEquals("NO TOUCH | W1 | ${Moves.NO_TOUCH} [not_sent]", last!!.status)
        assertEquals("the pictures are those of a real turn", 2, log.count { it == "capture" })
    }

    @Test
    fun `NO TOUCH in auto - the first turn ends auto`() {
        noTouch = true
        val no = rows.last { it.call == "result" }.answer
        val (c, _, service) = client({ i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else if (r.call == "result") no else auto[i].answer) }, user("Auto", go = false))
        service.use { c.run() }
        assertEquals(0, touches())
        assertEquals(listOf("session/start", "session/wave", "plan", "ticket", "confirm", "result", "session/stop"), service.calls)
        assertEquals(listOf("not_sent"), told(service))
        assertEquals(listOf("Plan", "Auto", "Next wave"), alive(last!!))
    }

    @Test
    fun `Enemy read on the bar - Auto is refused, the user says no rule, Auto plays the wave, and the next wave asks again`() {
        val rows = recorded("enemy_read")
        val taps = ArrayList<String>()
        val asked = ArrayList<Bar>()
        val (c, _, service) = client({ i, r -> Act.Answer(200, rows[i].answer).also { check(rows[i].call == r.call) { "call $i: ${r.call}" } } }) { bar, _ ->
            fun tap(label: String) { // no assertion here: the machine would go on after it and wait for a tap that never comes
                taps += label
                if (!(if (label == "Enemy read") tap(bar.enemy!!.tap!!) else key(bar, label))) close().also { taps += "this tap did not count" }
            }
            val alive = alive(bar)
            when {
                taps.size > 10 -> close() // the app does another thing: the test must not go on for ever
                "No rule" in alive -> {
                    asked += bar
                    tap("No rule")
                }
                "Yes" in alive -> tap("Yes")
                bar.enemy != null -> if (bar.status.startsWith("W1")) tap("Enemy read") else close().also { last = bar }
                "Next wave" in alive && "Auto" !in alive -> tap("Next wave")
                "Auto" in alive -> tap("Auto")
                alive.any { it != "Stop" } && bar.status != "Not connected" -> close().also { taps += "not expected: ${bar.status}" } // the overlay starts by itself
            }
        }
        service.use { c.run() }
        assertEquals(listOf("Auto", "Enemy read", "No rule", "Auto", "Next wave", "Yes", "Auto"), taps)
        assertEquals(rows.map { it.call }, service.calls)
        assertEquals("the read says preview: it starts nothing", listOf("auto-wave" to null, "preview" to "unknown", "auto-wave" to "unknown", "preview" to null, "auto-wave" to null), service.seen.filter { it.call == "session/wave" }.map { it.fields["mode"] to it.fields["icon_read"] })
        assertEquals(1, touches())
        val question = asked.single()
        assertEquals(listOf(Tone.LOOK, "W1 | Look at the game. No rule: I read the enemy text, and it has no rule for this wave (the PC cannot name the icon)"), listOf(question.tone, question.status))
        assertNull("the place of the key that asked is dead in the question", question.enemy)
        assertEquals(listOf("W2 | Look at the game. The PC cannot name the enemy icon. Read the enemy text. Then tap Enemy read.", "Enemy read"), listOf(last!!.status, last!!.enemy!!.label))
        assertTrue("the wave changed: the bar said that the word about the enemy is gone", "W1 | ${Presenter.UNREAD} The wave changed. Read the enemy, then tap Next wave." in said)
        assertTrue(said.toString(), "Wave 1. Enemy read: no rule" in said)
    }

    @Test
    fun `Stop at rest - alive on the bar only while the user has a no rule, one tap takes it away, and nothing goes to the helper, the display of a move or the PC`() {
        // Review 137, M1, through the whole app: the bar, `Client.tap` (which tells the helpers of a Stop that counts), the helper and the service
        val rows = recorded("enemy_read") // start, the step of Auto, a plan that is refused with the question about the icon, the step with the answer of the user
        val taps = ArrayList<String>()
        var rest: Bar? = null
        var mark = 0 // the size of the log at the tap on Stop
        var between: List<String>? = null
        var phone = 0
        var second: List<Boolean>? = null
        val (c, _, service) = client({ i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else rows[i].answer) }) { bar, _ ->
            fun tap(label: String) { // no assertion here: the machine would go on after it and wait for a tap that never comes
                taps += label
                if (!(if (label == "Enemy read") tap(bar.enemy!!.tap!!) else key(bar, label))) close().also { taps += "this tap did not count" }
            }
            when {
                taps.size > 5 -> close() // the app does another thing: the test must not go on for ever
                taps.lastOrNull() == "Stop" -> {
                    last = bar
                    between = log.toList().drop(mark)
                    second = listOf(key(bar, "Stop"), tap(Tap.Stop)) // the key of the bar, and the tap itself past the bar
                    close()
                }
                "No rule" in alive(bar) -> tap("No rule")
                bar.status == "Wave 1. Enemy read: no rule" -> {
                    rest = bar
                    mark = log.size
                    phone = lines.size
                    tap("Stop")
                }
                bar.enemy != null -> tap("Enemy read")
                bar.status == "Wave 1" -> {
                    taps += "Stop without a word: ${key(bar, "Stop") || tap(Tap.Stop)}"
                    tap("Auto")
                }
                alive(bar).any { it != "Stop" } && bar.status != "Not connected" -> close().also { taps += "not expected: ${bar.status}" } // the app rests in a view that this user does not know: no wait for the time limit
            }
        }
        service.use { c.run() }
        assertEquals(listOf("Stop without a word: false", "Auto", "Enemy read", "No rule", "Stop"), taps)
        assertEquals("the key is alive while the word is stored", listOf("Plan", "Auto", "Next wave", "Stop"), alive(rest!!))
        assertEquals("the bar says that it stopped and that the word is gone, and nothing else came between: no hide, no capture, no window away, no touch", listOf("W1 | ${Presenter.UNREAD} Stopped"), between)
        assertEquals(listOf(Tone.NORMAL, listOf("Plan", "Auto", "Next wave")), listOf(last!!.tone, alive(last!!)))
        assertEquals("a second tap does nothing", listOf(false, false), second)
        assertEquals("nothing for the PC: the last call before the end is the answer of the user", listOf("session/start", "session/wave", "plan", "session/wave", "session/stop"), service.calls)
        assertEquals("the helper took the one picture of the plan, and no touch", listOf(1, 0), listOf(log.count { it == "capture" }, touches()))
        assertEquals("the log of the phone has the phase of the new view, and no line of a move or a picture", listOf("IDLE wave 1  "), lines.toList().drop(phone).filter { !it.startsWith("CLOSED") })
    }

    @Test
    fun `a user who does nothing - after the Start of the overlay nothing begins by itself`() {
        val idle = CountDownLatch(1)
        val (c, _, service) = client({ i, _ -> Act.Answer(200, if (i == 0) rows[0].answer else "{}") }) { bar, _ -> if (bar.status == "Wave 1") idle.countDown() }
        service.use {
            val worker = thread { c.run() }
            idle.await()
            while (worker.state != Thread.State.WAITING) Thread.yield() // it waits for a tap
            c.close()
            worker.join()
        }
        assertEquals(listOf("session/start", "session/stop"), service.calls)
        assertEquals(listOf("Not connected", "Starting. Allow root when the phone asks", "Wave 1"), said)
    }

    @Test
    fun `a display that does not follow gives no picture and no touch`() {
        lateinit var display: Display
        val (c, windows, service) = client({ i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else rows[i].answer) }) { bar, _ ->
            if (bar.status == "Wave 1") key(bar, "Plan")
            if (bar.keys[1].tap is Tap.Go) {
                key(bar, "Go")
                display.closed = true // from now on no change is seen
                thread { while (!tap(Tap.End)) Thread.yield() }
            }
        }
        display = windows
        service.use { c.run() }
        assertEquals(1, log.count { it == "capture" })
        assertFalse("UP" in log)
    }

    @Test
    fun `a refusal with cells draws them, and the next step takes them away`() {
        var red: Drawing? = null
        val refused = """{"refused":{"code":"unknown_rune","text":"ABORT=unknown-or-special at 3,2","cells":["3,2"],"again":"look"},"auto":null}"""
        val (c, _, service) = client({ i, r -> Act.Answer(200, if (r.call == "plan") refused else if (i == 0) rows[0].answer else "{}") }) { bar, drawing ->
            if (bar.status == "Wave 1") key(bar, "Plan")
            if (drawing != null) {
                red = drawing
                assertEquals("W1 | Look at the game. A rune is not known. Look at the red cells.", bar.status)
                close()
            }
        }
        service.use { c.run() }
        assertEquals(listOf(Cell(3, 2)), red!!.red)
        assertNull(red!!.route.firstOrNull())
    }

    private companion object {
        const val FINGER = 4 // the device number of a touch screen
    }
}
