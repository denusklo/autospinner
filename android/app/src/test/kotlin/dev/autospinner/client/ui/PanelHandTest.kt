package dev.autospinner.client.ui

import android.view.MotionEvent
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.Draft
import dev.autospinner.client.net.Fields
import dev.autospinner.client.net.Json
import dev.autospinner.client.net.LongList
import dev.autospinner.client.net.Options
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.Phase
import dev.autospinner.client.session.View
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.Random
import java.util.concurrent.TimeUnit

/**
 * Work order 178: where the parts of the panel are, and what one finger does on it, in plain numbers ([PanelLines], [PanelHand], [PanelSigns]). `RulesView` draws and asks only these. `ScrollPanelTest` has the same finger in
 * the whole app, with the real rules of the windows.
 */
class PanelHandTest {
    @get:Rule val hang: Timeout = Timeout(5, TimeUnit.MINUTES) // for a deadlock only

    private val presenter = Presenter(object : Clock {
        override fun now() = 0L
        override fun sleep(ms: Long) = Unit
    })
    private fun list(text: String) = Options.of(Fields.of(Json.parse(ByHand.answer(text)), "answer"))
    private fun panel(options: Options, flags: Map<String, String> = emptyMap()) = presenter.bar(View(Phase.RULES, "x", null, emptyList(), false, 2, false, null, listed = true, panel = Draft.of(options, flags)), Form()).panel!!
    private fun long(lines: Int, note: Boolean = false) = panel(list(LongList.of(lines)), if (note) mapOf("--not-here" to "1") else emptyMap()).also { assertEquals(note, it.note != null) }

    /** A finger, a frame of the display each 16 ms, and what the finger did. */
    private class Finger(val hand: PanelHand) {
        var ms = 1_000L
        fun down(x: Int, y: Int) = hand.touch(MotionEvent.ACTION_DOWN, x.toFloat(), y.toFloat(), ms)
        fun move(x: Int, y: Int, after: Long = 16) = hand.touch(MotionEvent.ACTION_MOVE, x.toFloat(), y.toFloat(), run { ms += after; ms })
        fun up(x: Int, y: Int, after: Long = 0) = hand.touch(MotionEvent.ACTION_UP, x.toFloat(), y.toFloat(), run { ms += after; ms })
        fun tap(x: Int, y: Int): Int { down(x, y); return up(x, y, 40) }

        /** A slow drag by [by] pixels, which rests before it ends: the list stands where the finger has left it. */
        fun drag(x: Int, y: Int, by: Int): Int {
            down(x, y)
            for (i in 1..10) move(x, y + by * i / 10)
            return up(x, y + by, 200)
        }
        fun pass(after: Long) = hand.pass(run { ms += after; ms })
    }
    private fun finger(panel: Panel) = Finger(PanelHand().also { it.set(panel) })
    private fun middle(a: Area) = (a.left + a.right) / 2 to (a.top + a.bottom) / 2

    // ---- where the parts are

    @Test
    fun `the height of a key - 81 pixels for lists of 13, 14, 21 and 40 lines, also below a note, and the frame of the window and its fixed parts do not change`() {
        for (lines in listOf(13, 14, 15, 21, 40)) for (note in listOf(false, true)) {
            val panel = long(lines, note)
            val places = PanelLines(panel)
            assertEquals(lines, places.tops.size)
            assertEquals("each key has the whole height of its line", setOf(81), places.keys.map { it.bottom - it.top }.toSet())
            assertEquals(panel.keys.size, places.keys.size)
            assertEquals("no line is above another one", places.tops.zipWithNext().map { (a, b) -> b - a - 81 }.toSet() - setOf(0, PanelPlace.ROW), emptySet<Int>())
            val hand = PanelHand().also { it.set(panel) }
            assertEquals("$lines lines, note: $note: it opens at the top of the list, below the head and the note", listOf(0, if (note) 136 else 80, 0), listOf(hand.offset, hand.top, hand.above))
        }
        assertEquals("the window ends at the bar", listOf(970, 1175, 2145), listOf(Place.RULES_TOP, Place.RULES_HEIGHT, Place.BAR_TOP))
        // the 13 lines of 2026-12-27 are there as they were: all of them at once, with 81 pixels
        val today = finger(long(13)).hand
        assertEquals(listOf(0, 0), listOf(today.above, today.below))
        assertEquals("room for the 13 lines in 12 rows, and 12 pixels are free", 12, PanelPlace.BOTTOM - today.top - PanelLines(long(13)).height)
        assertEquals("below a note one of them is not whole", 1, finger(long(13, note = true)).hand.below)
        assertEquals("the drawn box", 75, PanelPlace.LINE - 2 * PanelPlace.GAP)
        assertTrue("the smallest letters of a title fit three times into a line (a line of Roboto has 1.17 times the size of its letters)", 3 * RulesView.SMALLEST * 1.172 <= PanelPlace.LINE)
        assertEquals("the switch and the text of the head stand side by side", listOf(870, 5, 1070, 75, 818), PanelPlace.NO_GO.let { listOf(it.left, it.top, it.right, it.bottom, PanelPlace.HEAD_WIDTH) })
    }

