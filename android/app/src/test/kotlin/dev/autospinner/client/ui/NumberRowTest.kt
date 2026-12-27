package dev.autospinner.client.ui

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.Draft
import dev.autospinner.client.net.FakeService
import dev.autospinner.client.net.Fields
import dev.autospinner.client.net.Json
import dev.autospinner.client.net.Options
import dev.autospinner.client.net.recorded
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.Phase
import dev.autospinner.client.session.Tap
import dev.autospinner.client.session.View
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.concurrent.TimeUnit

/**
 * Work order 173 (issue #167): the row with a number as the panel draws it, and the height of the keys of the panel. The list is the one of the service, recorded (`options_turned.json`). `OptionsTest` has the marks of
 * the row, `TurnedRunesTest` the conversations with the service.
 */
class NumberRowTest {
    @get:Rule val hang: Timeout = Timeout(5, TimeUnit.MINUTES) // for a deadlock only

    private val list = Options.of(Fields.of(Json.parse(ByHand.NUMBER), "answer"))
    private val row = list.wave.single { it.count != null }
    private val at = list.wave.indexOf(row)
    private var now = 0L
    private val clock = object : Clock {
        override fun now() = now
        override fun sleep(ms: Long) = Unit
    }

    private fun panel(draft: Draft) = Presenter(clock).bar(View(Phase.RULES, "x", null, emptyList(), false, 2, false, null, listed = true, panel = draft), Form()).panel!!
    private fun keys(draft: Draft) = panel(draft).rows[at].lines.single().keys

    /** What a key of the row says: its label, if it is bright, and if it is alive. */
    private fun looks(draft: Draft) = keys(draft).map { Triple(it.label, it.on, it.tap != null) }

    @Test
    fun `the row - less, the number, more and 1 turn, dark until he marks it, and bright where it counts`() {
        val off = Draft.of(list, emptyMap())
        assertEquals("First runes turn (\u8F49\u5316)", panel(off).rows[at].title)
        assertNull(panel(off).rows[at].lines.single().part)
        fun four(number: Int, on: Boolean, turn: Boolean) = listOf(Triple("\u2212", false, true), Triple("$number", on, true), Triple("+", false, true), Triple("1 turn", turn, true))
        assertEquals(four(5, false, false), looks(off))
        val more = off.count(row.id, 6)!!
        assertEquals(four(6, true, false), looks(more))
        assertEquals(four(6, false, false), looks(more.tap(row.id, "start:6")!!)) // the mark goes, the number stays
        val turn = off.tap(row.id, "turn")!!
        assertEquals(four(5, true, true), looks(turn))
        // each key sends what it shows
        val taps = keys(turn).map { it.tap }
        assertEquals(listOf(4, 6), listOf(taps[0], taps[2]).map { (it as Tap.Count).also { t -> assertEquals(row.id, t.id) }.number })
        assertEquals(listOf(row.id to "start:5", row.id to "turn"), listOf(taps[1], taps[3]).map { (it as Tap.Mark).let { t -> t.id to t.value } })
        // the ends of the range
        assertEquals(listOf(false, true, true, true), looks(Draft.of(list, mapOf(row.id to "start:1"))).map { it.third })
        assertEquals(listOf(true, true, false, true), looks(Draft.of(list, mapOf(row.id to "start:30"))).map { it.third })
        // the L shapes go alone: the whole row is grey, and it is the other way round too
        assertEquals(List(4) { false }, looks(off.tap("--l-groups", "2")!!).map { it.third })
        assertTrue(panel(more).rows[list.wave.indexOfFirst { it.id == "--l-groups" }].lines.single().keys.all { it.tap == null })
        // each other row is drawn as before
        for ((i, entry) in list.wave.withIndex()) if (i != at) assertEquals(entry.title, entry.lines.map { line -> line.map { it.label } }, panel(off).rows[i].lines.map { line -> line.keys.map { it.label } })
        assertEquals("a line of keys for each line that the list counts", list.wave.sumOf { it.height }, panel(off).rows.sumOf { it.lines.size })
    }

    @Test
    fun `quick taps on less and more count each time - and a double tap on the number or on 1 turn is one tap`() {
        val rest = KeyRest(clock)
        var draft = Draft.of(list, emptyMap())
        fun set() = rest.set(panel(draft).rests)

        /** A click on the key number [i] of the row, as `RulesView` passes it on. */
        fun click(i: Int): Boolean {
            val key = keys(draft)[i]
            if (!rest.takes(panel(draft).keys.indexOfFirst { it.tap is Tap.Count } + i)) return false
            draft = when (val tap = key.tap) {
                is Tap.Count -> draft.count(tap.id, tap.number)!!
                is Tap.Mark -> draft.tap(tap.id, tap.value)!!
                else -> return false
            }
            set()
            return true
        }
        set()
        assertFalse("the panel has just come", click(2))
        now += KeyRest.DEAD_MS
        assertEquals("seven taps in 0.7 s", List(7) { true }, List(7) { now += 100; click(2) })
        assertEquals(12, draft.numbers[row.id])
        assertEquals(listOf(true, true), List(2) { now += 100; click(0) })
        assertEquals("start:10", draft.flags()[row.id])
        assertFalse("the number has changed: a tap on it so soon was meant for something else", click(1))
        now += KeyRest.DEAD_MS
        assertEquals("the mark goes one time, and does not come back with the second tap", listOf(true, false), List(2) { now += 100; click(1) })
        assertTrue(draft.empty)
        now += KeyRest.DEAD_MS
        assertEquals("`1 turn` marks the row one time", listOf(true, false), List(2) { now += 100; click(3) })
        assertEquals("start:10,turn", draft.flags()[row.id])
    }

