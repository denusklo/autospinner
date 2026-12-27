package dev.autospinner.client.session

import dev.autospinner.client.net.Bridge
import dev.autospinner.client.net.Device
import dev.autospinner.client.net.Fields
import dev.autospinner.client.net.Format
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.Json
import dev.autospinner.client.net.Server
import dev.autospinner.client.net.Settings
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.net.WaveStep
import dev.autospinner.client.ui.Form
import dev.autospinner.client.ui.Presenter
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File

/**
 * The client and the state machine against the REAL service, with whole pictures and a real clock. It skips without the variable BRIDGE_LIVE. By hand:
 * start `record_answers.py --live DIR` (../../../../../record), wait for `live`, then run this test with BRIDGE_LIVE=DIR.
 */
class LiveServiceTest {
    private class Run(val views: List<View>, val plays: Int) {
        /** The last view that waited for the user. */
        val last get() = views[views.size - 2]
    }

    /** One run of the machine. [pictures]: the screen before the first move, after it, and so on. [user] answers each view that waits for the user; null ends the run. */
    private fun live(pictures: List<String>, user: (View, Int) -> Tap?): Run {
        val dir = System.getenv("BRIDGE_LIVE")
        assumeTrue("BRIDGE_LIVE is not set", dir != null)
        assumeTrue("BRIDGE_LIVE has the recorded moves of a run folder, not the made-up pictures", File(dir, "before.raw").isFile)
        val (port, token) = File(dir, "service.txt").readLines()
        val screens = pictures.map { File(dir, "$it.raw").readBytes() }
        val clock = Real
        var captures = 0
        var plays = 0
        val device = Device(true, true, "1080x2340")
        val frames = object : FrameSource {
            override fun capture(): Frame {
                val taken = clock.now()
                val bytes = screens[plays].clone()
                captures++
                bytes[0] = captures.toByte() // each capture has other bytes, as on a screen on which something moves. (Equal pixels with a newer time stamp are a new capture too, since order 176)
                bytes[1] = 77
                return Frame(bytes, taken, device, Format.RECORDER)
            }

            override fun device() = device
        }
        val player = object : TouchPlayer {
            override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
                val down = clock.now()
                if (down > downBeforeMs) return Played.NotSent("late")
                println("DOWN ${downBeforeMs - down} ms before the limit, ${events.size} events, ${events.last().ms} ms")
                clock.sleep(events.last().ms.toLong())
                plays++
                return Played.Sent(down, clock.now())
            }
        }
        val views = ArrayList<View>()
        lateinit var turns: Turns
        turns = Turns(Bridge(Server("127.0.0.1", port.toInt(), token)), frames, player, clock) { v ->
            views += v
            println("${v.phase} auto=${v.auto} wave=${v.wave} ${v.code ?: ""} ${v.text}")
            if (v.phase in Rig.WAITING) turns.tap((if (views.size == 1) Tap.Start(Settings()) else user(v, plays)) ?: Tap.End)
        }
        turns.run()
        return Run(views, plays)
    }

    private object Real : Clock {
        override fun now() = System.nanoTime() / 1_000_000
        override fun sleep(ms: Long) = Thread.sleep(ms)
    }

    /**
     * Work order 137: each recorded move of DIR/moves.txt (`record_answers.py --live DIR --recorded RUN MOVE...`: the real frames of a run folder, and the real service with its real clock, its real
     * search and its real text reader) as ONE auto-wave session of the app, with the keys of the bar only: Start, Auto, the question about the enemy icon, "No rule", Auto.
     * The screen is the recorded one. Before the first touch: the planning frame for each plan, and for each live picture the capture before the touch, then the planning frame again, and so on.
     * After the touch: the captures of the still screen after the move, one after the other. A capture that is used again gets another first pixel (a corner of the HUD that no reader uses), as in
     * bridge/auto_stops.py. (Before order 176 the service refused equal pixels with each time stamp. Since then a newer time stamp makes them a new capture.) The touch itself is not played: the finger waits the time of the list. A second GO ends the turn, and its touch is "not sent": no
     * recording shows what that path would do.
     * One row for each move goes to the output and to DIR/table.txt: how many live pictures the first turn took, where auto ended, with which code, and what the bar says there.
     */
    @Test
    fun `the recorded moves of a run folder - where each turn of auto ends, and with which text`() {
        val dir = System.getenv("BRIDGE_LIVE")
        assumeTrue("BRIDGE_LIVE is not set", dir != null)
        val list = File(dir, "moves.txt")
        assumeTrue("BRIDGE_LIVE has no recorded moves", list.isFile)
        val (port, token) = File(dir, "service.txt").readLines()
        val table = File(dir, "table.txt")
        for (move in list.readLines().filter(String::isNotBlank)) {
            val row = "$move | " + recorded(File(dir, move), Server("127.0.0.1", port.toInt(), token))
            println(row)
            table.appendText(row + "\n")
        }
    }

    private fun recorded(folder: File, server: Server): String {
        val fields = Fields.of(Json.parse(File(folder, "settings.json").readText()), "settings")
        val settings = Settings(team = fields.textOrNull("team"), flags = fields.fields("flags").all(), arena = fields.flagOrNull("arena") ?: false, speed = "fast")
        fun shots(kind: String) = List(fields.int(kind)) { File(folder, "$kind-$it.raw") }
        val before = shots("before")
        val after = shots("after")
        val uses = HashMap<File, Int>()
        val views = ArrayList<View>()
        val live = ArrayList<Int>() // for each turn: its live pictures
        var plays = 0
        var lives = 0
        var afters = 0
        var second = false
        val device = Device(true, true, "1080x2340")
        val frames = object : FrameSource {
            override fun capture(): Frame {
                val checking = views.last().phase == Phase.CHECKING
                val file = when {
                    plays > 0 -> after[afters++ % after.size]
                    checking -> listOf(before[1], before[0])[lives % 2] // the capture before the touch, then the planning frame again
                    else -> before[0]
                }
                if (checking) {
                    lives++
                    live[live.size - 1]++
                }
                val taken = Real.now()
                val bytes = file.readBytes()
                val used = uses.merge(file, 1, Int::plus)!! - 1
                bytes[0] = (bytes[0].toInt() xor used).toByte()
                return Frame(bytes, taken, device, Format.RECORDER)
            }

            override fun device() = device
        }
        val player = object : TouchPlayer {
            override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
                val down = Real.now()
                if (down > downBeforeMs) return Played.NotSent("late")
                if (plays > 0) {
                    second = true
                    return Played.NotSent("the recorded turn ends at its second GO")
                }
                Real.sleep(events.last().ms.toLong())
                plays++
                return Played.Sent(down, Real.now())
            }
        }
        var autos = 0
        var answered = false
        var end: View? = null
        val presenter = Presenter(Real)
        val bars = ArrayList<String>()
        lateinit var turns: Turns
        turns = Turns(Bridge(server), frames, player, Real) { v ->
            if (v.phase == Phase.CHECKING && views.lastOrNull()?.phase != Phase.CHECKING) live += 0
            views += v
            bars += presenter.bar(v, Form(noTouch = false)).status
            println("    ${v.phase} auto=${v.auto} ${v.code ?: ""} ${v.text}")
            if (v.phase in Rig.WAITING) {
                val tap = when {
                    views.size == 1 -> Tap.Start(settings)
                    v.phase == Phase.IDLE && v.code == null && autos == 0 -> Tap.Auto.also { autos = 1 }
                    v.phase == Phase.IDLE && v.code == "enemy_rule" && v.read != null && !answered -> Tap.Enemy
                    v.phase == Phase.ASKING && v.read != null && !answered -> Tap.Yes.also { answered = true }
                    v.phase == Phase.IDLE && v.code == null && answered && autos == 1 -> Tap.Auto.also { autos = 2 }
                    else -> null
                }
                if (tap == null && end == null) end = v
                turns.tap(tap ?: Tap.End)
            }
        }
        turns.run()
        val last = end!!
        val bar = bars[views.indexOf(last)]
        val where = if (second) "goes on: the second GO came" else "${last.phase} [${last.code ?: "-"}] ${last.text.take(160)}"
        return "live pictures ${live.joinToString("+")} | touches $plays | $where | bar: ${if (second) "-" else bar}"
    }

    @Test
    fun `an auto wave of two moves until the wave changes`() {
        val run = live(listOf("before", "after", "wave2")) { v, plays ->
            when (v.phase) {
                Phase.IDLE -> if (v.code != null || plays > 0) null else if (v.text == "Wave 1") Tap.Plan else Tap.Auto // after the answer: "Wave 1. Enemy read: no rule"
                Phase.READY -> if (plays == 0) Tap.Enemy else null
                Phase.ASKING -> Tap.Yes
                else -> null
            }
        }
        assertEquals(2, run.plays)
        assertEquals(Phase.CHANGED, run.last.phase)
        assertEquals("no refusal and no fault: the one code is the one of the stop at the wave change (`auto.code`)", listOf("wave_changed"), run.views.mapNotNull { it.code })
        assertEquals("The wave changed. Read the enemy, then tap Next wave.", run.last.said)
        assertTrue("another wave: the word about the enemy is gone", run.last.dropped)
    }

    /** Work order 132: the keys of the bar only, on a stage. The service of today refuses auto, hears the word of the user, plays the wave, and asks again in the next one. */
    @Test
    fun `Enemy read on a stage - refused, no rule, an auto wave of two moves, and the next wave asks again`() {
        val run = live(listOf("before", "after", "wave2")) { v, _ ->
            when (v.phase) {
                Phase.IDLE -> if (v.read == null) Tap.Auto else if (v.wave == 1) Tap.Enemy else null
                Phase.ASKING -> Tap.Yes
                Phase.CHANGED -> Tap.Wave(WaveStep(next = true))
                else -> null
            }
        }
        assertEquals(2, run.plays)
        assertEquals(listOf("enemy_rule", "wave_changed", "enemy_rule"), run.views.mapNotNull { it.code })
        assertEquals(1, run.views.count { it.text == "Wave 1. Enemy read: no rule" })
        assertEquals(listOf(Phase.IDLE, 2, "unknown"), listOf(run.last.phase, run.last.wave, run.last.read?.iconRead))
    }

    /** Issue #134: the key Strategy against the service of today, with its own list. A rule, a path with it, a move after which the HP bar ended, and the path for which the rule is to check. */
    @Test
    fun `the rules of a wave - Strategy, a value, Use, a move after which the HP bar ended, and the path says that the rule is to check`() {
        var line = "plain"
        val run = live(listOf("before", "ended")) { v, plays ->
            when (v.phase) {
                Phase.IDLE -> if (v.rules?.line == "plain") Tap.Rules else Tap.Plan
                Phase.RULES -> if (v.panel!!.empty) v.panel!!.options.wave.first().let { Tap.Mark(it.id, it.choices.first().value) } else Tap.Use(v.panel!!.flags())
                Phase.READY -> if (plays == 0) Tap.Go(v.plan!!.id).also { line = v.rules!!.line } else null
                Phase.UNSURE -> Tap.Plan
                Phase.ASKING -> Tap.Yes
                else -> null
            }
        }
        assertEquals(1, run.plays)
        assertTrue(line, line != "plain")
        assertEquals(listOf(Phase.READY, line, true), listOf(run.last.phase, run.last.rules!!.line, run.last.rules!!.open))
        assertTrue(run.last.text, "Check it: tap Strategy" in run.last.text)
        assertTrue("the long sentence of the service is not on the bar", run.last.plan!!.warnings.any { "to check (" in it } && "to check (" !in run.last.text)
    }

    @Test
    fun `Enemy read in the arena - a new picture goes with the read, and then there is a path`() {
        val run = live(listOf("arena")) { v, _ ->
            when (v.phase) {
                Phase.IDLE -> if (v.read == null) Tap.Plan else Tap.Enemy
                Phase.ASKING -> Tap.Yes
                else -> null
            }
        }
        assertEquals(listOf("read_defender"), run.views.mapNotNull { it.code })
        assertEquals(Phase.READY, run.last.phase)
        assertNotNull(run.last.path)
    }
}