    @Test
    fun `the keys of a line - side by side over the whole width, a gap between two groups, and no key is narrow`() {
        for (lines in listOf(13, 14, 15, 21, 40)) {
            val panel = long(lines)
            val places = PanelLines(panel)
            var n = 0
            for ((i, line) in panel.rows.flatMap { it.lines }.withIndex()) {
                val keys = List(line.keys.size) { places.keys[n++] }
                assertEquals("the first key begins behind the title, the last one ends at the edge", listOf(274, 1074), listOf(keys.first().left, keys.last().right))
                assertTrue(keys.all { it.top == places.tops[i] })
                assertEquals("a gap stands in front of a new group, and nowhere else", keys.indices.drop(1).map { if (it in line.groups) PanelPlace.APART else 0 }, keys.zipWithNext().map { (a, b) -> b.left - a.right })
                assertTrue("8 keys have 100 pixels each", keys.all { it.right - it.left >= 100 })
                assertTrue(line.keys.size <= Options.MOST_KEYS)
            }
            assertEquals(places.keys.size, n)
        }
        val row = long(15).rows.single { it.title == "Shape alone, 1st batch" }
        assertEquals(listOf(null to listOf("L", "T", "+", "1", "2", "3"), "rune type" to listOf("\u6C34", "\u706B", "\u6728", "\u5149", "\u6697", "\u5FC3")), row.lines.map { it.part to it.keys.map { k -> k.label } })
        assertEquals("one gap, in front of the number", listOf(listOf(3), emptyList()), row.lines.map { it.groups })
    }

    @Test
    fun `what the panel draws - the title of each row, its parts, and at the place of each key its own label in the colour of its state`() {
        // Review 178, L5. What must be there comes from the list of the service and from the marks, not from the panel. [PanelDrawing.faces] is what `RulesView` shows, one view for each
        class Seen(val text: String, val on: Boolean?, val alive: Boolean) // [on] null: the keys for less and more have no mark
        for (lines in listOf(13, 14, 15, 21, 40)) for (flags in listOf(emptyMap(), mapOf("--keep" to "f,g", "--convert" to "start:8,turn"), mapOf((if (lines < 15) "--l-groups" else LongList.SHAPES) to if (lines < 15) "2" else "T,2,w"))) {
            val options = list(LongList.of(lines))
            val draft = Draft.of(options, flags)
            val panel = panel(options, flags)
            val faces = PanelDrawing.faces(panel)
            var y = 0
            var drawn = 0
            for (entry in options.wave) {
                y += 2
                val rows = if (entry.count != null) listOf(entry.choices) else entry.lines
                for ((n, choices) in rows.withIndex()) {
                    val name = "$lines lines, $flags, ${entry.title}, line $n"
                    val here = faces.filter { it.at.top >= y && it.at.bottom <= y + 81 }
                    val (words, keys) = here.partition { it.ground == null }
                    val part = choices.firstOrNull()?.part
                    assertEquals("$name: the title in the first line, then the part", listOfNotNull(entry.title.takeIf { n == 0 }, part), words.map { it.text })
                    assertTrue("$name: beside the keys, one below the other", words.all { it.at.left == 44 && it.at.right == 274 && it.ink == -1 } && words.first().at.top == y && words.last().at.bottom == y + 81 && words.zipWithNext().all { (a, b) -> a.at.bottom == b.at.top })
                    val seen = choices.map { Seen(it.label, draft.marked(entry.id, it.value), draft.takes(entry.id, it.value)) }
                    val number = entry.count?.let { count -> draft.numbers.getValue(entry.id).let { now ->
                        listOf(Seen("\u2212", null, draft.count(entry.id, now - 1) != null), Seen("$now", draft.marked(entry.id, count.value(now)), draft.takes(entry.id, count.value(now))), Seen("+", null, draft.count(entry.id, now + 1) != null))
                    } }.orEmpty()
                    val looks = (number + seen).map { listOf(it.text) + if (it.on == true) listOf(0xFF000000.toInt(), 0xFFFFD54F.toInt(), true) else if (it.alive) listOf(-1, 0xFF1565C0.toInt(), false) else listOf(0xFF888888.toInt(), 0xFF2A2F36.toInt(), false) }
                    assertEquals("$name: label, letters, box, bold", looks, keys.sortedBy { it.at.left }.map { listOf(it.text, it.ink, it.ground, it.bold) })
                    assertTrue("$name: the whole height of the line", keys.all { it.at.top == y && it.at.bottom == y + 81 && it.lines == 2 })
                    drawn += here.size
                    y += 81
                }
            }
            assertEquals("nothing else is drawn", faces.size, drawn)
            // the key that is drawn at a place is the key of a tap there, wherever the list stands
            val f = finger(panel)
            var taps = 0
            for (round in 0..4) {
                for (y in 90..1160 step 27) for (x in 280..1070 step 33) {
                    val key = f.tap(x, y)
                    val at = faces.singleOrNull { it.ground != null && it.at.has(x.toFloat(), (y - 80 + f.hand.offset).toFloat()) }
                    if (key != PanelHand.NONE) assertEquals("$lines lines, $x,$y", at!!.text, panel.keys[key].label).also { taps++ }
                }
                f.drag(500, 1100, -600)
                f.ms += 1_000
            }
            assertTrue("$taps", taps > 4_000)
        }
        // a mark changes the look of its keys and moves nothing
        val options = list(LongList.of(21))
        val (before, after) = listOf(emptyMap(), mapOf("--move-time-ms" to "2500")).map { PanelDrawing.faces(panel(options, it)) }
        assertEquals(before.map { it.at }, after.map { it.at })
        assertEquals("one key looks different, and the shapes stay alive beside it", listOf("2.5 s"), after.filterIndexed { i, face -> face != before[i] }.map { it.text })
    }

