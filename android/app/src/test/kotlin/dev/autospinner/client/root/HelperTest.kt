package dev.autospinner.client.root

import dev.autospinner.client.net.Device
import dev.autospinner.client.net.Format
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.session.Played
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.io.PipedInputStream
import java.io.PipedOutputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

/** The app side and the helper side together, over real pipes; only the phone is made up. */
class HelperTest {
    private val ticker = FakeTicker()
    private var shots = 0
    private var frames: (Int) -> ByteArray? = { i -> ByteArray(Recorder.BYTES).also { it[0] = i.toByte() } }
    private var awake = "  mWakefulness=Awake"
    private var focus = "  mCurrentFocus=Window{1 u0 com.madhead.tos.zh/com.unity3d.player.UnityPlayerActivity}"
    private var displays = "  Display: mDisplayId=0\n    init=1080x2340 440dpi cur=1080x2340 app=1080x2130\n"
    private val commands = ArrayList<List<String>>()
    private val opened = ArrayList<RootHelper>()

    private val programs = Programs { command, bytes, limitMs, toEnd ->
        commands += command
        ticker.pass(10)
        if (command == Recorder.COMMAND) {
            assertFalse(toEnd)
            assertEquals(Recorder.BYTES, bytes)
            assertEquals(1_500L, limitMs)
            frames(++shots)
        } else {
            assertTrue(toEnd)
            when (command) {
                listOf("dumpsys", "power") -> awake
                listOf("dumpsys", "window") -> focus
                listOf("dumpsys", "window", "displays") -> displays
                else -> error("another program: $command")
            }.toByteArray()
        }
    }

    /** `su`, without a process: [helper] runs on a thread and gets the two pipes. */
    private class FakeSu(complaint: String = "", private val exit: Int = 0, helper: (InputStream, OutputStream) -> Unit) : Process() {
        private val toHelper = PipedInputStream(1 shl 16)
        private val fromHelper = PipedInputStream(1 shl 16)
        private val stdin = PipedOutputStream(toHelper)
        private val errors = ByteArrayInputStream(complaint.toByteArray())
        val ended = CountDownLatch(1)

        init {
            val stdout = PipedOutputStream(fromHelper)
            thread(isDaemon = true) {
                try {
                    helper(toHelper, stdout)
                } catch (_: IOException) {
                    // the app has gone
                } finally {
                    stdout.close()
                    toHelper.close()
                    ended.countDown()
                }
            }
        }

        override fun getOutputStream(): OutputStream = stdin
        override fun getInputStream(): InputStream = fromHelper
        override fun getErrorStream(): InputStream = errors
        override fun waitFor(): Int = exit.also { ended.await() }
        override fun waitFor(timeout: Long, unit: TimeUnit) = ended.await(timeout, unit)
        override fun exitValue() = exit
        override fun destroy() = Unit
    }

    private fun real(finger: Injector = FakeFinger(ticker), uid: Int = 0) = FakeSu { input, output -> Loop(ticker, finger, programs, input, output).run(uid) }
    private fun says(vararg lines: String) = FakeSu { input, output ->
        for (line in lines) {
            output.write("$line\n".toByteArray())
            output.flush()
            Wire.line(input)
        }
        Wire.line(input)
    }

    private fun start(su: Process, limits: RootHelper.Limits = RootHelper.Limits()) = RootHelper.start(APK, limits) { su }.also { opened += it }

    @After
    fun close() = opened.forEach { it.close() }

    private val list = Golden.plans[1].events

    @Test
    fun `E2 over the pipe - every golden list arrives complete and is played as it is`() {
        val finger = FakeFinger(ticker)
        val helper = start(real(finger))
        for (plan in Golden.plans) {
            finger.touches.clear()
            val begin = ticker.nanos()
            val played = helper.play(plan.events, Long.MAX_VALUE) as Played.Sent
            val last = plan.events[plan.events.size - 2]
            assertEquals(plan.events.map { if (it.kind == 'u') TouchEvent(it.ms, 'u', last.x, last.y) else it }, finger.touches.map { TouchEvent(((it.atNs - begin) / 1_000_000).toInt(), it.kind, it.x, it.y) })
            assertEquals(begin / 1_000_000 to plan.ms.toLong(), played.downMs to played.upMs - played.downMs)
            assertEquals(listOf(0L, 8_000L, 8_000L), helper.lastGapsUs)
        }
    }

