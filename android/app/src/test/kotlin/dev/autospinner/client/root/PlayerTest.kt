package dev.autospinner.client.root

import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.session.Played
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Test E2 of the design: the golden lists with a fake clock and a fake finger, the timing against the deadlines of the list, and everything that ends a touch early. */
class PlayerTest {
    private val ticker = FakeTicker()
    private val list = Golden.plans.first { it.events.size in 60..200 }.events
    private val longest = Golden.plans.last().events
    private val later = Long.MAX_VALUE
    private var screen: () -> Size? = { RootHelper.SCREEN }
    private var player = Player(ticker, { _, _, _ -> true }, { screen() })

    private fun finger(act: (Int, Char) -> Boolean = { _, _ -> true }) = FakeFinger(ticker, act)
    private fun play(finger: FakeFinger, events: List<TouchEvent> = list): Played {
        player = Player(ticker, finger) { screen() }
        return player.play(events, later)
    }

    private fun why(played: Played) = (played as Played.Uncertain).why
    private fun ms(n: Double) = (n * 1_000_000).toLong()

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
            assertEquals(Timing(begin / 1_000_000, begin / 1_000_000 + plan.ms, plan.ms.toLong(), plan.ms * 1_000L, 0, 0, 8_000, 8_000), player.timing)
        }
    }

    @Test
    fun `each event has its own deadline from the DOWN - late wakes do not add up`() {
        ticker.late = { if (it == 4) ms(3.0) else ms(0.7) } // every wake is late, as on the emulator
        val finger = finger()
        val begin = ticker.nanos()
        assertTrue(play(finger, longest) is Played.Sent)
        val lateness = finger.touches.mapIndexed { i, touch -> touch.atNs - begin - longest[i].ms * 1_000_000L }
        assertEquals(0L, lateness[0])
        assertEquals(ms(3.0), lateness[5])
        assertEquals(ms(0.7), lateness[6]) // the wake after the late one is at its own deadline again
        assertTrue(lateness.drop(1).dropLast(1).all { it == ms(0.7) || it == ms(3.0) })
        assertEquals(ms(1.4), lateness.last()) // the UP follows the last MOVE at once: one more wake
        // 523 late wakes: a sum of the delays would be 366 ms
        assertEquals(Timing(begin / 1_000_000, begin / 1_000_000 + 4_177, 4_176, 4_177_400, 3_000, 700, 10_300, 5_700), player.timing) // the gap before a MOVE after the late one: 8 ms less 2.3 ms
        assertEquals(longest.drop(1).dropLast(1).map { begin + it.ms * 1_000_000L }, ticker.waits.dropLast(1)) // the waits are for the deadlines of the list, not for "the last event and a pause"
    }

    @Test
    fun `after a late event the next ones are never closer than half of their pause - no burst, and the result is named late`() {
        ticker.late = { if (it == 4) ms(30.0) else 0 }
        val finger = finger()
        val begin = ticker.nanos()
        val played = play(finger)
        assertTrue(why(played), why(played).startsWith("late: one event was 30.000 ms late"))
        assertEquals(list.size, finger.touches.size) // the whole route, with its UP
        assertFalse(finger.down)
        val gaps = finger.touches.zipWithNext { a, b -> b.atNs - a.atNs }.dropLast(1)
        assertEquals(listOf(ms(8.0), ms(8.0), ms(8.0), ms(8.0), ms(38.0), ms(4.0), ms(4.0), ms(4.0), ms(4.0), ms(4.0), ms(4.0), ms(4.0), ms(6.0), ms(8.0)), gaps.take(14))
        assertTrue(gaps.all { it >= ms(4.0) })
        assertEquals(list.last().ms * 1_000_000L, finger.touches.last().atNs - begin) // and the end is on time again
        assertEquals(listOf(30_000L, 0L, 38_000L, 4_000L), player.timing!!.let { listOf(it.latestUs, it.shortestUs, it.longestUs, it.moveGapUs) })
    }

    @Test
    fun `the smallest gap before a MOVE is its own number - the gap before the UP does not hide it, and the pipe carries it`() {
        // new issue 8 of order 129 round 2: `gaps A to B` always had the gap before the UP as A (each list has its UP at the time of its last MOVE)
        ticker.late = { if (it == 4) ms(3.0) else ms(0.7) }
        val finger = finger()
        assertTrue(play(finger, longest) is Played.Sent)
        val gaps = finger.touches.zipWithNext { a, b -> b.kind to (b.atNs - a.atNs) / 1_000 }
        val times = player.timing!!
        assertEquals(gaps.filter { it.first == 'm' }.minOf { it.second }, times.moveGapUs)
        assertEquals("the UP follows the last MOVE at once", gaps.single { it.first == 'u' }.second, times.shortestUs)
        assertTrue(times.moveGapUs > times.shortestUs)
        val words = times.words().split(' ').map(String::toLong)
        assertEquals(8, words.size)
        assertEquals(times, Timing.of(words))
        assertNull("seven numbers are no answer of this helper", Timing.of(words.dropLast(1)))
    }

    @Test
    fun `sent only on time - one event 8 ms late at most, the whole touch 8 ms longer at most`() {
        fun played(lateNs: Long, upNs: Long): Played {
            val first = ticker.waits.size
            ticker.late = { if (it == first + 4) lateNs else 0 }
            return play(finger { _, kind -> if (kind == 'u') ticker.now += upNs; true })
        }
        assertTrue(played(8_000_000, 0) is Played.Sent)
        assertTrue(why(played(8_001_000, 0)).startsWith("late: one event was 8.001 ms late (the limit is 8 ms)"))
        assertTrue(played(0, 8_000_000) is Played.Sent)
        assertEquals(list.last().ms * 1_000L + 8_000, player.timing!!.realUs)
        val slow = why(played(0, 8_001_000))
        assertTrue(slow, slow.startsWith("late: the touch took ${list.last().ms + 8}.001 ms for a list of ${list.last().ms} ms"))
        assertEquals(0L, player.timing!!.latestUs) // no event was late: only the whole
    }

    @Test
    fun `sent only inside the time that the service allows for a move`() {
        val d = TouchEvent(0, 'd', 90, 1330)
        val full = listOf(d) + (1..606).map { TouchEvent(it * 8, 'm', 90 + it % 2 * 45, 1330) } + TouchEvent(Player.LONGEST_MS, 'u')
        assertEquals(4_850, Player.LONGEST_MS)
        assertEquals(5_000, Player.LAST_MS)
        assertTrue(play(finger(), full) is Played.Sent)
        val over = why(play(finger { _, kind -> if (kind == 'u') ticker.now += 2_000; true }, full))
        assertTrue(over, over.startsWith("late: the touch took 4850.002 ms: more than the 4850 ms that the service allows"))
        assertTrue((play(finger(), full.dropLast(1) + TouchEvent(4_851, 'u')) as Played.NotSent).why.contains("longer than 4850 ms"))
    }

    @Test
    fun `a gap longer than 1 s - UP at the last point, and a fault`() {
        ticker.late = { if (it == 10) 1_000_000_000 else 0 }
        val finger = finger()
        val said = why(play(finger))
        assertTrue(said, said.startsWith("a gap of more than 1 s"))
        assertNull(player.timing)
        assertEquals(12, finger.touches.size) // the DOWN, 10 moves, the UP
        assertEquals(list[10].let { it.x to it.y }, finger.touches.last().let { it.x to it.y })
        assertFalse(finger.down)
    }

    @Test
    fun `a touch that is not complete at the move time of the game gets its UP at once`() {
        ticker.late = { ms(12.0) } // each event takes 16 ms: the 4.2 s of the list become 8 s
        val begin = ticker.nanos()
        val finger = finger()
        val said = why(play(finger, longest))
        assertTrue(said, said.startsWith("the touch took more than 5000 ms"))
        assertFalse(finger.down)
        assertTrue(finger.touches.size < longest.size)
        assertTrue(finger.touches.last().atNs - begin in 5_000_000_000..5_020_000_000)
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
    fun `an Error in a wait also ends with the UP`() {
        val broken = object : Ticker by ticker {
            override fun until(ns: Long) = throw StackOverflowError()
        }
        val finger = finger()
        assertTrue(Player(broken, finger) { RootHelper.SCREEN }.play(list, later) is Played.Uncertain)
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
        assertTrue(Player(ticker, finger) { RootHelper.SCREEN }.play(list, now - 1) is Played.NotSent)
        assertEquals(0, finger.touches.size)
        assertTrue(Player(ticker, finger) { RootHelper.SCREEN }.play(list, now) is Played.Sent)
    }

    @Test
    fun `a list that is not right is refused before the DOWN`() {
        val d = TouchEvent(0, 'd', 90, 1330)
        val m = TouchEvent(8, 'm', 135, 1330)
        val u = TouchEvent(8, 'u')
        fun moves(n: Int, pause: Int) = (1..n).map { m.copy(ms = it * pause) }
        val wrong = mapOf(
            "empty" to emptyList(), "no DOWN" to listOf(m, m, u), "no UP" to listOf(d, m, m), "two DOWNs" to listOf(d, d.copy(ms = 8), m, u), "two UPs" to listOf(d, m, u, u), "UP first" to listOf(u, d, m),
            "only a tap" to listOf(d, u), "another kind" to listOf(d, m.copy(kind = 'k'), u), "back in time" to listOf(d, m, m.copy(ms = 7), u), "UP back in time" to listOf(d, m, u.copy(ms = 7)),
            "DOWN not at 0" to listOf(d.copy(ms = 1), m, u), "longer than the service allows" to listOf(d) + moves(10, 485) + u.copy(ms = 4_851), "a long pause" to listOf(d, m, m.copy(ms = 509), u.copy(ms = 509)),
            "a long pause before the UP" to listOf(d, m, u.copy(ms = 509)), "a MOVE too soon" to listOf(d, m.copy(ms = 7), u), "a second MOVE too soon" to listOf(d, m, m.copy(ms = 15), u.copy(ms = 15)),
            "a burst" to listOf(d) + moves(5_000, 0) + u.copy(ms = 0), "10,000 events" to listOf(d) + moves(9_998, 8) + u.copy(ms = 9_998 * 8),
            "left of the board" to listOf(d, m.copy(x = 89), u), "right" to listOf(d, m.copy(x = 991), u), "above" to listOf(d.copy(y = 1329), m, u), "below" to listOf(d, m.copy(y = 2051), u),
            "the HUD" to listOf(d.copy(x = 540, y = 100), m.copy(x = 540, y = 60), u), "outside the screen" to listOf(d, m.copy(x = 99_999, y = 99_999), u), "a negative point" to listOf(d, m.copy(x = -5), u),
        )
        for ((name, events) in wrong) {
            val finger = finger()
            assertTrue(name, play(finger, events) is Played.NotSent)
            assertEquals(name, 0, finger.touches.size)
        }
        for (right in listOf(listOf(d, m, u), listOf(d, m, u.copy(ms = 508)), listOf(d) + moves(10, 485) + u.copy(ms = 4_850), listOf(d, m.copy(x = 990, y = 2050), u))) assertTrue(play(finger(), right) is Played.Sent)
    }

    @Test
    fun `only on the screen that the board belongs to - the helper reads the size itself`() {
        val asked = ArrayList<Unit>()
        for (size in listOf<() -> Size?>({ Size(2340, 1080) }, { Size(720, 1600) }, { Size(1080, 2339) }, { Size(1440, 3120) }, { Size(0, 0) }, { null }, { throw IllegalStateException("no display service") })) {
            screen = { asked += Unit; size() }
            val finger = finger()
            val played = play(finger)
            assertTrue(played is Played.NotSent && "screen" in played.why)
            assertEquals(0, finger.touches.size)
        }
        assertEquals(7, asked.size) // at each play, not one time at the start
        screen = { RootHelper.SCREEN }
        assertTrue(play(finger()) is Played.Sent)
        assertEquals(Area(90, 1330, 990, 2050) to Size(1080, 2340), RootHelper.BOARD to RootHelper.SCREEN)
    }
}