    @Test
    fun `the signs - there exactly while something is hidden on that side, with the number of lines, and never on the square of the lamp or on the rows`() {
        val f = finger(long(21))
        val hand = f.hand
        fun signs() = PanelSigns.shapes(hand.top, hand.above, hand.below)
        fun words() = signs().filterIsInstance<Shape.Word>().map { it.text }
        assertEquals("13 of the 21 lines are whole", listOf(0, 8), listOf(hand.above, hand.below))
        assertEquals(listOf("8"), words())
        f.drag(500, 1000, -24 - 90) // 90 pixels up: the first line is gone, and 14 lines are at the lower end
        assertEquals(listOf(90, 2, 7), listOf(hand.offset, hand.above, hand.below))
        assertEquals(listOf("2", "7"), words())
        repeat(4) { f.drag(500, 1100, -1000) }
        assertEquals("the end of the list", listOf(PanelLines(long(21)).height - 1089, 0), listOf(hand.offset, hand.below))
        assertEquals(listOf("${hand.above}"), words())
        // each place of the list: a sign is there when, and only when, a line is not whole
        val g = finger(long(40))
        val lines = PanelLines(long(40))
        val seen = HashSet<Pair<Boolean, Boolean>>()
        for (step in 0..400) {
            val at = g.hand.offset
            val hidden = lines.tops.count { it < at } to lines.tops.count { it + 81 > at + 1089 }
            assertEquals("$at", hidden, g.hand.above to g.hand.below)
            assertEquals("$at", listOf(hidden.first, hidden.second).filter { it > 0 }.map { "$it" }, PanelSigns.shapes(g.hand.top, g.hand.above, g.hand.below).filterIsInstance<Shape.Word>().map { it.text })
            seen += (hidden.first > 0) to (hidden.second > 0)
            g.drag(600, 900, if (step < 200) -37 else 37)
        }
        assertEquals(setOf(false to true, true to true, true to false), seen)
        assertEquals("the 13 lines of today have no sign", emptyList<Shape>(), finger(long(13)).hand.let { PanelSigns.shapes(it.top, it.above, it.below) })
        // where they are: in the column of the lamp, clear of its square, of the head and of the keys, with a note too
        val lamp = Lamp.RULES.y - Place.RULES_TOP
        for (note in listOf(false, true)) for (box in PanelSigns.shapes(PanelPlace.top(note), 12, 34).filterIsInstance<Shape.Box>()) {
            assertTrue(box.left >= 0 && box.right <= PanelPlace.LEFT && box.top >= PanelPlace.top(note) && box.bottom <= PanelPlace.BOTTOM)
            assertTrue("6 pixels or more to the square", box.bottom <= lamp - 6 || box.top >= lamp + Lamp.SIZE + 6)
        }
    }

    // ---- a tap and a drag

