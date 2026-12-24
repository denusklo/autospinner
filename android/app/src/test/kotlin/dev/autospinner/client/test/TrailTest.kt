package dev.autospinner.client.test

import dev.autospinner.client.session.Clock
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** What the test screen writes down about the touch events that it gets, and its log file. */
class TrailTest {
    private val trail = Trail()

    /** The events that the window gets when the helper plays [list]: device 0, no flags. The UP comes at the last place. */
    private fun played(list: Lists, flags: Int = 0) = list.events.mapIndexed { i, e ->
        val at = if (e.kind == 'u') list.events[i - 1] else e
        Seen(when (e.kind) { 'd' -> Seen.DOWN; 'm' -> Seen.MOVE; else -> Seen.UP }, at.x, at.y, 0, flags, e.ms.toLong())
    }

    @Test
    fun `one line for each event - action, place, device, flags, time from the DOWN`() {
        assertEquals("DOWN 450,1690 device 0 flags 0x0 +0 ms", Seen(Seen.DOWN, 450, 1690, 0, 0, 0).line())
        assertEquals("MOVE 453,1690 device 4 flags 0x2 +8 ms (in a batch)", Seen(Seen.MOVE, 453, 1690, 4, 2, 8, batched = true).line())
        assertEquals("CANCEL 630,1870 device 0 flags 0x0 +2011 ms", Seen(Seen.CANCEL, 630, 1870, 0, 0, 2011).line())
        assertEquals("UP 5,7 device -1 flags 0x3 +90 ms", Seen(Seen.UP, 5, 7, -1, 3, 90).line())
        assertEquals("POINTER_DOWN 5,7 device 4 flags 0x0 +90 ms pointers 2", Seen(5, 5, 7, 4, 0, 90, pointers = 2).line())
        assertEquals("ACTION_9 5,7 device 4 flags 0x0 +0 ms", Seen(9, 5, 7, 4, 0, 0).line())
    }

    @Test
    fun `a list of the helper as the screen gets it - the counts, and each event at its place`() {
        assertEquals("DOWN 0, MOVE 0, UP 0, CANCEL 0\ndevices: - | flags: -", trail.counts())
        val ends = played(Lists.SHORT).map(trail::add)
        assertTrue("the summary comes with the UP, not before", ends.dropLast(1).all { it == null })
        assertEquals("touch of device 0: DOWN 1, MOVE 126, UP 1, CANCEL 0, 128 events in 1008 ms, flags 0x0 x128, all 128 events of the list SHORT, each at its place", ends.last())
        assertEquals(ends.last(), trail.last)
        assertEquals("DOWN 1, MOVE 126, UP 1, CANCEL 0\ndevices: 0 x128 | flags: 0x0 x128", trail.counts())
        assertEquals(128, trail.points.size)
        val long = played(Lists.LONG).map(trail::add).last()!!
        assertTrue(long, long.endsWith("548 events in 4368 ms, flags 0x0 x548, all 548 events of the list LONG, each at its place"))
        assertEquals("DOWN 2, MOVE 672, UP 2, CANCEL 0\ndevices: 0 x676 | flags: 0x0 x676", trail.counts())
    }

    @Test
    fun `a list that Android cancelled, a tap of a real finger with the mark of a covered window, and a list at another place`() {
        val cut = played(Lists.LONG).take(140) + Seen(Seen.CANCEL, 507, 1330, 0, 0, 1113)
        assertEquals(
            "touch of device 0: DOWN 1, MOVE 139, UP 0, CANCEL 1, 141 events in 1113 ms, flags 0x0 x141, the first 140 of the 548 events of the list LONG, then another thing",
            cut.map(trail::add).last(),
        )
        val tap = listOf(Seen(Seen.DOWN, 300, 500, 4, 2, 0), Seen(Seen.MOVE, 301, 500, 4, 2, 31), Seen(Seen.UP, 301, 500, 4, 2, 78))
        assertEquals("touch of device 4: DOWN 1, MOVE 1, UP 1, CANCEL 0, 3 events in 78 ms, flags 0x2 x3, not the places of a list", tap.map(trail::add).last())
        assertEquals("DOWN 2, MOVE 140, UP 1, CANCEL 1\ndevices: 0 x141, 4 x3 | flags: 0x0 x141, 0x2 x3", trail.counts())
        val shifted = played(Lists.SHORT).map { Seen(it.action, it.x, it.y + 3, it.device, it.flags, it.sinceDownMs) }
        assertTrue(shifted.map(trail::add).last()!!.endsWith("not the places of a list"))
        val bent = played(Lists.SHORT).mapIndexed { i, it -> if (i == 50) Seen(it.action, it.x, it.y + 1, it.device, it.flags, it.sinceDownMs) else it } // one MOVE, one pixel beside the line
        assertTrue(bent.map(trail::add).last()!!.endsWith("the first 50 of the 128 events of the list SHORT, then another thing"))
        val covered = played(Lists.SHORT, flags = 2).map(trail::add).last()!!
        assertTrue("the places are right, and the mark is in the line", covered.endsWith("flags 0x2 x128, all 128 events of the list SHORT, each at its place"))
        val twice = (played(Lists.SHORT).dropLast(1) + played(Lists.SHORT).last().let { listOf(Seen(Seen.MOVE, it.x, it.y, 0, 0, 1016), Seen(Seen.UP, it.x, it.y, 0, 0, 1016)) }).map(trail::add).last()!!
        assertTrue("one event more than the list", twice.endsWith("the first 127 of the 128 events of the list SHORT, then another thing"))
    }

