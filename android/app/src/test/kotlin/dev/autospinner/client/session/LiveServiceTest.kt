package dev.autospinner.client.session

import dev.autospinner.client.net.Bridge
import dev.autospinner.client.net.Device
import dev.autospinner.client.net.Format
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.Server
import dev.autospinner.client.net.Settings
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.net.WaveStep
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
        val (port, token) = File(dir, "service.txt").readLines()
        val screens = pictures.map { File(dir, "$it.raw").readBytes() }
        val clock = object : Clock {
            override fun now() = System.nanoTime() / 1_000_000
            override fun sleep(ms: Long) = Thread.sleep(ms)
        }
        var captures = 0
        var plays = 0
        val device = Device(true, true, "1080x2340")
        val frames = object : FrameSource {
            override fun capture(): Frame {
                val taken = clock.now()
                val bytes = screens[plays].clone()
                captures++
                bytes[0] = captures.toByte() // two captures are never the same bytes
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
        assertTrue(run.views.none { it.code != null })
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
        assertEquals(listOf("enemy_rule", "enemy_rule"), run.views.mapNotNull { it.code })
        assertEquals(1, run.views.count { it.text == "Wave 1. Enemy read: no rule" })
        assertEquals(listOf(Phase.IDLE, 2, "unknown"), listOf(run.last.phase, run.last.wave, run.last.read?.iconRead))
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