    @Test
    fun `a tap never moves the list, also when the finger trembles - and it means the key on which the finger came down`() {
        for (lines in listOf(13, 21, 40)) {
            val panel = long(lines)
            val f = finger(panel)
            val places = PanelLines(panel)
            val random = Random(178)
            val tapped = HashSet<Int>()
            for (round in 0..4) {
                val at = f.hand.offset
                for ((i, key) in places.keys.withIndex()) {
                    val (x, y) = middle(key).let { (x, y) -> x to y - at + f.hand.top }
                    if (y - 40 < f.hand.top || y + 41 > PanelPlace.BOTTOM) continue // not whole on the screen
                    f.down(x, y)
                    repeat(5) { f.move(x + random.nextInt(49) - 24, y + random.nextInt(49) - 24) }
                    assertEquals("key $i", i, f.up(x + random.nextInt(49) - 24, y + random.nextInt(49) - 24))
                    assertEquals("the list stands", listOf(at, false), listOf(f.hand.offset, f.hand.runs))
                    tapped += i
                }
                f.drag(500, 1100, -600)
            }
            assertEquals("each key of the $lines lines can be reached", places.keys.indices.toSet(), tapped)
            assertEquals("the switch in the head has the last number", panel.keys.size, f.tap(970, 40))
            for ((x, y) in listOf(500 to 40, 100 to 500, 20 to 700, 872 to 2, 1078 to 600)) assertEquals("beside a key: $x,$y", PanelHand.NONE, f.tap(x, y))
        }
    }

    @Test
    fun `a drag never marks a key - from each key, in each direction, and also when it comes back to its key`() {
        val panel = long(21)
        for (i in 0..panel.keys.size) for ((dx, dy) in listOf(0 to 25, 0 to -25, 25 to 0, -25 to 0, 30 to 30, 0 to 300, 0 to -700, 400 to 0, 25 to 3)) {
            val f = finger(panel)
            val key = PanelLines(panel).keys.getOrNull(i) // null, the last one: the switch in the head
            while (key != null && key.bottom - f.hand.offset > 1089) f.drag(500, 900, -324)
            val (x, y) = if (key == null) 970 to 40 else middle(key).let { (x, y) -> x to y + 80 - f.hand.offset }
            assertEquals("the control: a tap there", i, f.tap(x, y))
            repeat(2) { // the second time from where the first one has left the list
                f.down(x, y)
                f.move(x + dx, y + dy)
                assertEquals(PanelHand.NONE, f.up(x + dx, y + dy))
                f.pass(5_000)
                f.down(x, y)
                f.move(x + dx, y + dy)
                f.move(x, y)
                f.move(x + 1, y)
                assertEquals("it comes back: $dx,$dy", PanelHand.NONE, f.up(x, y, 300))
                assertFalse(f.hand.runs)
            }
        }
    }

    @Test
    fun `the rows follow a drag that began on them - not one of the head or the note, not beyond an end, and without a jump at its begin`() {
        val f = finger(long(21))
        val most = PanelLines(long(21)).height - 1089
        f.down(500, 900)
        f.move(500, 876)
        assertEquals("24 pixels are still a tap", 0, f.hand.offset)
        f.move(500, 875)
        assertEquals("with one more the list begins to follow", 1, f.hand.offset)
        f.move(500, 800)
        assertEquals(76, f.hand.offset)
        f.move(500, 830)
        assertEquals(46, f.hand.offset)
        f.move(500, 1100)
        assertEquals("not above its first row", 0, f.hand.offset)
        f.move(500, 1090)
        assertEquals("and at an end it turns with the finger at once", 10, f.hand.offset)
        f.move(500, -3_000)
        assertEquals("not below its last one", most, f.hand.offset)
        f.move(500, -2_990)
        assertEquals(most - 10, f.hand.offset)
        f.up(500, -2_990, 300)
        // from a title and from the column of the signs too; not from the head, the switch or the note
        for ((x, y) in listOf(100 to 600, 20 to 600)) assertEquals("$x,$y", most - 10 - 76, f.also { it.drag(x, y, 100); }.hand.offset.also { f.drag(x, 500, -100) })
        for ((x, y) in listOf(300 to 40, 970 to 40)) assertEquals("$x,$y", most - 10, f.also { it.drag(x, y, 500) }.hand.offset)
        val g = finger(long(21, note = true))
        g.drag(500, 100, -90)
        assertEquals("the note", 0, g.hand.offset)
        // a drag to the side moves nothing, and it can go on as one of the rows
        g.down(500, 700)
        g.move(700, 690)
        assertEquals(0, g.hand.offset)
        g.move(700, 640)
        assertEquals(50, g.hand.offset)
        g.up(700, 640, 300)
        // a list that fits does not move at all
        val short = finger(long(13))
        short.drag(500, 900, -500)
        assertEquals(12, 1089 - PanelLines(long(13)).height)
        assertEquals(0, short.hand.offset)
    }

