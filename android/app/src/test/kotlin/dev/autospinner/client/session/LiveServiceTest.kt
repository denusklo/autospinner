package dev.autospinner.client.session

import dev.autospinner.client.net.Bridge
import dev.autospinner.client.net.Device
import dev.autospinner.client.net.Format
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.Server
import dev.autospinner.client.net.Settings
import dev.autospinner.client.net.TouchEvent
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File

/**
 * The client and the state machine against the REAL service, with whole pictures and a real clock. It skips without the variable BRIDGE_LIVE. By hand:
 * start `record_answers.py --live DIR` (../../../../../record), wait for `live`, then run this test with BRIDGE_LIVE=DIR.
 */
class LiveServiceTest {
    @Test
    fun `an auto wave of two moves until the wave changes`() {
        val dir = System.getenv("BRIDGE_LIVE")
        assumeTrue("BRIDGE_LIVE is not set", dir != null)
        val (port, token) = File(dir, "service.txt").readLines()
        val pictures = listOf("before", "after", "wave2").map { File(dir, "$it.raw").readBytes() }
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
                val bytes = pictures[plays].clone()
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
            when (v.phase) {
                Phase.OFF -> turns.tap(if (views.size == 1) Tap.Start(Settings()) else Tap.End)
                Phase.IDLE -> turns.tap(if (v.code == null && plays == 0) Tap.Plan else Tap.End)
                Phase.READY -> turns.tap(if (plays == 0) Tap.Auto(v.plan!!.enemyIcon) else Tap.End)
                Phase.ASKING -> turns.tap(Tap.Yes)
                Phase.CHANGED, Phase.UNSURE -> turns.tap(Tap.End)
                else -> Unit
            }
        }
        turns.run()
        assertEquals(2, plays)
        assertEquals(Phase.CHANGED, views[views.size - 2].phase)
        assertTrue(views.none { it.code != null })
    }
}