    @Test
    fun `a capture - the picture of the recorder with its label, its stamp and the state of the phone`() {
        val helper = start(real())
        val before = ticker.nanos()
        val one = helper.capture()
        assertEquals(Recorder.BYTES to Format.RECORDER, one.bytes.size to one.format)
        assertArrayEquals(ByteArray(Recorder.BYTES).also { it[0] = 1 }, one.bytes)
        assertEquals(Device(true, true, "1080x2340"), one.device)
        assertEquals((before + 30_000_000) / 1_000_000, one.takenMs) // after the three questions, before the recorder
        assertEquals(listOf("dumpsys", "dumpsys", "dumpsys", "screenrecord"), commands.map { it[0] })
        val two = helper.capture()
        assertTrue(two.takenMs > one.takenMs)
        assertEquals(2, two.bytes[0].toInt())
        assertEquals(2, shots) // one recorder for each picture
    }

    @Test
    fun `no frame - no picture, and the next capture is a new one`() {
        val helper = start(real())
        frames = { null }
        assertThrows(IOException::class.java) { helper.capture() }.let { assertTrue(it.message!!, "no frame" in it.message!!) }
        frames = { i -> ByteArray(Recorder.BYTES).also { it[0] = i.toByte() } }
        assertEquals(2, helper.capture().bytes[0].toInt())
    }

    @Test
    fun `the state of the phone - what cannot be read is no`() {
        val helper = start(real())
        assertEquals(Device(true, true, "1080x2340"), helper.device())
        awake = "mWakefulness=Dozing"
        focus = "mCurrentFocus=Window{1 u0 com.android.settings/.Settings}\n mFocusedApp=x com.madhead.tos.zh/y"
        assertEquals(Device(false, false, "1080x2340"), helper.device())
        val other = "  Display: mDisplayId=1\n cur=1080x2340\n"
        for (text in listOf("", "cur=1080x2340", other, "Display: mDisplayId=0\n" + other, displays + displays, displays + " cur=720x1600\n")) {
            displays = text
            assertEquals(text, "unknown", helper.device().display)
        }
        displays = other + "Display: mDisplayId=0\n init=1080x2340 cur=2340x1080 app=1x1\n"
        assertEquals("2340x1080", helper.device().display)
    }

    @Test
    fun `a bad list and a late GO inject nothing`() {
        val finger = FakeFinger(ticker)
        val helper = start(real(finger))
        assertTrue(helper.play(list.dropLast(1), Long.MAX_VALUE) is Played.NotSent)
        assertTrue(helper.play(list.map { if (it.kind == 'm') it.copy(y = 1200) else it }, Long.MAX_VALUE) is Played.NotSent)
        assertTrue(helper.play(list, ticker.nanos() / 1_000_000 - 1) is Played.NotSent)
        assertEquals(0, finger.touches.size)
    }

    @Test
    fun `the helper itself refuses a bad list and a line that did not arrive complete`() {
        val good = "play ${Long.MAX_VALUE} 90 1330 990 2050 ${list.joinToString(",", transform = Wire::text)}"
        fun answers(text: String): Pair<List<String>, FakeFinger> {
            val finger = FakeFinger(ticker)
            val out = ByteArrayOutputStream()
            Loop(ticker, finger, programs, ByteArrayInputStream(text.toByteArray()), out).run(0)
            return out.toString().lines().drop(1).filter { it.isNotEmpty() } to finger
        }
        assertEquals("sent", answers("$good\n").first.single().substringBefore(' '))
        val bad = listOf(
            good.replace(",8 m", ",8 d"), good.substringBeforeLast(','), good.replace(" 990 2050 ", " 200 2050 "), good.replace(",16 m", ",7 m"), good.replace("8 m", "8 m -5"), good.replace(",", ", "),
            good.replace("90 1330 990 2050 ", ""), good.replace("${Long.MAX_VALUE}", "soon"), good + ",9000 u", "play", "play 1", "tap 5 5", "capture", "capture 0", "capture 99999", "capture x", "", "quit now", "check it",
        )
        for (line in bad) {
            val (said, finger) = answers("$line\n")
            assertTrue("$line: $said", said.single().startsWith("not ") || said.single().startsWith("error "))
            assertEquals(line, 0, finger.touches.size)
        }
        val (said, finger) = answers(good) // the app died before the line feed
        assertEquals(0 to 0, said.size to finger.touches.size)
        assertEquals(emptyList<String>(), answers("quit\n$good\n").first)
    }