    @Test
    fun `a finger that leaves in a drag lets the list run on - it gets slower and stops, at an end too, and one that rests first leaves it where it is`() {
        val f = finger(long(40))
        val most = PanelLines(long(40)).height - 1089
        fun flick(from: Int, by: Int, steps: Int = 6) {
            f.down(500, from)
            for (i in 1..steps) f.move(500, from + by * i / steps)
            f.up(500, from + by)
        }
        flick(1000, -192) // 2 pixels in a millisecond
        val at = f.hand.offset
        assertEquals("the way of the finger without the 24 pixels of a tap", 168, at)
        assertTrue(f.hand.runs)
        val way = List(40) { f.pass(16); f.hand.offset }
        assertEquals("it never turns", way, way.sorted())
        val steps = way.zipWithNext { a, b -> b - a }
        assertTrue("slower and slower: $steps", steps.zipWithNext().all { (a, b) -> b <= a + 1 })
        assertEquals("2 pixels in a millisecond, less by 0.005 in each: 400 ms and 400 pixels", at + 400, way.last())
        assertFalse(f.hand.runs)
        // an end stops it
        flick(1000, -900)
        f.pass(3_000)
        flick(1000, -900)
        f.pass(3_000)
        assertEquals(listOf(most, false), listOf(f.hand.offset, f.hand.runs))
        flick(200, 900, steps = 3)
        f.pass(100)
        assertTrue(f.hand.runs && f.hand.offset < most - 500)
        f.pass(5_000)
        assertFalse(f.hand.runs)
        // the finger rests: no run
        val rest = f.hand.offset
        f.down(500, 600)
        for (i in 1..6) f.move(500, 600 - 30 * i)
        f.up(500, 420, 101)
        assertEquals(listOf(rest + 156, false), listOf(f.hand.offset, f.hand.runs))
        // a slow end, and one whose touch Android takes away: no run
        f.down(500, 600)
        for (i in 1..20) f.move(500, 600 - 4 * i)
        f.up(500, 520)
        assertFalse(f.hand.runs)
        f.down(500, 600)
        for (i in 1..6) f.move(500, 600 - 60 * i)
        f.hand.touch(MotionEvent.ACTION_CANCEL, 500f, 240f, f.ms)
        assertFalse(f.hand.runs)
    }

    @Test
    fun `a touch that stops a list that runs marks nothing - the list stands under the finger, and the next tap counts again`() {
        val panel = long(40)
        val f = finger(panel)
        for (wait in listOf(0L, 16L, 200L, 380L)) {
            f.down(500, 1000)
            for (n in 1..6) f.move(500, 1000 - 32 * n)
            f.up(500, 808)
            f.pass(wait)
            assertTrue("$wait", f.hand.runs)
            f.down(600, 700)
            val at = f.hand.offset
            assertFalse(f.hand.runs)
            assertEquals("$wait", PanelHand.NONE, f.up(600, 700, 50))
            f.pass(1_000)
            assertEquals("it does not go on", at, f.hand.offset)
            val key = f.tap(600, 700)
            assertTrue("$key", key in panel.keys.indices)
        }
        // the list has stopped by itself, after 400 ms: a finger that was on its way when it still ran marks nothing either, and a later one does. (Nobody has asked the list since the UP: the time alone counts.)
        for ((after, counts) in listOf(400L to false, 649L to false, 650L to true, 5_000L to true)) {
            f.down(500, 1000)
            for (i in 1..6) f.move(500, 1000 - 32 * i)
            f.up(500, 808)
            f.ms += after
            assertEquals("$after ms", counts, f.tap(600, 700) in panel.keys.indices)
            assertTrue("$after ms: the next one counts, now or when the time is over", f.also { it.ms += 250 }.tap(600, 700) in panel.keys.indices)
            f.drag(500, 500, 600) // room for the next one
        }
        // it stopped at an end of the list
        f.down(500, 200)
        for (i in 1..6) f.move(500, 200 + 150 * i)
        f.up(500, 1100)
        while (f.hand.runs) f.pass(16)
        assertEquals(listOf(0, PanelHand.NONE), listOf(f.hand.offset, f.tap(600, 700)))
        f.ms += 250
        assertTrue(f.tap(600, 700) in panel.keys.indices)
        // a drag whose finger rested leaves no time behind it
        f.drag(500, 900, -300)
        assertTrue(f.tap(600, 700) in panel.keys.indices)
    }