    @Test
    fun `the number through the whole app - three quick taps, Use, and the set goes to the PC`() {
        val rows = recorded("not_sent")
        val seen = LinkedHashMap<String, Any?>()
        var step = 0
        val object4 = Json.write((Json.parse(ByHand.NUMBER) as Map<*, *>)["options"])
        val title = row.title
        val rig = PaneRig({ _, r ->
            @Suppress("UNCHECKED_CAST")
            Act.Answer(200, if (r.call == "session/start") ByHand.with(rows[0].answer) else if (r.call == "session/rules") ByHand.ruled(r.fields["flags"] as Map<String, String>, "x") else "{}")
        }, get = FakeService.listing(object4))
        rig.user = { bar -> // no assertion here: the machine would go on after it
            val number = bar.panel?.rows?.get(at)?.lines?.single()?.keys?.get(1)
            when {
                rig.views > 30 -> rig.close().also { seen["too many views"] = rig.log.toList() }
                step == 0 && bar.rules?.tap != null -> {
                    step = 1
                    rig.tap(Tap.Rules)
                }
                step == 1 && number != null -> {
                    step = 2
                    seen["the panel comes: no tap in its first half second"] = rig.mark(bar, title, "+")
                    rig.clock.pass(KeyRest.DEAD_MS)
                    seen["first tap"] = rig.mark(bar, title, "+")
                }
                step in 2..3 && number != null -> {
                    step++
                    seen["${number.label} is there, and the next tap comes at once"] = rig.mark(bar, title, "+")
                }
                step == 4 && number != null -> {
                    step = 5
                    seen["the number"] = listOf(number.label, number.on)
                    seen["Use"] = rig.key(bar, "Use")
                }
                step == 5 && bar.panel == null && bar.keys[0].tap == Tap.Plan -> {
                    step = 6
                    rig.close()
                }
            }
        }
        rig.run()
        assertEquals(
            linkedMapOf<String, Any?>(
                "the panel comes: no tap in its first half second" to false, "first tap" to true, "6 is there, and the next tap comes at once" to true, "7 is there, and the next tap comes at once" to true,
                "the number" to listOf("8", true), "Use" to true,
            ),
            seen as Map<String, Any?>,
        )
        assertEquals(listOf<Any?>(mapOf(row.id to "start:8")), rig.service.seen.filter { it.call == "session/rules" }.map { it.fields["flags"] })
        assertEquals("no picture and no touch", listOf(0, 0), listOf(rig.log.count { it == "capture" }, rig.touches))
    }

    @Test
    fun `the height of a key - with the 13 lines of today a tap has 81 pixels, 77 below a note, and no list that the app takes makes it lower than before`() {
        assertEquals(listOf(12, 13, Options.MOST_LINES), listOf(list.wave.size, list.wave.sumOf { it.height }, 14))
        fun line(lines: Int, rows: Int) = listOf(false, true).map { note -> PanelPlace.line(lines, rows, note) }
        assertEquals("today: 13 lines in 12 rows", listOf(81, 77), line(13, 12))
        assertEquals("the longest list: 14 lines", listOf(75, 71), line(14, 13))
        assertEquals("the list of a service from before", listOf(88, 84), line(12, 11))
        // Before: the lines had (1175 - 6 - 80 - 11 * 6) / 12 = 85 pixels, 79 below a note, and a tap counted in the drawn box only, which was 10 pixels lower
        val before = listOf(0, 70).map { note -> (Place.RULES_HEIGHT - 6 - 80 - note - 11 * 6) / 12 - 10 }
        assertEquals(listOf(75, 69), before)
        for (lines in 1..Options.MOST_LINES) for (rows in 1..lines) assertTrue("$lines lines in $rows rows", line(lines, rows).zip(before).all { (now, then) -> now >= then })
        assertEquals("the drawn box: 13 lines, without and with a note", listOf(75, 71), line(13, 12).map { it - 2 * PanelPlace.GAP })
        // the smallest letters of a title fit three times into the lowest line (a line of Roboto has 1.17 times the size of its letters)
        assertTrue(3 * RulesView.SMALLEST * 1.172 <= line(14, 13).min())
        val source = PaneRig.source("RulesView.kt")
        for (used in listOf("HEAD_HEIGHT = PanelPlace.HEAD", "NOTE_HEIGHT = PanelPlace.NOTE", "bottomMargin = PanelPlace.EDGE", "topMargin = if (n == 0) PanelPlace.ROW else 0", "PanelPlace.SIDE, PanelPlace.GAP, PanelPlace.SIDE, PanelPlace.GAP)"))
            assertTrue("the view lays the panel out with these numbers: $used", used in source)
        assertTrue("a key has the whole height of its line and no margin", "}, LinearLayout.LayoutParams(0, LayoutParams.MATCH_PARENT, 1f))" in source && "setMargins" !in source.substringAfter("for (key in line.keys)"))
    }
}
