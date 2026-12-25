package dev.autospinner.client.ui

import dev.autospinner.client.net.Device
import dev.autospinner.client.net.Format
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.root.Me
import dev.autospinner.client.root.RootHelper
import dev.autospinner.client.root.Timing
import dev.autospinner.client.session.FrameSource
import dev.autospinner.client.session.Played
import dev.autospinner.client.session.Rig
import dev.autospinner.client.session.TouchPlayer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.IOException

class HiddenFramesTest {
    private val log = ArrayList<String>()
    private val device = Device(true, true, "1080x2340")

    private inner class Fake(private val hides: Boolean = true) : Windows {
        override fun show(bar: Bar, drawing: Drawing?) = Unit
        override fun hide() {
            log += "hide"
            if (!hides) throw IllegalStateException("no")
        }

        override fun unhide() {
            log += "unhide"
        }

        override fun away() {
            log += "away"
        }
    }

    private fun source(give: () -> Frame) = object : FrameSource {
        override fun capture(): Frame {
            log += "capture"
            return give()
        }

        override fun device() = device
    }

    private fun hidden(windows: Windows, source: FrameSource) = HiddenFrames(windows, source, Rig.FakeClock()) {}

    private fun picture(lamp: Boolean = false, format: Format? = Format.RECORDER): Frame {
        val bytes = ByteArray(540 * 1170 * 3) { 40 }
        if (lamp) for (y in Lamp.Y until Lamp.Y + Lamp.SIZE) for (x in Lamp.X until Lamp.X + Lamp.SIZE) for (i in 0..2) bytes[(y / 2 * 540 + x / 2) * 3 + i] = if (i == 1) 3 else -4
        return Frame(bytes, 1, device, format)
    }

    @Test
    fun `hide, capture, show again - in this order, also when the capture fails`() {
        val good = picture()
        assertSame(good, hidden(Fake(), source { good }).capture())
        assertEquals(listOf("hide", "capture", "unhide"), log)
        log.clear()
        assertThrows(IOException::class.java) { hidden(Fake(), source { throw IOException("x") }).capture() }
        assertEquals(listOf("hide", "capture", "unhide"), log)
    }

    @Test
    fun `windows that do not go give no picture`() {
        assertThrows(IllegalStateException::class.java) { hidden(Fake(hides = false), source { picture() }).capture() }
        assertEquals(listOf("hide", "unhide"), log)
    }

    @Test
    fun `a picture with the bar on it is refused, whatever the display said`() {
        assertThrows(IOException::class.java) { hidden(Fake(), source { picture(lamp = true) }).capture() }
        assertFalse(Lamp.isOn(picture()))
        assertFalse(Lamp.isOn(Frame(ByteArray(8), 1, device, Format.RECORDER)))
        assertFalse(Lamp.isOn(picture(lamp = true, format = null)))
        val one = picture(lamp = true).also { it.bytes[((Lamp.Y + 6) / 2 * 540 + (Lamp.X + 6) / 2) * 3 + 1] = 100 } // one other point: a coloured thing of the game
        assertFalse(Lamp.isOn(one))
    }

    // ---- the helper process

    private inner class Helper(val name: String, var dead: Boolean = false, var played: Played = Played.Sent(1, 2)) {
        val hand = Hand(object : FrameSource {
            override fun capture() = if (dead) throw IOException("$name is gone") else picture().also { log += "capture $name" }
            override fun device() = if (dead) throw IOException("$name is gone") else device.also { log += "device $name" }
        }, object : TouchPlayer {
            override fun play(events: List<TouchEvent>, downBeforeMs: Long) = played.also { log += "play $name" }
        }) { log += "close $name" }
    }

