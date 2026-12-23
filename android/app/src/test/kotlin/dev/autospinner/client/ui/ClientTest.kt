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
            log += bar.status + (if (drawing != null) " +path" else "")
            user(bar, drawing)
        }

        override fun hide() {
            if (closed) throw IllegalStateException("closed")
            log += "hide"
        }

        override fun unhide() {
            log += "unhide"
        }
    }

    private fun client(act: (Int, Request) -> Act, user: Client.(Bar, Drawing?) -> Unit): Triple<Client, Display, FakeService> {
        lateinit var c: Client
        val display = Display { bar, drawing -> c.user(bar, drawing) }
        val service = FakeService(act = act)
        c = Client(service.bridge(), Form("127.0.0.1", "1", "x".repeat(24)), display, Helpers { open() }, clock) { lines += it }
        return Triple(c, display, service)
    }

    private val rows = recorded("not_sent") // start, plan, ticket, confirm, result
    private fun Client.key(bar: Bar, label: String) = bar.keys.single { it.label == label }.tap.let { it != null && tap(it) }

    @Test
    fun `one overlay from start to end - Start by itself, each picture between hide and show, no window above the board at the touch`() {
        var ready = 0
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
        assertEquals("MOVING: hands off", all[all.indexOf("UP") - 1])
        assertTrue(all.any { it.endsWith("+path") })
        assertEquals("helper closed", all.last())
        assertTrue(lines.toString(), "hide 0 ms, stamp after 0 ms, picture after 100 ms" in lines && lines.any { it.startsWith("MOVING wave 1") })
        assertFalse(lines.any { "xxxx" in it || "127.0" in it })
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
        assertEquals(listOf("MOVING: hands off", "UP", "helper closed"), log.takeLast(3))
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
    fun `the switch for the speed starts a new session, and only when it is free`() {
        val said = ArrayList<Boolean?>()
        val (c, _, service) = client({ _, r -> Act.Answer(200, if (r.call == "plan") rows[1].answer else if (r.call == "session/start") rows[0].answer else "{}") }) { bar, _ ->
            when {
                bar.speedFree && bar.status == "Wave 1" && said.isEmpty() -> said += speed()
                bar.status == "Wave 1" -> {
                    assertFalse(bar.fast)
                    key(bar, "Plan")
                }
                bar.keys[1].tap is Tap.Go -> {
                    said += speed()
                    close()
                }
            }
        }
        service.use { c.run() }
        assertEquals(listOf(false, null), said)
        assertEquals(listOf("fast", "full"), service.seen.filter { it.call == "session/start" }.map { it.fields["speed"] })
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
}
