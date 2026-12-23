package dev.autospinner.client.root

import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.session.Played
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Test E2 of the design: the golden lists with a fake clock and a fake finger, and everything that ends a touch early. */
class PlayerTest {
    private val ticker = FakeTicker()
    private val list = Golden.plans.first { it.events.size in 60..200 }.events
    private val later = Long.MAX_VALUE

    private fun finger(act: (Int, Char) -> Boolean = { _, _ -> true }) = FakeFinger(ticker, act)
    private fun play(finger: FakeFinger, events: List<TouchEvent> = list) = Player(ticker, finger).play(events, RootHelper.BOARD, later)

    @Test
    fun `E2 - every golden list is played in its order, at its points, with its pauses`() {
        assertEquals(24, Golden.plans.size)
        for (plan in Golden.plans) {
            val finger = finger()
            val begin = ticker.nanos()
            val played = play(finger, plan.events) as Played.Sent
            assertEquals(plan.name, plan.events.map { it.ms.toLong() }, finger.touches.map { (it.atNs - begin) / 1_000_000 })
            // the packets that drag.py writes for this list; the touch tool puts its UP at the last point
            val packets = finger.touches.joinToString("") { if (it.kind == 'u') "u 0\nc\n" else "${it.kind} 0 ${it.x} ${it.y} 100\nc\n" }
            assertEquals(plan.name, plan.packets, packets)
            assertEquals(finger.touches[finger.touches.size - 2].let { it.x to it.y }, finger.touches.last().let { it.x to it.y })
            assertEquals(plan.ms.toLong(), played.upMs - played.downMs)
        }
    }

    @Test
    fun `a delay is never made up for`() {
        ticker.late = { if (it == 4) 300_000_000 else 700_000 }
        val finger = finger()
        assertTrue(play(finger) is Played.Sent)
        val gaps = finger.touches.zipWithNext { a, b -> b.atNs - a.atNs }
        val pauses = list.zipWithNext { a, b -> (b.ms - a.ms) * 1_000_000L }
        assertTrue(gaps.zip(pauses).all { (gap, pause) -> gap >= pause })
        assertEquals(308_000_000, gaps[4])
    }

    @Test
    fun `a gap longer than 1 s - UP at the last point, and a fault`() {
        ticker.late = { if (it == 10) 1_000_000_000 else 0 }
        val finger = finger()
        assertTrue(play(finger) is Played.Uncertain)
        assertEquals(12, finger.touches.size) // the DOWN, 10 moves, the UP
        assertEquals(list[10].let { it.x to it.y }, finger.touches.last().let { it.x to it.y })
        assertFalse(finger.down)
    }

    @Test
    fun `small delays do not cut the route - only a touch that is longer than the move time of the game ends early`() {
        ticker.late = { 10_000_000 }
        val slow = finger()
        val long = Golden.plans.last().events.let { all -> all.take(280) + TouchEvent(all[279].ms, 'u') } // more than 2 s late in the end
        assertTrue(play(slow, long) is Played.Sent)
        assertEquals(long.size, slow.touches.size)
        ticker.late = { 60_000_000 }
        val begin = ticker.nanos()
        val endless = finger()
        assertTrue(play(endless, long) is Played.Uncertain)
        assertFalse(endless.down)
        assertTrue(endless.touches.last().atNs - begin in 6_000_000_000..6_100_000_000)
    }

    @Test
    fun `whatever breaks at whatever event - the finger goes up, and it is never called not sent`() {
        for (at in 0 until list.size - 1) for (throws in listOf(false, true)) {
            val finger = finger { i, _ -> if (i != at) true else if (throws) throw IllegalStateException("x") else false }
            assertTrue("event $at", play(finger) is Played.Uncertain)
            assertEquals('u', finger.touches.last().kind)
            assertEquals(1, finger.touches.count { it.kind == 'u' })
            assertEquals(at + 1, finger.touches.size) // nothing after the fault but the UP
        }
    }

    @Test
    fun `an Error in a sleep also ends with the UP`() {
        val broken = object : Ticker by ticker {
            override fun sleep(ms: Long) = throw StackOverflowError()
        }
        val finger = finger()
        assertTrue(Player(broken, finger).play(list, RootHelper.BOARD, later) is Played.Uncertain)
        assertEquals(listOf('d', 'u'), finger.touches.map { it.kind })
    }

    @Test
    fun `an UP that is refused is tried again, and a finger that stays down is said`() {
        var refused = 0
        val second = finger { _, kind -> kind != 'u' || refused++ > 0 }
        assertTrue(play(second) is Played.Sent)
        assertFalse(second.down)
        val never = play(finger { _, kind -> kind != 'u' }) as Played.Uncertain
        assertTrue(never.why, "can still be down" in never.why)
    }

    @Test
    fun `too late - no DOWN`() {
        val finger = finger()
        val now = ticker.nanos() / 1_000_000
        assertTrue(Player(ticker, finger).play(list, RootHelper.BOARD, now - 1) is Played.NotSent)
        assertEquals(0, finger.touches.size)
        assertTrue(Player(ticker, finger).play(list, RootHelper.BOARD, now) is Played.Sent)
    }

    @Test
    fun `a list that is not right is refused before the DOWN`() {
        val d = TouchEvent(0, 'd', 90, 1330)
        val m = TouchEvent(8, 'm', 135, 1330)
        val u = TouchEvent(8, 'u')
        val wrong = mapOf(
            "empty" to emptyList(), "no DOWN" to listOf(m, m, u), "no UP" to listOf(d, m, m), "two DOWNs" to listOf(d, d.copy(ms = 8), m, u), "two UPs" to listOf(d, m, u, u), "UP first" to listOf(u, d, m),
            "only a tap" to listOf(d, u), "another kind" to listOf(d, m.copy(kind = 'k'), u), "back in time" to listOf(d, m, m.copy(ms = 7), u), "UP back in time" to listOf(d, m, u.copy(ms = 7)),
            "DOWN not at 0" to listOf(d.copy(ms = 1), m, u), "longer than 5 s" to listOf(d) + (1..6).map { m.copy(ms = it * 900) } + u.copy(ms = 5_400), "a long pause" to listOf(d, m, m.copy(ms = 1_009), u.copy(ms = 1_009)),
            "left of the board" to listOf(d, m.copy(x = 89), u), "right" to listOf(d, m.copy(x = 991), u), "above" to listOf(d.copy(y = 1329), m, u), "below" to listOf(d, m.copy(y = 2051), u),
        )
        for ((name, events) in wrong) {
            val finger = finger()
            assertTrue(name, play(finger, events) is Played.NotSent)
            assertEquals(name, 0, finger.touches.size)
        }
        assertTrue(play(finger(), listOf(d, m, u)) is Played.Sent)
    }
}