    @Test
    fun `one helper serves the session, and a dead one is replaced only by the next call after its failure`() {
        val all = listOf(Helper("a"), Helper("b"))
        var next = 0
        val helpers = Helpers { all[next++].also { log += "open ${it.name}" }.hand }
        assertTrue("no finger without a helper", helpers.play(emptyList(), 0) is Played.NotSent)
        helpers.renew()
        helpers.capture()
        helpers.renew() // Start again: it lives
        helpers.capture()
        assertEquals(listOf("open a", "capture a", "device a", "capture a"), log)
        log.clear()
        all[0].dead = true
        assertThrows(IOException::class.java) { helpers.capture() }
        assertEquals("this call fails: it is in the middle of a turn", emptyList<String>(), log)
        helpers.capture()
        assertEquals(listOf("close a", "open b", "capture b"), log)
        log.clear()
        all[1].played = Played.Uncertain("x")
        helpers.play(emptyList(), 0)
        helpers.capture()
        assertEquals("after a doubt it is examined", listOf("play b", "device b", "capture b"), log)
        helpers.close()
        assertEquals("close b", log.last())
    }

    @Test
    fun `no root - the text of the helper comes to the user, and the next try asks again`() {
        var tries = 0
        val helpers = Helpers { tries++; throw IOException("No root: denied") }
        repeat(2) { assertEquals("No root: denied", assertThrows(IOException::class.java) { helpers.renew() }.message) }
        assertEquals(2, tries)
        assertTrue(helpers.play(emptyList(), 0) is Played.NotSent)
    }

    @Test
    fun `the times of the last touch come from the helper of the session, and a hand that does not measure has none`() {
        val times = Timing(1, 2, 3, 4, 5, 6, 7, 8)
        val a = Helper("a")
        val helpers = Helpers { a.hand }
        assertNull("no helper, no times", helpers.lastTiming)
        helpers.renew()
        assertNull(helpers.lastTiming)
        a.hand.timing = { times }
        assertEquals(times, helpers.lastTiming)
        helpers.close()
        assertNull("the helper has gone, and its numbers with it", helpers.lastTiming)
        assertNull("a stand-in is not the root helper", HelperFactory.open("/apk", Stand::class.java.name).timing())
    }

    // ---- the root helper by its name

    /** The form of RootHelper of work order 124: `start(apk, limits = ..., launch = ...)` in the companion object. */
    class Stand private constructor(val apk: String, val launch: String) : FrameSource, TouchPlayer, AutoCloseable {
        var closed = false
        override fun capture() = throw IOException()
        override fun device() = Device(true, true, apk + launch)
        override fun play(events: List<TouchEvent>, downBeforeMs: Long) = Played.NotSent("x")
        override fun close() {
            closed = true
        }

        class Limits(val start: Long = 3)
        companion object {
            var last: Stand? = null
            fun start(apk: String, limits: Limits = Limits(), launch: (String) -> String = { "$it ${limits.start}" }): Stand = if (apk == "/no") throw IOException("No root") else Stand(apk, launch("!")).also { last = it }
        }
    }

    @Test
    fun `the factory finds the helper by its name and takes its defaults`() {
        val hand = HelperFactory.open("/apk", Stand::class.java.name)
        assertEquals("/apk! 3", hand.frames.device().display)
        assertTrue(hand.player.play(emptyList(), 0) is Played.NotSent)
        hand.close()
        assertTrue(Stand.last!!.closed)
        assertEquals("No root", assertThrows(IOException::class.java) { HelperFactory.open("/no", Stand::class.java.name) }.message)
        assertEquals("This APK has no root helper", assertThrows(IllegalStateException::class.java) { HelperFactory.open("/apk", "dev.autospinner.client.root.Nobody") }.message)
        assertEquals("dev.autospinner.client.root.RootHelper", HelperFactory.NAME)
    }

    @Test
    fun `the factory reaches the start of the real root helper with all defaults`() {
        // On the JVM `start` ends where it asks Android for the user ID of the app (the default of `me`), before it runs `su`.
        val e = assertThrows(RuntimeException::class.java) { HelperFactory.open("/apk") }
        assertTrue("$e", e.stackTrace.any { it.className == RootHelper::class.java.name + "\$Companion" && it.methodName == "start" })
        assertTrue("$e", e.stackTrace.any { it.className == Me::class.java.name + "\$Companion" && it.methodName == "here" })
        assertEquals(Timing.LATE, Moves.LATE)
    }
}