    @Test
    fun `a second finger ends the touch - no key gets a mark and the list stands still until all fingers are up`() {
        val panel = long(21)
        for ((moved, at) in listOf(0 to 300, 5 to 300, 124 to 200)) for (first in listOf(MotionEvent.ACTION_POINTER_DOWN, MotionEvent.ACTION_CANCEL)) {
            val f = finger(panel)
            f.drag(500, 900, -324)
            fun second(action: Int) = f.hand.touch(action, 500f, 600f, f.ms)
            f.down(500, 600)
            f.move(500, 600 + moved)
            assertEquals("the control: moved $moved", at, f.hand.offset)
            assertEquals(PanelHand.NONE, second(first))
            f.move(500, 100)
            f.move(700, 1100)
            assertEquals(PanelHand.NONE, second(MotionEvent.ACTION_POINTER_UP))
            f.move(500, 100)
            assertEquals("the last finger leaves", PanelHand.NONE, f.up(500, 600))
            assertEquals("moved $moved", listOf(at, false), listOf(f.hand.offset, f.hand.runs))
            assertTrue("the next touch counts", f.tap(600, 700) in panel.keys.indices)
        }
    }

    @Test
    fun `a slip of the finger on a list that cannot go that way is no run - the next tap counts at once`() {
        // Review 178, L3: 30 pixels in 40 ms. The list "ran" without a way to go, and for 270 ms no tap counted: on each list that fits, and at both ends of a longer one
        fun slip(f: Finger, by: Int) {
            f.down(600, 700)
            for (i in 1..4) f.move(600, 700 + by * i / 4, after = 10)
            f.up(600, 700 + by)
        }
        for (note in listOf(false, true)) for (lines in listOf(13, 40)) for (by in listOf(-30, 30)) for (end in listOf(false, true)) {
            val panel = long(lines, note)
            val f = finger(panel)
            if (end) repeat(6) { f.drag(500, 1000, -800) }
            val at = f.hand.offset
            val room = maxOf(0, PanelLines(panel).height - (PanelPlace.BOTTOM - f.hand.top))
            val name = "$lines lines, note: $note, at the end: $end, a slip by $by"
            slip(f, by)
            val goes = if (by < 0) at < room else at > 0
            assertEquals("$name: it runs exactly when it can go that way", goes && f.hand.offset != (if (by < 0) room else 0), f.hand.runs)
            if (!goes) {
                assertEquals(name, at, f.hand.offset)
                assertTrue("$name: the next tap", f.tap(600, 700) in panel.keys.indices)
            } else {
                assertEquals("$name: the control, a real run: the touch that stops it marks nothing", PanelHand.NONE, f.tap(600, 700))
            }
        }
    }

    // ---- the next view of the panel, and its end

    @Test
    fun `a mark and the switch leave each row where it is on the screen - a note that comes covers a part of the rows, and one that goes leaves its place free`() {
        val options = list(LongList.of(21))
        val f = finger(panel(options))
        f.drag(500, 900, -324)
        assertEquals(300, f.hand.offset)
        /** The first row of pixels of each line, in the window of the panel. */
        fun lines(panel: Panel) = PanelLines(panel).tops.map { it - f.hand.offset + f.hand.top }
        val before = lines(panel(options))
        for (flags in listOf(mapOf("--keep" to "f"), mapOf(LongList.SHAPES to "T,2"), emptyMap())) {
            f.hand.set(panel(options, flags))
            assertEquals("$flags", before, lines(panel(options, flags)))
        }
        val noted = panel(options, mapOf("--not-here" to "1"))
        f.hand.set(noted)
        assertEquals("the note has its place, and no row moved", listOf(136, 356, before), listOf(f.hand.top, f.hand.offset, lines(noted)))
        f.hand.set(panel(options))
        assertEquals("the note went", listOf(136, before), listOf(f.hand.top, lines(panel(options))))
        // at the top and at the end of the list, and with a list that fits: the same
        for (n in listOf(13, 21)) for (way in listOf(0, -3_000)) {
            val g = finger(long(n))
            repeat(3) { g.drag(500, 1000, way) }
            fun rows() = PanelLines(long(n)).tops.map { it - g.hand.offset + g.hand.top }
            val at = rows()
            g.hand.set(long(n, note = true))
            assertEquals("$n lines, $way", at, rows())
            g.hand.set(long(n))
            assertEquals("$n lines, $way", at, rows())
            // and the drag of now goes from there: down to the first row, up to the last one
            repeat(3) { g.drag(500, 900, 3_000) }
            assertEquals(listOf(0, 0), listOf(g.hand.offset, g.hand.above))
            repeat(3) { g.drag(500, 900, -3_000) }
            assertEquals(0, g.hand.below)
        }
    }

