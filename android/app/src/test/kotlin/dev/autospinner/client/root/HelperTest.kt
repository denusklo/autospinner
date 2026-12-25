package dev.autospinner.client.root

import dev.autospinner.client.net.Device
import dev.autospinner.client.net.Format
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.session.Played
import dev.autospinner.client.ui.HelperFactory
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
    private var screen: Size? = RootHelper.SCREEN
    private var place = Place(1, OUTSIDE) // as a child of the root daemon
    private val me = Me(10123, 4242)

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
                listOf("/system/bin/dumpsys", "power") -> awake
                listOf("/system/bin/dumpsys", "window") -> focus
                listOf("/system/bin/dumpsys", "window", "displays") -> displays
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

    private fun loop(finger: Injector, input: InputStream, output: OutputStream) = Loop(ticker, finger, programs, { screen }, { place }, input, output)
    private fun real(finger: Injector = FakeFinger(ticker), uid: Int = 0) = FakeSu { input, output -> loop(finger, input, output).run(uid) }

    /** A helper that only says these lines: the first one at once, each next one after a command. */
    private fun says(vararg lines: String) = FakeSu { input, output ->
        for (line in lines) {
            output.write("$line\n".toByteArray())
            output.flush()
            Wire.line(input)
        }
        Wire.line(input)
    }

    /** Only one helper can be in use: a new start in a test closes the one before. */
    private fun start(su: Process, limits: RootHelper.Limits = RootHelper.Limits()): RootHelper {
        close()
        return RootHelper.start(APK, limits, { su }, me).also { opened += it }
    }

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
            assertEquals(Timing(played.downMs, played.upMs, plan.ms.toLong(), plan.ms * 1_000L, 0, 0, 8_000, 8_000), helper.lastTiming)
        }
    }

    @Test
    fun `the hand of the app has the times of the last touch of this helper, and none after a touch that was not played`() {
        // work order 137: `ui/Moves` writes them to the log for each game move
        val helper = start(real())
        val hand = HelperFactory.hand(helper)
        assertNull(hand.timing())
        assertTrue(hand.player.play(list, Long.MAX_VALUE) is Played.Sent)
        val times = hand.timing()!!
        assertEquals(helper.lastTiming, times)
        assertEquals(listOf(list.last().ms.toLong(), 8_000L), listOf(times.plannedMs, times.moveGapUs))
        assertTrue(hand.player.play(list, 0) is Played.NotSent) // too late for the DOWN
        assertNull("the numbers of an older touch are gone", hand.timing())
    }

    @Test
    fun `a touch that was late comes back as uncertain with the name late, and with its times`() {
        val finger = FakeFinger(ticker)
        val helper = start(real(finger))
        ticker.late = { if (it == 4) 30_000_000 else 0 }
        val played = helper.play(list, Long.MAX_VALUE) as Played.Uncertain
        assertTrue(played.why, played.why.startsWith("late: one event was 30.000 ms late"))
        assertEquals(list.size, finger.touches.size)
        assertEquals(listOf(list.last().ms.toLong(), list.last().ms * 1_000L, 30_000L), helper.lastTiming!!.let { listOf(it.plannedMs, it.realUs, it.latestUs) })
        ticker.late = { 0 }
        assertTrue(helper.play(list, Long.MAX_VALUE) is Played.Sent) // the helper lives on
    }

    @Test
    fun `the root process takes only the board of this APK, on its own screen - whatever area comes with the list`() {
        val hud = "0 d 540 100,8 m 540 60,16 m 540 20,16 u"
        val board = list.joinToString(",", transform = Wire::text)
        val far = "0 d 99999 99999,8 m 99999 99999,8 u"
        val probes = listOf(
            "0 0 1079 2339 $hud", "0 0 1079 2339 $board", "0 0 99999 99999 $far", "0 0 99999 99999 $board", "-5 -5 2000 5000 $hud", "-5 -5 2000 5000 $board", "4294967296 4294967296 4294967296 4294967296 0 d 0 0,8 m 0 0,8 u",
            "4294967386 4294968626 4294968286 4294969346 $board", "4294967296 0 1079 2339 $board", "+90 1330 990 2050 $board", "90 1330 990 +2050 $board", "90 1330 990 2051 $board", "91 1330 990 2050 $board", "990 2050 90 1330 $board",
            "90 1330 990 2050 $hud", "90 1330 990 2050 $far", "90 1330 990 2050 0 d 90 1330,8 m 4294967386 1330,8 u", "90 1330 990 2050 0 d 90 1330,8 m -90 1330,8 u", "90 1330 990 2050 0 d 90 1330,8 m +90 1330,8 u",
            "\u0669\u0660 1330 990 2050 $board", "90 1330 990 2050 0 d \u0669\u0660 1330,8 m 135 1330,8 u", "90 1330 990 $board", "90 1330 990 2050 0 $board",
        )
        fun answers(text: String): Pair<List<String>, FakeFinger> {
            val finger = FakeFinger(ticker)
            val out = ByteArrayOutputStream()
            loop(finger, ByteArrayInputStream(text.toByteArray()), out).run(0)
            return out.toString().lines().drop(1).filter { it.isNotEmpty() } to finger
        }
        for (probe in probes) {
            val (said, finger) = answers("play ${Long.MAX_VALUE} $probe\n")
            assertTrue("$probe: $said", said.single().startsWith("not "))
            assertEquals(probe, 0, finger.touches.size)
        }
        for (limit in listOf("+${Long.MAX_VALUE}", "-1", "99999999999999999999", "9223372036854775808", "1e9", "")) {
            val (said, finger) = answers("play $limit 90 1330 990 2050 $board\n")
            assertTrue("$limit: $said", said.single().startsWith("not ") || said.single().startsWith("error "))
            assertEquals(limit, 0, finger.touches.size)
        }
        assertEquals("sent", answers("play ${Long.MAX_VALUE} 90 1330 990 2050 $board\n").first.single().substringBefore(' '))
        for (other in listOf(Size(2340, 1080), Size(720, 1600), null)) { // the right list, but the display says another screen
            screen = other
            val (said, finger) = answers("play ${Long.MAX_VALUE} 90 1330 990 2050 $board\n")
            assertTrue("$other: $said", said.single().startsWith("not ") && "screen" in said.single())
            assertEquals(0, finger.touches.size)
        }
    }

    @Test
    fun `a list that the service cannot make is refused in the app, and the helper lives on`() {
        val finger = FakeFinger(ticker)
        val helper = start(real(finger))
        val d = TouchEvent(0, 'd', 90, 1330)
        val burst = listOf(d) + List(5_000) { TouchEvent(0, 'm', 135, 1330) } + TouchEvent(0, 'u')
        val endless = listOf(d) + List(9_998) { TouchEvent(8 * (it + 1), 'm', 135, 1330) } + TouchEvent(8 * 9_998, 'u')
        assertTrue(helper.play(burst, Long.MAX_VALUE) is Played.NotSent)
        assertTrue(helper.play(endless, Long.MAX_VALUE) is Played.NotSent)
        assertEquals(0, finger.touches.size)
        assertTrue(helper.play(list, Long.MAX_VALUE) is Played.Sent)
        // the longest list that passes the rules is far below the longest line of the pipe
        val full = "play ${Long.MAX_VALUE} 90 1330 990 2050 " + (listOf(d) + List(606) { TouchEvent(8 * (it + 1), 'm', 990, 2050) } + TouchEvent(4_850, 'u')).joinToString(",", transform = Wire::text)
        assertTrue(full.length < 12_000)
    }

    @Test
    fun `a helper that a force stop of the app would end is not used - a child of the app, or in a group of the app`() {
        val inside = listOf(
            Place(me.pid, OUTSIDE), Place(1, "4:cpuacct:/uid_10123/pid_4242;3:cpuset:/top-app;1:blkio:/"), Place(1, "2:memory:/apps/uid_10123/pid_999"), Place(77, "0::/uid_10123"), Place(1, "unknown"), Place(1, ""), Place(1, " "),
        )
        for (where in inside) {
            place = where
            val su = real()
            val why = assertThrows(NoHelper::class.java) { RootHelper.start(APK, RootHelper.Limits(), { su }, me) }.message!!
            assertTrue(why, why.startsWith("No safe root helper") && "force stop" in why)
            assertTrue(su.ended.await(5, TimeUnit.SECONDS)) // and it is ended
        }
        for (outside in listOf(OUTSIDE, "4:cpuacct:/uid_101234/pid_4242", "4:cpuacct:/uid_0/pid_4242;2:cpuset:/", "4:cpuacct:/uid_1012/pid_10123", "4:cpuacct:/;3:cpuset:/;2:cpu:/;1:blkio:/")) {
            place = Place(4241, outside)
            assertEquals(outside, start(real()).place!!.groups)
        }
        close()
        for (answer in listOf("where", "where 1", "where x $OUTSIDE", "where -1 $OUTSIDE", "where 1 a b", "state true true 1080x2340", "")) {
            val su = says("${Loop.HELLO} 0", answer)
            val why = assertThrows(NoHelper::class.java) { RootHelper.start(APK, RootHelper.Limits(start = 2_000), { su }, me) }.message!!
            assertTrue(why, "did not say where it runs" in why)
        }
    }

    @Test
    fun `only one helper at a time - a second start is refused until the first one is closed or gone`() {
        val first = start(real())
        val why = assertThrows(NoHelper::class.java) { RootHelper.start(APK, RootHelper.Limits(), { throw AssertionError("a second su") }, me) }.message!!
        assertTrue(why, "in use already" in why)
        assertEquals(Device(true, true, "1080x2340"), first.device()) // the first one is not disturbed
        first.close()
        val second = RootHelper.start(APK, RootHelper.Limits(), { real() }, me).also { opened += it }
        val su = says("${Loop.HELLO} 0", WHERE)
        second.close()
        val third = RootHelper.start(APK, RootHelper.Limits(), { su }, me).also { opened += it }
        su.outputStream.run { write("x\nx\n".toByteArray()); flush() } // it ends
        assertThrows(NoHelper::class.java) { third.device() } // gone, and not closed by the app
        RootHelper.start(APK, RootHelper.Limits(), { real() }, me).also { opened += it } // a helper that is gone does not block the next start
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
        assertEquals(listOf("dumpsys", "dumpsys", "dumpsys", "screenrecord"), commands.map { it[0].removePrefix("/system/bin/") })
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
            loop(finger, ByteArrayInputStream(text.toByteArray()), out).run(0)
            return out.toString().lines().drop(1).filter { it.isNotEmpty() } to finger
        }
        assertEquals("sent", answers("$good\n").first.single().substringBefore(' '))
        val bad = listOf(
            good.replace(",8 m", ",8 d"), good.substringBeforeLast(','), good.replace(" 990 2050 ", " 200 2050 "), good.replace(",16 m", ",7 m"), good.replace("8 m", "8 m -5"), good.replace(",", ", "),
            good.replace("90 1330 990 2050 ", ""), good.replace("${Long.MAX_VALUE}", "soon"), good + ",9000 u", "play", "play 1", "tap 5 5", "capture", "capture 0", "capture 99999", "capture x", "capture +1500", "capture -1500", "", "quit now", "check it", "where am I",
            good.replace(",8 m", ",7 m"), good.replace(Regex(""",\d+ u$"""), ",4851 u"),
        )
        for (line in bad) {
            val (said, finger) = answers("$line\n")
            assertTrue("$line: $said", said.single().startsWith("not ") || said.single().startsWith("error "))
            assertEquals(line, 0, finger.touches.size)
        }
        val (said, finger) = answers(good) // the app died before the line feed
        assertEquals(0 to 0, said.size to finger.touches.size)
        assertEquals(emptyList<String>(), answers("quit\n$good\n").first)
        assertEquals(listOf("where 1 $OUTSIDE"), answers("where\n").first)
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
        val su = says("${Loop.HELLO} 0", WHERE)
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
            Wire.line(input)
            output.write("$WHERE\n".toByteArray())
            output.flush()
            while (Wire.line(input) != null) Unit
        }, RootHelper.Limits(capture = 1_500, slack = -5_900)) // 1,500 + 4,500 - 5,900 = 100 ms
        assertTrue(assertThrows(NoHelper::class.java) { helper.capture() }.message!!.contains("no answer"))
        assertTrue(helper.play(list, Long.MAX_VALUE) is Played.NotSent)
    }

    @Test
    fun `after the list has gone out every broken answer is uncertain, never not sent`() {
        val broken = listOf(
            "sent", "sent 1 2", "sent a b c d e f g h", "sent 5 105 100 100000 0 0 8000", "sent 5 105 100 100000 0 0 8000 8000 1", "sent -5 105 100 100000 0 0 8000 8000", "sent +5 105 100 100000 0 0 8000 8000",
            "sent 5 105 100 100000 0 0 8000 99999999999999999999", // seven numbers: the line of a helper from before work order 137 (the smallest gap before a MOVE is the eighth)
            "done", "frame recorder true true x", "fault the finger", "", "late", "late 5 105 100",
        )
        for (answer in broken) {
            val helper = start(says("${Loop.HELLO} 0", WHERE, answer))
            assertTrue(answer, helper.play(list, Long.MAX_VALUE) is Played.Uncertain)
        }
        // The app asks the rule of the times itself: `sent` with times that are late is not sent, and `late` is never sent.
        fun said(answer: String) = start(says("${Loop.HELLO} 0", WHERE, answer)).play(list, Long.MAX_VALUE)
        assertEquals(5L to 105L, (said("sent 5 105 100 100000 0 0 8000 8000") as Played.Sent).let { it.downMs to it.upMs })
        for (late in listOf("sent 5 105 100 100000 8001 0 8000 8000", "sent 5 114 100 108001 0 0 8000 8000", "sent 5 4856 4850 4850001 0 0 8000 8000", "sent 5 4856 4850 4850000 0 0 8000 8000", "late 5 105 100 100000 0 0 8000 8000", "late 5 105 100 100000 9000 0 8000 8000"))
            assertTrue(late, (said(late) as Played.Uncertain).why.startsWith("late: "))
    }

    @Test
    fun `a picture with another label, another size, an old number or an old stamp is no picture`() {
        class Shown(val label: String = "recorder", val stamp: Long = 7_000_000, val number: Int = 1, val size: Int = Recorder.BYTES)

        fun helper(vararg shown: Shown) = start(FakeSu { input, output ->
            val out = java.io.DataOutputStream(output)
            out.write("${Loop.HELLO} 0\n".toByteArray())
            out.flush()
            Wire.line(input)
            out.write("$WHERE\n".toByteArray())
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
        RootHelper.start(APK, RootHelper.Limits(), { asked += it; real() }, me).close()
        assertEquals(listOf("CLASSPATH='$APK' exec app_process / dev.autospinner.client.root.Helper"), asked)
        fun why(su: (String) -> Process) = assertThrows(NoHelper::class.java) { RootHelper.start(APK, RootHelper.Limits(start = 300), su, me) }.message!!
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
        assertEquals(command, "${Recorder.COMMAND.joinToString(" ").removePrefix("/system/bin/")} 2>/dev/null | head -c ${Recorder.BYTES}")
        // the root process starts the programs of Android by their full path
        assertEquals("/system/bin/screenrecord" to "/system/bin/dumpsys", Recorder.COMMAND[0] to PhoneState.DUMPSYS)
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
        const val OUTSIDE = "4:cpuacct:/;3:cpuset:/;2:cpu:/;1:blkio:/"
        const val WHERE = "where 1 $OUTSIDE"
    }
}