    @Test
    fun `the app dies during a touch - the list runs to its UP, then the helper ends`() {
        val started = CountDownLatch(1)
        val gone = CountDownLatch(1)
        val finger = FakeFinger(ticker) { i, _ ->
            if (i == 3) {
                started.countDown()
                gone.await()
            }
            true
        }
        val su = real(finger)
        val helper = start(su)
        val player = thread(isDaemon = true) { helper.play(list, Long.MAX_VALUE) }
        assertTrue(started.await(5, TimeUnit.SECONDS))
        su.outputStream.close() // what Android does with the pipes of a dead app
        su.inputStream.close()
        gone.countDown()
        assertTrue(su.ended.await(5, TimeUnit.SECONDS))
        assertEquals(list.size, finger.touches.size)
        assertFalse(finger.down)
        player.join(5_000)
    }

    @Test
    fun `a helper that has gone - no picture and no touch, always with a text`() {
        val su = says("${Loop.HELLO} 0")
        val helper = start(su)
        su.outputStream.run { write("x\nx\n".toByteArray()); flush() } // it ends
        assertThrows(NoHelper::class.java) { helper.capture() }
        val text = assertThrows(NoHelper::class.java) { helper.capture() }.message!!
        assertTrue(text, "Tap Start" in text)
        assertThrows(NoHelper::class.java) { helper.device() }
        assertEquals(text, (helper.play(list, Long.MAX_VALUE) as Played.NotSent).why)
    }

    @Test
    fun `a helper that says nothing in time counts as gone`() {
        val helper = start(FakeSu { input, output ->
            output.write("${Loop.HELLO} 0\n".toByteArray())
            output.flush()
            while (Wire.line(input) != null) Unit
        }, RootHelper.Limits(capture = 1_500, slack = -5_900)) // 1,500 + 4,500 - 5,900 = 100 ms
        assertTrue(assertThrows(NoHelper::class.java) { helper.capture() }.message!!.contains("no answer"))
        assertTrue(helper.play(list, Long.MAX_VALUE) is Played.NotSent)
    }

    @Test
    fun `after the list has gone out every broken answer is uncertain, never not sent`() {
        for (answer in listOf("sent", "sent 1 2", "sent a b c d e", "done", "frame recorder true true x", "fault the finger", "")) {
            val helper = start(says("${Loop.HELLO} 0", answer))
            assertTrue(answer, helper.play(list, Long.MAX_VALUE) is Played.Uncertain)
        }
    }

    @Test
    fun `a picture with another label, another size, an old number or an old stamp is no picture`() {
        class Shown(val label: String = "recorder", val stamp: Long = 7_000_000, val number: Int = 1, val size: Int = Recorder.BYTES)

        fun helper(vararg shown: Shown) = start(FakeSu { input, output ->
            val out = java.io.DataOutputStream(output)
            out.write("${Loop.HELLO} 0\n".toByteArray())
            for (s in shown) {
                out.flush()
                Wire.line(input)
                out.write("frame ${s.label} true true 1080x2340\n".toByteArray())
                out.writeLong(s.stamp)
                out.writeInt(s.number)
                out.writeInt(s.size)
                out.write(ByteArray(minOf(s.size, Recorder.BYTES)))
            }
            out.flush()
            Wire.line(input)
        })
        assertEquals(7L, helper(Shown()).capture().takenMs)
        for (bad in listOf(Shown(label = "reduced"), Shown(label = "screencap"), Shown(size = Recorder.BYTES - 1), Shown(size = -1), Shown(number = 2), Shown(number = 0), Shown(stamp = 0)))
            assertThrows(NoHelper::class.java) { helper(bad).capture() }
        for (second in listOf(Shown(), Shown(stamp = 9_000_000), Shown(number = 2), Shown(number = 2, stamp = 7_900_000))) helper(Shown(), second).let {
            it.capture()
            assertThrows(NoHelper::class.java) { it.capture() }
        }
        helper(Shown(), Shown(number = 2, stamp = 8_000_000)).let { it.capture(); assertEquals(8L, it.capture().takenMs) }
    }