    @Test
    fun `the view of a mark comes while the finger is down - a drag goes on, a run goes on, and a tap means the key of its DOWN`() {
        val panel = long(21)
        val f = finger(panel)
        f.down(500, 900)
        f.move(500, 800)
        f.hand.set(panel)
        f.move(500, 700)
        assertEquals(176, f.hand.offset)
        f.move(500, 600)
        f.up(500, 600)
        f.hand.set(panel)
        assertTrue(f.hand.runs)
        f.pass(3_000)
        f.ms += 250
        val key = f.tap(600, 700)
        assertTrue(key in panel.keys.indices)
        f.down(600, 700)
        f.hand.set(panel)
        assertEquals(key, f.up(600, 700))
        // a note that comes while the list runs: it runs on from where it was, and no row jumps
        val g = finger(long(40))
        g.down(500, 1000)
        for (i in 1..6) g.move(500, 1000 - 32 * i)
        g.up(500, 808)
        g.pass(200)
        val at = g.hand.offset
        g.hand.set(long(40, note = true))
        assertEquals(at + 56, g.hand.offset)
        g.pass(200)
        assertEquals("the way of the same run without a note", 168 + 400 + 56, g.hand.offset)
    }

    @Test
    fun `the panel leaves - the list stops, nothing of the touch counts any more, and the panel opens at the top of its list`() {
        val panel = long(21)
        // a finger that is still down, as a tap and as a drag; a list that still runs
        for (way in listOf("tap", "drag", "run")) {
            val f = finger(panel)
            f.drag(500, 900, -324)
            f.down(600, 900)
            if (way != "tap") for (i in 1..6) f.move(600, 900 - 40 * i)
            if (way == "run") f.up(600, 660)
            f.hand.set(null)
            assertEquals(way, listOf(0, false, 0, 0), listOf(f.hand.offset, f.hand.runs, f.hand.above, f.hand.below))
            f.move(600, 300)
            f.pass(100)
            assertEquals(way, listOf(0, PanelHand.NONE), listOf(f.hand.offset, f.up(600, 300)))
            assertEquals("a touch of the shield", PanelHand.NONE, f.tap(600, 700))
            // it comes back while the finger that came down on the shield is still there
            f.down(600, 700)
            f.hand.set(panel)
            assertEquals(way, listOf(0, 80, 8), listOf(f.hand.offset, f.hand.top, f.hand.below))
            f.move(600, 690)
            assertEquals(way, PanelHand.NONE, f.up(600, 700))
            assertEquals(0, f.hand.offset)
            assertTrue("the next one counts", f.tap(600, 700) in panel.keys.indices)
        }
        // a panel with another list is another panel
        val f = finger(long(40))
        f.drag(500, 900, -324)
        f.down(600, 700)
        f.hand.set(panel)
        assertEquals(listOf(0, PanelHand.NONE), listOf(f.hand.offset, f.up(600, 700)))
        // no panel at all: nothing counts, and nothing is thrown
        val none = Finger(PanelHand())
        assertEquals(listOf(PanelHand.NONE, 0, 0), listOf(none.tap(600, 700), none.hand.above, none.hand.below))
        none.drag(600, 700, 300)
        assertEquals(0, none.hand.offset)
    }

    @Test
    fun `a key of which less than the half can be seen takes no tap`() {
        val panel = long(21)
        val f = finger(panel)
        val places = PanelLines(panel)
        fun at(y: Int) = f.tap(500, y).also { assertFalse(f.hand.runs) }
        val line = places.tops[13] // the 14th line: its first pixels are at the lower end of the window
        assertTrue("$line", 80 + line < PanelPlace.BOTTOM)
        assertEquals(PanelHand.NONE, at(80 + line + 1))
        assertEquals("the line above it takes each of its pixels", places.tops[12], places.keys[at(80 + line - PanelPlace.ROW - 1)].top)
        f.drag(500, 900, -24 - 32) // 32 more: 41 or more of its 81 pixels are there
        assertEquals(32, f.hand.offset)
        val seen = PanelPlace.BOTTOM - (80 + line - 32)
        assertTrue("$seen", seen in 41..45)
        assertEquals(line, places.keys[at(80 + line - 32 + 1)].top)
        // and at the upper end
        f.drag(500, 900, -24 - 12)
        assertEquals("44 of 83 pixels are gone: 39 of the 81 are there", PanelHand.NONE, at(80))
        f.drag(500, 900, 24 + 4)
        assertEquals(places.tops[0], places.keys[at(80)].top)
    }

