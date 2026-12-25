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

    private fun picture(lamp: Boolean = false, format: Format? = Format.RECORDER, mark: Lamp.Mark = Lamp.BAR): Frame {
        val bytes = ByteArray(540 * 1170 * 3) { 40 }
        if (lamp) for (y in mark.y until mark.y + Lamp.SIZE) for (x in mark.x until mark.x + Lamp.SIZE) for (i in 0..2) bytes[(y / 2 * 540 + x / 2) * 3 + i] = if (i == 1) 3 else -4
        return Frame(bytes, 1, device, format)
    }

    /** A frame with these colours at the eight points of the two squares (the four of the bar, then the four of the handle), and grey everywhere else. */
    private fun withPoints(levels: List<Int>): Frame {
        val bytes = ByteArray(540 * 1170 * 3) { 40 }
        (Lamp.points(Lamp.BAR) + Lamp.points(Lamp.HANDLE)).forEachIndexed { n, (x, y) -> for (i in 0..2) bytes[(y * 540 + x) * 3 + i] = levels[n * 3 + i].toByte() }
        return Frame(bytes, 1, device, Format.RECORDER)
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

    // ---- work order 150: the handle of a folded bar

    @Test
    fun `a picture with the handle of a folded bar on it is refused too - its own square, at its own place`() {
        val handle = picture(lamp = true, mark = Lamp.HANDLE)
        assertEquals("the handle of the bar is still on it", assertThrows(IOException::class.java) { hidden(Fake(), source { handle }).capture() }.message)
        assertEquals("the bar is still on it", assertThrows(IOException::class.java) { hidden(Fake(), source { picture(lamp = true) }).capture() }.message)
        assertEquals("the windows come back after a picture that is thrown away", listOf("hide", "capture", "unhide", "hide", "capture", "unhide"), log)
        // each square is seen for itself: the handle is not the bar
        assertEquals(listOf(true, false, false, true), listOf(Lamp.isOn(handle, Lamp.HANDLE), Lamp.isOn(handle), Lamp.isOn(picture(lamp = true), Lamp.HANDLE), Lamp.isOn(picture(lamp = true))))
        assertFalse(Lamp.isOn(picture(), Lamp.HANDLE))
        assertFalse(Lamp.isOn(picture(lamp = true, format = null, mark = Lamp.HANDLE), Lamp.HANDLE))
        assertFalse(Lamp.isOn(Frame(ByteArray(8), 1, device, Format.RECORDER), Lamp.HANDLE))
        for ((x, y) in Lamp.points(Lamp.HANDLE)) { // each of the four points must have the colour: one other point is a thing of the game
            val one = picture(lamp = true, mark = Lamp.HANDLE).also { it.bytes[(y * 540 + x) * 3 + 1] = 100 }
            assertFalse("$x,$y", Lamp.isOn(one, Lamp.HANDLE))
        }
        // the square is inside the window of the handle, and each point that the check reads is inside the square
        val mark = Lamp.HANDLE
        assertTrue(mark.x >= Handle.LEFT && mark.y >= Handle.TOP && mark.x + Lamp.SIZE <= Handle.LEFT + Handle.WIDTH && mark.y + Lamp.SIZE <= Handle.TOP + Handle.HEIGHT)
        for (m in listOf(Lamp.BAR, Lamp.HANDLE)) for ((x, y) in Lamp.points(m)) assertTrue("$x,$y", 2 * x in m.x + 2 until m.x + Lamp.SIZE - 2 && 2 * y in m.y + 2 until m.y + Lamp.SIZE - 2)
        assertEquals("the points of the fixture `lamp/points.txt`", listOf(7 to 1079, 13 to 1079, 7 to 1085, 13 to 1085, 92 to 7, 98 to 7, 92 to 13, 98 to 13), Lamp.points(Lamp.BAR) + Lamp.points(Lamp.HANDLE))
    }

    @Test
    fun `the recorded frames of the game - no square of the app on any of them, and the square of the bar on each recorded picture that shows the bar`() {
        // The values of the eight points in each recorded raw frame (3,012 frames, 20 distinct sets): the real check must accept each of them, with the old square and with the new one.
        val rows = javaClass.getResource("/lamp/points.txt")!!.readText().lines().filter { it.isNotBlank() && !it.startsWith("#") }.map { line -> line.trim().split(' ').map { it.toInt() } }
        assertEquals(20, rows.size)
        for (row in rows) {
            assertEquals(24, row.size)
            val frame = withPoints(row)
            assertFalse("$row", Lamp.isOn(frame) || Lamp.isOn(frame, Lamp.HANDLE))
            hidden(Fake(), source { frame }).capture() // the whole guard takes it
        }
        // How far the recorded points of the handle square are from the colour of the lamp: the nearest one is 158 levels away in its worst channel, and the rule wants all three inside 60.
        val nearest = rows.minOf { row -> row.drop(12).chunked(3).minOf { (r, g, b) -> maxOf(255 - r, g, 255 - b) } }
        assertEquals(158, nearest)
        // Each of the 87 recorded pictures of 2026-12-25 that show the bar (screen captures, 1080x2340) has exactly 255,0,255 at the four points of its square; the 187 others do not.
        // No picture of the handle exists yet: the first one comes from the phone session (android/README.md).
        val bar = withPoints(List(4) { listOf(255, 0, 255) }.flatten() + rows[0].drop(12))
        assertTrue(Lamp.isOn(bar))
        assertEquals("the bar is still on it", assertThrows(IOException::class.java) { hidden(Fake(), source { bar }).capture() }.message)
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
    fun `a helper that has gone - its text names no key that the screen does not have, and the next picture starts a new helper`() {
        // Work order 150, point 4. `RootHelper` ends its text with "Tap Start". The bar has no key Start in a session (it says Plan), and the test screen has none at all.
        val gone = "The root helper is gone (it has ended). Tap Start"
        val source = generateSequence(java.io.File("").absoluteFile) { it.parentFile }.map { java.io.File(it, "android/app/src/main/kotlin/dev/autospinner/client/root/RootHelper.kt") }.first { it.isFile }.readText()
        assertTrue("the text of the root helper still ends with these words", "). ${Helpers.START}\")" in source)
        assertEquals("The root helper is gone (it has ended). Tap again: the app starts a new helper", Helpers.said(gone))
        for (other in listOf("No root: denied", "late: 9 ms. The whole list was played, and the finger is up", "Tap Start first", "")) assertEquals(other, Helpers.said(other))
        val dead = ArrayList<Boolean>() // one for each helper that was opened
        val helpers = Helpers {
            val n = dead.size
            dead += false
            Hand(object : FrameSource {
                override fun capture() = if (dead[n]) throw IOException(gone) else picture()
                override fun device() = if (dead[n]) throw IOException(gone) else device
            }, object : TouchPlayer {
                override fun play(events: List<TouchEvent>, downBeforeMs: Long) = if (dead[n]) Played.NotSent(gone) else Played.Uncertain(gone)
            }) {}
        }
        helpers.capture()
        dead[0] = true
        assertEquals("the picture of this turn fails, with the true words", Helpers.said(gone), assertThrows(IOException::class.java) { helpers.capture() }.message)
        assertEquals("the finger never starts a helper", Helpers.said(gone), (helpers.play(emptyList(), 0) as Played.NotSent).why)
        assertEquals(1, dead.size)
        helpers.capture() // "tap again": the next picture starts a new helper
        assertEquals(2, dead.size)
        assertEquals("a touch that is not sure has the same words", Helpers.said(gone), (helpers.play(emptyList(), 0) as Played.Uncertain).why)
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
