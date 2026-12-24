package dev.autospinner.client.test

import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.root.FakeFinger
import dev.autospinner.client.root.FakeTicker
import dev.autospinner.client.root.Player
import dev.autospinner.client.root.RootHelper
import dev.autospinner.client.session.Played
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.security.MessageDigest

/** The two constant lists of the test screen: what they are, and that the real player of the root helper takes them. */
class ListsTest {
    private fun text(events: List<TouchEvent>) = events.joinToString(",") { if (it.kind == 'u') "${it.ms} u" else "${it.ms} ${it.kind} ${it.x} ${it.y}" }
    private fun sha(text: String) = MessageDigest.getInstance("SHA-256").digest(text.encodeToByteArray()).joinToString("") { "%02x".format(it) }.take(16)

    @Test
    fun `the two lists are these and no others - their sizes, their times, their ends, and each event by a checksum`() {
        assertEquals(listOf("SHORT", "LONG"), Lists.entries.map { it.name })
        val short = Lists.SHORT.events
        assertEquals("128 events, 1008 ms", "${short.size} events, ${Lists.SHORT.ms} ms")
        assertEquals("0 d 450 1690,8 m 453 1690,16 m 456 1690", text(short.take(3)))
        assertEquals("1000 m 630 1870,1008 m 630 1870,1008 u", text(short.takeLast(3)))
        assertEquals("ef5cef099491a13d", sha(text(short)))
        val long = Lists.LONG.events
        assertEquals("548 events, 4368 ms", "${long.size} events, ${Lists.LONG.ms} ms")
        assertEquals("0 d 90 1330,8 m 93 1330,16 m 96 1330", text(long.take(3)))
        assertEquals("4360 m 990 2050,4368 m 990 2050,4368 u", text(long.takeLast(3)))
        assertEquals("2bdeef62bf753f93", sha(text(long)))
    }

    @Test
    fun `each list is an L on the board - to the right, then down, from the centre of a cell to the centre of a cell`() {
        for ((list, cells) in listOf(Lists.SHORT to listOf(Cell(2, 2), Cell(3, 2), Cell(3, 3)), Lists.LONG to listOf(Cell(0, 0), Cell(5, 0), Cell(5, 4)))) {
            val points = list.events.dropLast(1)
            val (from, corner, to) = cells
            assertEquals(from.x to from.y, points.first().let { it.x to it.y })
            assertEquals(to.x to to.y, points.last().let { it.x to it.y })
            val turn = points.indexOfFirst { it.x == corner.x && it.y == corner.y }
            assertTrue("${list.name}: the first leg only goes to the right", points.take(turn + 1).zipWithNext().all { (a, b) -> b.y == a.y && b.x == a.x + Lists.STEP_PX })
            assertTrue("${list.name}: the second leg only goes down, then it rests", points.drop(turn).zipWithNext().all { (a, b) -> b.x == a.x && (b.y == a.y + Lists.STEP_PX || (b.y == a.y && a.y == to.y)) })
            assertEquals("${list.name}: the rest at the end", Lists.HOLD + 1, points.count { it.x == to.x && it.y == to.y })
            assertTrue("${list.name}: each point is on the board of the helper", points.all { RootHelper.BOARD.has(it.x, it.y) })
        }
    }

    @Test
    fun `each list moves at once - no rest at the start, so on another screen it is a slow swipe and never a long press`() {
        for (list in Lists.entries) {
            val e = list.events
            assertEquals(list.name, 'd', e[0].kind)
            assertEquals("${list.name}: the first MOVE comes after one pause, at another place", listOf(Lists.PAUSE_MS, e[0].x + Lists.STEP_PX, e[0].y), listOf(e[1].ms, e[1].x, e[1].y))
            val moving = e.dropLast(1 + Lists.HOLD)
            assertTrue("${list.name}: until its end the finger never rests", moving.zipWithNext().all { (a, b) -> a.x != b.x || a.y != b.y })
            assertTrue("${list.name}: 24 pixels (the slop of a long press) are behind it in 64 ms", e.first { it.x - e[0].x >= 24 }.ms <= 64)
        }
    }

    @Test
    fun `the rules of the root helper take both lists - the pause of the tools, the length, the board`() {
        for (list in Lists.entries) {
            assertNull(list.name, Player.whyNot(list.events))
            val steps = list.events.zipWithNext { a, b -> b.ms - a.ms }
            assertTrue("${list.name}: each pause before a MOVE is the one of fast-hold", steps.dropLast(1).all { it == Player.SHORTEST_PAUSE_MS })
            assertEquals("${list.name}: the UP has the time of the last MOVE", 0, steps.last())
            assertTrue(list.ms <= Player.LONGEST_MS)
        }
        assertTrue("about 1 s", Lists.SHORT.ms in 900..1_100)
        assertTrue("about 4.5 s: long enough for a force stop 1 s after the DOWN", Lists.LONG.ms in 4_200..4_600)
    }

    @Test
    fun `the real player of the root helper plays both lists as they are - each event at its place and at its time`() {
        for (list in Lists.entries) {
            val ticker = FakeTicker()
            val finger = FakeFinger(ticker)
            val begin = ticker.nanos()
            val played = Player(ticker, finger) { RootHelper.SCREEN }.play(list.events, Long.MAX_VALUE) as Played.Sent
            assertEquals(list.name, list.ms.toLong(), played.upMs - played.downMs)
            assertEquals(list.name, list.events.size, finger.touches.size)
            assertEquals(list.name, list.events.map { it.ms.toLong() }, finger.touches.map { (it.atNs - begin) / 1_000_000 })
            assertEquals(list.name, list.events.dropLast(1).map { Triple(it.kind, it.x, it.y) }, finger.touches.dropLast(1).map { Triple(it.kind, it.x, it.y) })
            assertEquals("${list.name}: the UP is at the last point", list.events[list.events.size - 2].let { Triple('u', it.x, it.y) }, finger.touches.last().let { Triple(it.kind, it.x, it.y) })
        }
    }

    @Test
    fun `nobody can change a list`() {
        for (list in Lists.entries) {
            @Suppress("UNCHECKED_CAST")
            val events = list.events as MutableList<TouchEvent>
            assertThrows(UnsupportedOperationException::class.java) { events[1] = TouchEvent(8, 'm', 500, 500) }
            assertThrows(UnsupportedOperationException::class.java) { events.add(TouchEvent(9_000, 'm', 500, 500)) }
            assertThrows(UnsupportedOperationException::class.java) { events.clear() }
        }
    }
}