    @Test
    fun `whatever a finger does - a key is tapped exactly by one finger that stays near its DOWN on an open panel that stands, and the list is never beyond its ends`() {
        // 40,000 random touches against the rule in other words: the whole way of the finger, looked at after its end
        val random = Random(178)
        val panel = long(40)
        val places = PanelLines(panel)
        val most = places.height - 1089
        val f = finger(panel)
        var taps = 0
        var drags = 0
        var last = 0L // when the list still ran, as the frames of the display saw it
        repeat(40_000) { n ->
            if (random.nextInt(50) == 0) f.hand.set(null).also { last = 0 }
            if (random.nextInt(3) == 0) f.hand.set(panel)
            repeat(random.nextInt(45)) {
                if (f.hand.runs) last = f.ms
                f.pass(16)
            }
            val ran = f.hand.runs || f.ms - last < 250 // it runs, or it stopped a moment ago
            val between = f.ms - last in 250..266 // the display saw the end one frame late
            if (f.hand.runs) last = 0 // the touch below stops it: it does not stop by itself
            val open = f.hand.above + f.hand.below > 0
            val at = f.hand.offset
            val x = random.nextInt(1080)
            val y = random.nextInt(1175)
            val way = ArrayList<Pair<Int, Int>>()
            f.down(x, y)
            var alone = true
            val near = random.nextInt(2) == 0
            repeat(random.nextInt(6)) {
                val to = if (near) x + random.nextInt(49) - 24 to y + random.nextInt(49) - 24 else x + random.nextInt(600) - 300 to y + random.nextInt(1200) - 600
                way += to
                f.move(to.first, to.second)
                if (random.nextInt(12) == 0) {
                    alone = false
                    f.hand.touch(if (random.nextBoolean()) MotionEvent.ACTION_POINTER_DOWN else MotionEvent.ACTION_CANCEL, 1f, 1f, f.ms)
                }
                assertTrue("$n", f.hand.offset in 0..most)
            }
            val end = way.lastOrNull() ?: (x to y)
            val key = f.up(end.first, end.second)
            val stays = way.all { (a, b) -> a - x in -24..24 && b - y in -24..24 }
            if (key != PanelHand.NONE) {
                taps++
                assertTrue("$n: a tap of a drag, of two fingers, on a list that ran or on no panel", stays && alone && !ran && open)
                assertEquals("$n: the list stands", at, f.hand.offset)
                if (key < places.keys.size) assertTrue("$n: the key under the DOWN", places.keys[key].has(x.toFloat(), (y - 80 + at).toFloat()) && y >= 80) else assertTrue(PanelPlace.NO_GO.has(x.toFloat(), y.toFloat()))
            } else if (stays && alone && !ran && !between && open) {
                val under = if (y in 80 until PanelPlace.BOTTOM) places.keys.firstOrNull { it.has(x.toFloat(), (y - 80 + at).toFloat()) } else null
                val seen = under?.let { minOf(it.bottom - at, 1089) - maxOf(it.top - at, 0) } ?: 0
                assertTrue("$n: a tap on a key that did not count", 2 * seen < 81 && !PanelPlace.NO_GO.has(x.toFloat(), y.toFloat()))
            }
            if (!stays) {
                drags++
                last = 0 // the list is where that finger left it
            }
        }
        assertTrue("$taps taps, $drags drags", taps > 5_000 && drags > 5_000)
    }

    // ---- the head

    @Test
    fun `the head names every mark in the words of the list - and when they do not fit, the first ones and how many more`() {
        val options = list(LongList.of(21))
        val none = panel(options)
        assertEquals("Strategy of wave 2 | counts now: ? | search: Fast\nMarked: nothing", none.headline { true })
        val some = panel(options, mapOf(LongList.SHAPES to "T,2,w"))
        assertEquals("Strategy of wave 2 | counts now: ? | search: Fast\nMarked: Shape alone, 1st batch: T, 2, \u6C34", some.headline { true })
        val marks = linkedMapOf("--first-combos" to "6+", "--keep" to "f,g", "--convert" to "start:8,turn", LongList.MANY to "h,6", "--move-time-ms" to "2500")
        val many = panel(options, marks)
        val all = listOf("Combos, first batch: at least 6", "Never clear: \u706B, \u6728", "First runes turn (\u8F49\u5316): 8, 1 turn", "Move time, at most: 2.5 s", "Many runes of a type: \u5FC3, 6")
        assertEquals("in the order of the list", all, many.marks)
        assertEquals("each marked key is named, and nothing else is", many.rows.count { row -> row.lines.any { line -> line.keys.any { it.on } } }, many.marks.size)
        val front = "Strategy of wave 2 | counts now: ?"
        val asked = ArrayList<String>()
        assertEquals("$front | \u2026\nMarked: +5", many.headline { asked += it; false })
        assertEquals(
            listOf("$front | search: Fast\nMarked: ${all.joinToString(" \u00B7 ")}", "$front | \u2026\nMarked: ${all.joinToString(" \u00B7 ")}") +
                (4 downTo 0).map { n -> "$front | \u2026\nMarked: " + (all.take(n) + "+${5 - n}").joinToString(" \u00B7 ") },
            asked,
        )
        assertEquals("the first text that fits", asked[3], many.headline { it.length <= asked[3].length })
        assertNull("no word of the search is lost in silence", asked.drop(1).firstOrNull { "\u2026" !in it.substringBefore('\n') })
    }
}