    @Test
    fun `another action is counted by its name, a new question begins at zero, and the trail has an end`() {
        trail.add(Seen(Seen.DOWN, 1, 1, 4, 0, 0))
        trail.add(Seen(5, 2, 2, 4, 0, 10, pointers = 2))
        assertEquals("DOWN 1, MOVE 0, UP 0, CANCEL 0, POINTER_DOWN 1\ndevices: 4 x2 | flags: 0x0 x2", trail.counts())
        trail.clear()
        assertEquals("DOWN 0, MOVE 0, UP 0, CANCEL 0\ndevices: - | flags: -", trail.counts())
        assertNull(trail.last)
        assertEquals(0, trail.points.size)
        repeat(Trail.MOST + 10) { trail.add(Seen(Seen.MOVE, it, 0, 4, 0, 0)) }
        assertEquals(Trail.MOST, trail.points.size)
        assertEquals("the oldest go", 10, trail.points.first().x)
        assertNotNull("an UP without its DOWN is a touch too", trail.add(Seen(Seen.UP, 0, 0, 4, 0, 5)))
    }

    // ---- the log file

    private val folder = File("build/tmp/test-screen-log-${System.nanoTime()}").apply { mkdirs() }
    private val file = File(folder, TestLog.NAME)
    private var now = 123_000L
    private val clock = object : Clock {
        override fun now() = now
        override fun sleep(ms: Long) = Unit
    }

    @After
    fun remove() {
        folder.deleteRecursively()
    }

    @Test
    fun `the log - each line is in the file at once, with the time of the phone clock, and a new screen writes below the old lines`() {
        val log = TestLog(file, clock)
        log.line("play SHORT: asked")
        now += 7
        log.line("touch DOWN 450,1690 device 0 flags 0x0 +0 ms")
        val lines = file.readLines() // the log is still open: a force stop of the app now loses nothing
        assertTrue(lines[0], lines[0].startsWith("==== the test screen opened at "))
        assertEquals(listOf("123000 play SHORT: asked", "123007 touch DOWN 450,1690 device 0 flags 0x0 +0 ms"), lines.drop(1))
        log.line("two\nlines")
        assertEquals("123007 two lines", file.readLines().last())
        log.close()
        TestLog(file, clock).run { line("again"); close() }
        assertEquals(6, file.readLines().size)
        assertEquals(2, file.readLines().count { it.startsWith("====") })
    }

    @Test
    fun `the log - a file that is too large becomes the one old file, and a log that cannot be written stops nothing`() {
        file.writeBytes(ByteArray(TestLog.MOST_BYTES.toInt() + 1) { 'x'.code.toByte() })
        File(file.path + ".old").writeText("older")
        val log = TestLog(file, clock)
        log.line("first")
        log.close()
        assertEquals(TestLog.MOST_BYTES + 1, File(file.path + ".old").length())
        assertEquals(2, file.readLines().size)
        assertNull(log.broken)
        val nowhere = TestLog(File(folder, "no-such-folder/${TestLog.NAME}"), clock)
        nowhere.line("lost")
        assertNotNull(nowhere.broken)
        nowhere.close()
    }

    @Test
    fun `the log - the lines of single touch events have a limit inside one opening of the screen, each other line is always written`() {
        val log = TestLog(file, clock)
        val event = "touch MOVE " + "x".repeat(1_000)
        val most = (TestLog.MOST_DETAIL_BYTES / (event.length + 8)).toInt() + 1 // the first line that is above the limit is still written
        repeat(most + 50) { log.line(event, detail = true) }
        log.line("play LONG: sent")
        log.line(event, detail = true)
        log.close()
        val lines = file.readLines()
        assertEquals("the events up to the limit, the head line, one line that says it, and the line that is not an event", most + 3, lines.size)
        assertEquals(most, lines.count { it.endsWith(event) })
        assertEquals(listOf("123000 ${TestLog.NO_MORE}", "123000 play LONG: sent"), lines.takeLast(2))
        assertTrue(file.length() < TestLog.MOST_DETAIL_BYTES + 4_096)
        TestLog(file, clock).run { line(event, detail = true); close() }
        assertEquals("a new opening of the screen writes events again", "123000 $event", file.readLines().last())
    }
}