    @Test
    fun `root - one su with this command, and a clear text when there is none`() {
        val asked = ArrayList<String>()
        RootHelper.start(APK) { asked += it; real() }.close()
        assertEquals(listOf("CLASSPATH='$APK' exec app_process / dev.autospinner.client.root.Helper"), asked)
        fun why(su: (String) -> Process) = assertThrows(NoHelper::class.java) { RootHelper.start(APK, RootHelper.Limits(start = 300), su) }.message!!
        assertTrue(why { throw IOException("error=2") }, "`su` is missing" in why { throw IOException("error=2") })
        assertTrue("Permission denied" in why { FakeSu("Permission denied\n", 13) { _, _ -> } })
        assertTrue("No root" in why { FakeSu { input, _ -> Wire.line(input) } }) // no answer to the question for root
        assertTrue("No root" in why { says("# ") }) // another program
        assertTrue("user 10123" in why { real(uid = 10123) })
        for (path in listOf("app.apk", "/a'b", "/a\nb")) assertThrows(IllegalArgumentException::class.java) { RootHelper.command(path) }
    }

    @Test
    fun `close ends the helper, and nothing works after it`() {
        val su = real()
        val helper = start(su)
        helper.close()
        assertTrue(su.ended.await(5, TimeUnit.SECONDS))
        assertThrows(NoHelper::class.java) { helper.capture() }
        assertTrue(helper.play(list, Long.MAX_VALUE) is Played.NotSent)
        helper.close()
    }

    @Test
    fun `the command of the capture is the one of drag_py`() {
        val source = File(Golden.root, ".agents/skills/tos-phone-tour/scripts/drag.py").readText()
        val size = Regex("""RAW_WIDTH, RAW_HEIGHT = (\d+), (\d+)""").find(source)!!.groupValues
        val command = Regex("""RAW_COMMAND = \(f'(.*?)'\s+f'(.*?)'\)""").find(source)!!.groupValues.drop(1).joinToString("")
            .replace("{RAW_WIDTH}", size[1]).replace("{RAW_HEIGHT}", size[2]).replace("{RAW_BYTES}", "${size[1].toInt() * size[2].toInt() * 3}")
        assertEquals(command, "${Recorder.COMMAND.joinToString(" ")} 2>/dev/null | head -c ${Recorder.BYTES}")
    }

    /** A program that writes [args] 0 bytes and then, with `stay`, neither writes nor ends. */
    object Writer {
        @JvmStatic
        fun main(args: Array<String>) {
            System.out.write(ByteArray(args[0].toInt()) { 7 })
            System.out.flush()
            if (args.size > 1) Thread.sleep(60_000)
        }
    }

    @Test
    fun `a real program - the first bytes count, and it is ended with the call`() {
        val started = ArrayList<Process>()
        fun run(vararg args: String, bytes: Int, limitMs: Long, toEnd: Boolean = false): ByteArray? {
            val java = File(System.getProperty("java.home"), "bin/java").path
            val programs = RealPrograms { command -> ProcessBuilder(command).redirectErrorStream(true).start().also { started += it } }
            return programs.output(listOf(java, "-cp", System.getProperty("java.class.path"), Writer::class.java.name, *args), bytes, limitMs, toEnd)
        }
        assertEquals(200_000, run("200000", "stay", bytes = 200_000, limitMs = 30_000)!!.size) // as the recorder on a still screen: it does not end by itself
        assertNull(run("199999", bytes = 200_000, limitMs = 30_000)) // too short
        assertNull(run("5", "stay", bytes = 200_000, limitMs = 1_500)) // the time is over
        assertEquals(5, run("5", bytes = 100, limitMs = 30_000, toEnd = true)!!.size)
        assertNull(run("101", bytes = 100, limitMs = 30_000, toEnd = true)) // too long
        assertEquals(5, started.size)
        assertTrue(started.all { it.waitFor(10, TimeUnit.SECONDS) })
        assertTrue(started[0].exitValue() != 0 && started[2].exitValue() != 0) // ended by us, not by itself
    }

    private companion object {
        const val APK = "/data/app/dev.autospinner.client-1==/base.apk"
    }
}
