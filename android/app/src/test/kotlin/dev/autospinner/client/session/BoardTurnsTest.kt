package dev.autospinner.client.session

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.FakeService
import dev.autospinner.client.net.HandBoard
import dev.autospinner.client.net.Reading
import dev.autospinner.client.net.Rules
import dev.autospinner.client.net.SetCell
import dev.autospinner.client.net.Settings
import dev.autospinner.client.net.WaveStep
import dev.autospinner.client.net.recorded
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.concurrent.TimeUnit

/**
 * Work order 162: the pane "Board" in the state machine. The key Board, the phase BOARD, the one sender Use, what a plan must count before its path is shown, and how long the runes of the owner live as a
 * proposal. Through the real client and HTTP, as `TurnsTest`. The answers about the board are those of [HandBoard] (written from PROTOCOL-NOTES-BOARD, not recorded).
 *
 * The rig checks in each test: no call and no picture comes in BOARD; the pane is on the screen exactly in BOARD, never beside a path; set cells go only with `plan`, together with the ID of a picture that
 * the service has, never with a new picture, and only while the service is in preview.
 */
class BoardTurnsTest {
    @get:Rule val hang: Timeout = Timeout(10, TimeUnit.MINUTES) // for a deadlock only: no test measures the time

    private val errors = java.util.Collections.synchronizedList(ArrayList<String>())
    private val at31 = Cell(3, 1)
    private val heart = SetCell(at31, 'h', true)

    private val start = { _: View -> Tap.Start(Settings()) }
    private val plan = { _: View -> Tap.Plan }
    private val auto = { _: View -> Tap.Auto }
    private val yes = { _: View -> Tap.Yes }
    private val back = { _: View -> Tap.Back }
    private val go = { v: View -> Tap.Go(v.plan!!.id) }
    private val replan = { v: View -> Tap.Replan(v.plan!!.id) }

    /** The key Board: the view must say that it is alive. */
    private val open = { v: View ->
        assertTrue("Board in ${v.phase}: ${v.text}", v.takes(Button.BOARD))
        BoardTap.Open
    }

    private fun pick(cell: Cell) = { v: View -> BoardTap.Pick(cell).also { assertTrue(v.pane!!.takes(it)) } }

    /** A tap on a type of the pane, for the cell that is selected. */
    private fun type(base: Char) = { v: View -> BoardTap.Type(base).also { assertTrue("$base in ${v.phase}", v.pane!!.takes(it)) } }

    /** The key Use of the bar: it names the set that the pane shows. */
    private val use = { v: View -> BoardTap.Use(v.pane!!.cells) }

    private fun Rig.counts() = listOf(service.calls.size, captures, plays.size)

    /** The field `cells` of each `plan`, in their order; "-": the request had none. */
    private fun Rig.sets() = service.seen.filter { it.call == "plan" }.map { r -> if ("cells" !in r.fields) "-" else (r.fields["cells"] as List<*>).joinToString(" ") { c -> (c as Map<*, *>).let { "${it["cell"]}${it["base"]}${if (it["touch"] == true) "" else "!"}" } } }

    /** The picture that each `plan` names; "new": it brought one. */
    private fun Rig.pictures() = service.seen.filter { it.call == "plan" }.map { it.fields["frame"] ?: "new" }

    /** What the pane shows: the selected cell, the set runes, the proposals. */
    private fun View.shown() = pane!!.let { d -> listOf(d.selected, d.cells.filter { it.cell in d.set }, d.cells.filter { it.cell in d.proposed }) }

    /** A service that gives these answers in this order; no other call may come. "!" = it dies. "..." = it never answers. */
    private fun script(vararg answers: Pair<String, String>, get: (String) -> Act = HandBoard.get(), noGo: Boolean = false, body: Rig.() -> Unit): Rig {
        val rig = Rig(get = get, noGo = NoGo(noGo, {}, { 0L })) { i, r ->
            val (call, text) = answers.getOrElse(i) { "nothing" to "!" }
            if (call != r.call) errors += "call $i: ${r.call}, not $call"
            if (text == "!") Act.Die else if (text == "...") Act.Silence else Act.Answer(200, text)
        }
        return rig.use {
            it.body()
            assertEquals(emptyList<String>(), errors)
            assertEquals(answers.map { a -> a.first }, it.service.calls)
            it
        }
    }

    // ---- the key and the phase

    @Test
    fun `Board counts at rest with a known wave and in the panel of the rules, only while the app has a reading of this wave - and in no other phase`() {
        val seen = LinkedHashMap<Phase, MutableSet<Boolean>>()
        fun Rig.watch() {
            onView = { v ->
                val alive = v.takes(Button.BOARD)
                seen.getOrPut(v.phase) { sortedSetOf() } += alive
                assertEquals("${v.phase}: a key in each view of the session after its start", v.phase !in setOf(Phase.OFF, Phase.STARTING), v.board != null)
                if (!alive) assertFalse("the tap in ${v.phase}", turns.tap(BoardTap.Open)) // where it is alive, the tap itself would count here: the user of the list does it
                else assertNotNull(v.board!!.reading)
            }
        }
        script(
            "session/start" to START, "plan" to REFUSED, "plan" to path(), "ticket" to TICKET, "confirm" to GO_ON, "result" to same(), "plan" to path("p2", listOf("f4")), "session/wave" to step(wave = 2), "session/stop" to "{}",
        ) {
            watch()
            run(start, { v ->
                assertNull("no reading yet: the key is there and dead", v.board!!.reading)
                Tap.Plan
            }, { v ->
                assertEquals(listOf(Phase.IDLE, "unknown_rune", true), listOf(v.phase, v.code, v.takes(Button.BOARD)))
                Tap.Rules
            }, open, back, open, back, plan, { v ->
                assertEquals("a path has a reading too", listOf(Phase.READY, true), listOf(v.phase, v.takes(Button.BOARD)))
                Tap.Go(v.plan!!.id)
            }, { Tap.Wave(WaveStep(next = true)) }, yes, { v ->
                assertEquals("the reading was of the wave before", listOf(Phase.IDLE, 2, false), listOf(v.phase, v.wave, v.takes(Button.BOARD)))
                Tap.End
            })
        }
        // a move without a judgement, and a wave that has changed: nobody knows the board, or it is another one
        script("session/start" to START, "plan" to path(), "ticket" to TICKET, "confirm" to GO_ON, "result" to "!", "session/stop" to "{}") {
            watch()
            run(start, plan, go)
            assertEquals(listOf(Phase.UNSURE, null), last.let { listOf(it.phase, it.board!!.reading) })
        }
        script("session/start" to START, "plan" to HandBoard.refused("wave_step", "The wave changed. Read the enemy, then tap Next wave."), "session/stop" to "{}") {
            watch()
            run(start, plan)
            assertEquals(listOf(Phase.CHANGED, null), last.let { listOf(it.phase, it.board!!.reading) })
        }
        val both = setOf(false, true)
        assertEquals(
            mapOf(
                Phase.OFF to setOf(false), Phase.STARTING to setOf(false), Phase.IDLE to both, Phase.PLANNING to setOf(false), Phase.RULES to setOf(true), Phase.BOARD to setOf(false), Phase.READY to setOf(true),
                Phase.CHECKING to setOf(false), Phase.MOVING to setOf(false), Phase.WATCHING to setOf(false), Phase.ASKING to setOf(false), Phase.STEPPING to setOf(false), Phase.CLOSED to setOf(false), Phase.UNSURE to setOf(false),
                Phase.CHANGED to setOf(false),
            ),
            seen,
        )
    }

    @Test
    fun `a service without the word board - no key in any phase, no tap of the pane counts, no request has set cells, and a reading that comes all the same is not read`() {
        val taps = listOf(BoardTap.Open, BoardTap.Pick(at31), BoardTap.Type('h'), BoardTap.Hold, BoardTap.Remove, BoardTap.Use(emptyList()), BoardTap.Use(listOf(heart)))
        // the recorded conversation of an auto wave, with the service of the recordings: its `health` has no `features`
        val rows = recorded("auto")
        Rig(act = Rig.follow(rows, errors)).use { rig ->
            rig.onView = { v ->
                assertEquals("${v.phase}", listOf(null, false), listOf(v.board, v.takes(Button.BOARD)))
                for (tap in taps) assertFalse("${tap.button} in ${v.phase}", rig.turns.tap(tap))
            }
            rig.run(start, plan, { Tap.Enemy }, yes, auto, { Tap.Wave(WaveStep(next = true)) }, yes, plan)
            assertEquals(emptyList<String>(), errors)
            assertEquals(rows.map { it.call }, rig.service.calls)
        }
        // the service of today with the list of options and without the word: the field `reading` of its refusal is not read
        script("session/start" to START, "plan" to REFUSED, "plan" to path(), "plan" to path("p2"), "session/stop" to "{}", get = FakeService.listing(ByHand.LIST)) {
            onView = { v ->
                assertNull("${v.phase}", v.board)
                for (tap in taps) assertFalse("${tap.button} in ${v.phase}", turns.tap(tap))
            }
            run(start, plan, plan, replan)
            assertEquals(listOf("-", "-", "-"), sets())
            assertEquals(listOf(Phase.READY, emptyList<SetCell>()), last.let { listOf(it.phase, it.plan!!.runes) })
        }
    }

    // ---- the pane

    @Test
    fun `the pane - no picture, no call and no touch while it is open, each tap that is not in its table is dropped, and nothing of it counts before Use`() {
        var before = emptyList<Int>()
        fun everyOther(v: View) = listOf(
            Tap.Start(Settings()), Tap.Plan, Tap.Go(v.plan?.id ?: ""), Tap.Replan(v.plan?.id ?: ""), Tap.Auto, Tap.Wave(WaveStep(true)), Tap.Wave(WaveStep(false)), Tap.Enemy, Tap.Yes, Tap.No, Tap.Stop, Tap.Fold, Tap.Unfold,
            Tap.Rules, Tap.Mark("--first-wave-no", "f"), Tap.Use(emptyMap()), BoardTap.Open, BoardTap.Pick(Cell(6, 0)), BoardTap.Pick(Cell(0, 5)), BoardTap.Type('x'), BoardTap.Type('?'),
        )
        script("session/start" to START, "plan" to REFUSED, "session/stop" to "{}") {
            fun View.others(vararg more: Tap) = (everyOther(this) + more).forEach { assertFalse("${it.button} in $phase", turns.tap(it)) }
            run(start, plan, { v ->
                before = counts()
                // no pane, no tap of it. (Plan, Auto, Next wave, Rules and Board count here: they are in the table of this phase)
                for (tap in listOf(BoardTap.Pick(at31), BoardTap.Type('h'), BoardTap.Hold, BoardTap.Remove, BoardTap.Use(emptyList()), Tap.Clear, Tap.Back)) assertFalse("${tap.button} without a pane", turns.tap(tap))
                BoardTap.Open
            }, { v ->
                assertEquals(listOf(Phase.BOARD, "Board: tap a rune, then its type. Then Use", false, null), listOf(v.phase, v.text, v.look, v.path))
                assertEquals("the first cell of the refusal is selected, and nothing is set", listOf(at31, emptyList<SetCell>(), emptyList<SetCell>()), v.shown())
                v.others(BoardTap.Hold, BoardTap.Remove, BoardTap.Use(listOf(heart))) // no colour on this cell, nothing to take away, and a Use for a set that the pane does not show
                BoardTap.Type('h')
            }, { v ->
                assertEquals("the one unknown rune is set. No `?` is left, so the selection stays", listOf(at31, listOf(heart), emptyList<SetCell>()), v.shown())
                assertEquals("what the PC reads is not changed", null, v.pane!!.reading.base(at31))
                v.others(BoardTap.Use(emptyList()), BoardTap.Use(listOf(heart.copy(touch = false))), BoardTap.Use(listOf(heart.copy(base = 'w'))))
                BoardTap.Hold
            }, { v ->
                assertEquals("Don't touch", listOf(heart.copy(touch = false)), v.pane!!.cells)
                BoardTap.Type('w')
            }, { v ->
                assertEquals("another type for the same cell: the box stays", listOf(SetCell(at31, 'w', false)), v.pane!!.cells)
                BoardTap.Hold
            }, { v ->
                assertEquals(listOf(SetCell(at31, 'w', true)), v.pane!!.cells)
                BoardTap.Remove
            }, { v ->
                assertEquals("Remove: what the PC reads counts again", listOf(at31, emptyList<SetCell>(), emptyList<SetCell>()), v.shown())
                BoardTap.Pick(Cell(0, 0))
            }, { v ->
                assertEquals("a tap on a cell selects it, also one that the PC reads", listOf(Cell(0, 0), emptyList<SetCell>(), emptyList<SetCell>()), v.shown())
                BoardTap.Hold
            }, { v ->
                assertEquals("Don't touch on a rune that the PC reads: its colour goes with it", listOf(SetCell(Cell(0, 0), 'w', false)), v.pane!!.cells)
                BoardTap.Type('f')
            }, { v ->
                assertEquals("the owner can say another colour than the PC; the selection goes to the next `?`", listOf(at31, listOf(SetCell(Cell(0, 0), 'f', false)), emptyList<SetCell>()), v.shown())
                BoardTap.Type('h')
            }, { v ->
                assertEquals(listOf(SetCell(Cell(0, 0), 'f', false), heart), v.pane!!.cells)
                Tap.Clear
            }, { v ->
                assertEquals("Clear takes each mark away", listOf(at31, emptyList<SetCell>(), emptyList<SetCell>()), v.shown())
                BoardTap.Type('g')
            }, back, { v ->
                assertEquals("Back: a rest, and nothing was sent", listOf(Phase.IDLE, "Wave 1", null), listOf(v.phase, v.text, v.pane))
                assertEquals("no call to the PC, no picture, nothing for the finger", before, counts())
                BoardTap.Open
            }, { v ->
                assertEquals("what he only tapped is gone: Back sent nothing, so nothing is kept. The refusal still names the first cell", listOf(at31, emptyList<SetCell>(), emptyList<SetCell>()), v.shown())
                Tap.End
            })
            assertEquals(listOf(Phase.OFF, Phase.STARTING, Phase.IDLE, Phase.PLANNING, Phase.IDLE, Phase.BOARD, Phase.IDLE, Phase.BOARD, Phase.CLOSED), phases)
        }
    }

    @Test
    fun `where the pane opens and where the selection goes - the first cell of the refusal, else the first unknown rune, then the next one, and round the end of the board`() {
        val rows = listOf("?fgldh", "fhw?ll", "gdfwhl", "wwgfdl", "hldgf?")
        fun refused(cells: List<String>, marks: Map<String, String> = emptyMap(), known: List<String> = emptyList()) = HandBoard.refused("unknown_rune", HandBoard.UNKNOWN, cells, HandBoard.reading(rows = rows, marks = marks, known = known))
        fun opens(answer: String, vararg taps: (View) -> Tap, check: (View) -> Unit) = script("session/start" to START, "plan" to answer, "session/stop" to "{}") {
            run(start, plan, open, *taps, { v -> check(v); Tap.End })
        }
        opens(refused(listOf("5,4", "3,1"))) { v -> assertEquals("the FIRST cell that the refusal names", Cell(5, 4), v.pane!!.selected) }
        opens(refused(emptyList())) { v -> assertEquals("no cell is named: the first `?` of the board", Cell(0, 0), v.pane!!.selected) }
        // three unknown runes: three types, and the selection goes round the end of the board
        opens(refused(listOf("3,1")), type('h')) { v -> assertEquals(Cell(5, 4), v.pane!!.selected) }
        opens(refused(listOf("3,1")), type('h'), type('d')) { v -> assertEquals("round the end", Cell(0, 0), v.pane!!.selected) }
        opens(refused(listOf("3,1")), type('h'), type('d'), type('w')) { v ->
            assertEquals("the last one stays selected: another type corrects it", listOf(Cell(0, 0), listOf(SetCell(Cell(0, 0), 'w', true), heart, SetCell(Cell(5, 4), 'd', true))), v.shown().take(2))
            assertEquals("the selection moved two times by a type", 2, v.pane!!.moved)
        }
        // a mark that the PC cannot name is a `?` too, also on a rune whose colour it reads; a named mark is not
        opens(refused(listOf("5,4"), mapOf("2,2" to "?", "1,0" to "frozen")), type('h'), type('w'), type('g')) { v -> assertEquals(Cell(2, 2), v.pane!!.selected) }
        // what the PC remembers is a proposal: the selection passes it, and when nothing else is open the pane opens at the first `?`
        opens(refused(emptyList(), known = listOf(HandBoard.cell("0,0", 'w', null)))) { v -> assertEquals(listOf(at31, emptyList<SetCell>(), listOf(SetCell(Cell(0, 0), 'w', true))), v.shown()) }
        opens(refused(emptyList(), known = listOf("0,0" to 'w', "3,1" to 'h', "5,4" to 'd').map { (c, b) -> HandBoard.cell(c, b, null) })) { v -> assertEquals(Cell(0, 0), v.pane!!.selected) }
        // a board without a `?`: nothing is selected, and no type counts before a cell is
        script("session/start" to START, "plan" to path(), "session/stop" to "{}") {
            run(start, plan, open, { v ->
                assertEquals(listOf(null, emptyList<SetCell>(), emptyList<SetCell>()), v.shown())
                for (tap in listOf(BoardTap.Type('h'), BoardTap.Hold, BoardTap.Remove)) assertFalse("${tap.button}", turns.tap(tap))
                BoardTap.Pick(Cell(2, 3))
            }, type('d'), { v ->
                assertEquals(listOf(Cell(2, 3), listOf(SetCell(Cell(2, 3), 'd', true)), emptyList<SetCell>()), v.shown())
                Tap.End
            })
        }
    }

    // ---- Use, and what the plan counts

    @Test
    fun `one unknown rune - Board, the type, Use - one plan on the picture that the PC has, with the whole set and no new picture, and Go plays it`() {
        script(
            "session/start" to START, "plan" to REFUSED, "plan" to counted(listOf(heart)), "ticket" to TICKET, "confirm" to goOn("set-plan"), "result" to same(), "plan" to path("p2", listOf("f4")), "session/stop" to "{}",
        ) {
            var second: Boolean? = null
            afterTap = { v -> if (v.phase == Phase.BOARD && v.pane!!.cells == listOf(heart)) second = turns.tap(BoardTap.Use(v.pane!!.cells)) }
            run(start, plan, open, type('h'), { v ->
                assertEquals("so far the start and one plan, with one picture", listOf(2, 1, 0), counts())
                BoardTap.Use(v.pane!!.cells)
            }, { v ->
                assertEquals(listOf(Phase.READY, "set-plan", listOf(heart)), listOf(v.phase, v.plan!!.id, v.plan.runes))
                assertEquals("one call, and no picture for it", listOf(3, 1, 0), counts())
                assertEquals("a second tap on Use while the first one waits does not count", false, second)
                Tap.Go(v.plan.id)
            }, { v ->
                assertEquals("the next plan of preview comes by itself, without the runes of the last board", listOf(Phase.READY, "p2", emptyList<SetCell>()), listOf(v.phase, v.plan!!.id, v.plan.runes))
                BoardTap.Open
            }, { v ->
                assertEquals("the move ended the set: nothing is proposed", listOf(null, emptyList<SetCell>(), emptyList<SetCell>()), v.shown())
                Tap.End
            })
            assertEquals(listOf("-", "3,1h", "-"), sets())
            assertEquals(listOf("new", "f1", "f4"), pictures())
            assertEquals(1, plays.size)
            assertEquals(listOf(Phase.OFF, Phase.STARTING, Phase.IDLE, Phase.PLANNING, Phase.IDLE, Phase.BOARD, Phase.PLANNING, Phase.READY, Phase.CHECKING, Phase.MOVING, Phase.WATCHING, Phase.PLANNING, Phase.READY, Phase.BOARD, Phase.CLOSED), phases)
        }
    }

    @Test
    fun `Use sends the whole set one time and drops the plan first, Back gives the same plan - and Clear, then Use, plans without a rune of the owner`() {
        val dark = SetCell(Cell(0, 4), 'd', false)
        script(
            "session/start" to START, "plan" to path(), "plan" to counted(listOf(heart, dark)), "plan" to counted(emptyList(), id = "p3"), "session/stop" to "{}",
        ) {
            onView = { v -> if (v.phase == Phase.PLANNING) assertNull("the plan is dropped BEFORE the call", v.plan) }
            var first = ""
            run(start, plan, { v ->
                first = v.plan!!.id
                BoardTap.Open
            }, { v ->
                assertEquals("the path leaves the screen, and the plan waits", listOf(Phase.BOARD, null, first), listOf(v.phase, v.path, v.plan?.id))
                assertFalse("no Go while the pane is open", turns.tap(Tap.Go(first)))
                Tap.Back
            }, { v ->
                assertEquals("Back: the same plan, with its path and its Go", listOf(Phase.READY, first, true), listOf(v.phase, v.plan?.id, v.path != null && v.takes(Button.GO)))
                assertEquals("nothing was sent for it", listOf(2, 1, 0), counts())
                BoardTap.Open
            }, pick(Cell(0, 4)), type('d'), { BoardTap.Hold }, pick(at31), type('h'), use, { v ->
                assertEquals(listOf(Phase.READY, listOf(heart, dark)), listOf(v.phase, v.plan!!.runes))
                assertFalse("the Go of the old path is dead", turns.tap(Tap.Go(first)))
                BoardTap.Open
            }, { v ->
                assertEquals("the runes that this plan counts are set, not proposed", listOf(listOf(heart, dark), emptyList<SetCell>()), v.shown().drop(1))
                Tap.Clear
            }, use, { v ->
                assertEquals("an ordinary plan again", listOf(Phase.READY, "p3", emptyList<SetCell>()), listOf(v.phase, v.plan!!.id, v.plan.runes))
                Tap.End
            })
            assertEquals("the whole set in the order of the board; after Clear an empty one", listOf("-", "3,1h 0,4d!", ""), sets())
            assertEquals("each Use on the picture of the first plan", listOf("new", "f1", "f1"), pictures())
            assertEquals(listOf(1, 0), listOf(captures, plays.size))
        }
    }

    @Test
    fun `an answer that counts other runes than the ones that were sent gives no path - one is missing, one is more, another colour, another touch, another picture, and runes that nobody sent`() {
        val other = "The PC answered for other runes. Tap Plan again."
        val dark = SetCell(Cell(0, 0), 'd', true)
        for ((name, answer) in listOf(
            "none" to counted(emptyList()), "one more" to counted(listOf(heart, dark)), "another colour" to counted(listOf(heart.copy(base = 'w'))), "another touch" to counted(listOf(heart.copy(touch = false))),
            "another cell" to counted(listOf(SetCell(Cell(3, 2), 'h', true))), "another picture" to counted(listOf(heart), frame = "f9").replace("{\"reading\"", "{\"frame_ids\": [\"f9\"], \"reading\""),
        )) script("session/start" to START, "plan" to REFUSED, "plan" to answer, "plan" to REFUSED, "session/stop" to "{}") {
            run(start, plan, open, type('h'), use, { v ->
                assertEquals(name, listOf(Phase.IDLE, "other_runes", other, other, null, null, true), listOf(v.phase, v.code, v.said, v.text, v.plan, v.path, v.look))
                assertFalse("$name: the reading of that answer is not about his runes", v.takes(Button.BOARD))
                Tap.Plan
            }, open, { v ->
                assertEquals("$name: his runes are kept as a proposal", listOf(at31, emptyList<SetCell>(), listOf(heart)), v.shown())
                Tap.End
            })
            assertEquals(name, listOf("-", "3,1h", "-"), sets())
        }
        // a plan that nobody asked with runes counts one all the same: preview, Re-plan, and auto
        script("session/start" to START, "plan" to counted(listOf(heart)).replace("{\"reading\"", "{\"frame_ids\": [\"f1\"], \"reading\""), "session/stop" to "{}") {
            run(start, plan)
            assertEquals(listOf(Phase.IDLE, "other_runes", null), last.let { listOf(it.phase, it.code, it.plan) })
        }
        script("session/start" to START, "plan" to path(), "plan" to counted(listOf(heart)), "session/stop" to "{}") {
            run(start, plan, replan)
            assertEquals(listOf(Phase.IDLE, "other_runes", null), last.let { listOf(it.phase, it.code, it.plan) })
        }
        script("session/start" to START, "session/wave" to step(mode = "auto-wave", auto = GOES), "plan" to counted(listOf(heart), auto = GOES, kind = null).replace("{\"reading\"", "{\"frame_ids\": [\"f1\"], \"reading\""), "session/stop" to "{}") {
            run(start, auto)
            assertEquals("auto never plays a plan with a rune of the owner", listOf(Phase.IDLE, "other_runes", false, 0), last.let { listOf(it.phase, it.code, it.auto, plays.size) })
        }
    }

    @Test
    fun `a path that comes on a rune that is not touched is not shown - the app looks at the path itself, after Use and after Re-plan`() {
        // A recorded path that comes ONE time on its first cell and one time on its last one: the path of the other tests comes back to both, so a look at the cells between them would find these two as well
        val once = recorded("auto")[1]
        val route = once.fields.texts("path").map(Cell::of).also { all -> check(listOf(all.first(), all.last()).all { end -> all.count { it == end } == 1 }) }
        val off = SetCell(Reading.CELLS.first { it !in route }, 'd', false)
        val sorry = "The path comes on a rune that you set to Don't touch. Tap Plan again."
        fun hold(rune: SetCell) = arrayOf(pick(rune.cell), type(rune.base), { _: View -> BoardTap.Hold })
        // where the finger goes down, where it goes up, and a cell in the middle (review 162, L2: only the middle one had a test)
        for ((name, cell) in listOf("the first cell" to route.first(), "the last cell" to route.last(), "a cell in the middle" to route[route.size / 2])) {
            val on = SetCell(cell, 'h', false)
            val both = listOf(off, on).sortedBy { Reading.CELLS.indexOf(it.cell) }
            script("session/start" to START, "plan" to path(), "plan" to counted(listOf(off), rows = READ, plan = once.answer), "plan" to counted(both, rows = READ, plan = once.answer), "session/stop" to "{}") {
                run(start, plan, open, *hold(off), use, { v ->
                    assertEquals("beside the path: a path as each other one", listOf(Phase.READY, listOf(off)), listOf(v.phase, v.plan!!.runes))
                    BoardTap.Open
                }, *hold(on), use, { v ->
                    assertEquals(name, listOf(Phase.IDLE, "touches_rune", sorry, null, null, true), listOf(v.phase, v.code, v.said, v.plan, v.path, v.look))
                    Tap.End
                })
            }
        }
        // the same runes, touched: the path can come on them
        val on = SetCell(TURN[1].fields.texts("path").first().let(Cell::of), 'h', false)
        script("session/start" to START, "plan" to path(), "plan" to counted(listOf(on.copy(touch = true))), "plan" to counted(listOf(on.copy(touch = true)), id = "p3"), "session/stop" to "{}") {
            run(start, plan, open, pick(on.cell), type('h'), use, replan)
            assertEquals(listOf(Phase.READY, "p3"), last.let { listOf(it.phase, it.plan?.id) })
        }
    }

    @Test
    fun `Re-plan says the whole set of the plan on the screen again - and when there is no other path that plan stays with its runes and its reading`() {
        val none = HandBoard.refused("no_alternative", "There is no other path. The last one is still open.", listOf("5,1"), reading = null)
        script("session/start" to START, "plan" to REFUSED, "plan" to counted(listOf(heart)), "plan" to counted(listOf(heart), id = "p3"), "plan" to none, "plan" to HandBoard.refused("frame_gone", "x", reading = null, again = "new_plan"), "session/stop" to "{}") {
            run(start, plan, open, type('h'), use, replan, { v ->
                assertEquals(listOf(Phase.READY, "p3", listOf(heart)), listOf(v.phase, v.plan?.id, v.plan?.runes))
                Tap.Replan("p3")
            }, { v ->
                assertEquals("no other path: this one stays", listOf(Phase.READY, "p3", listOf(heart), "no_alternative", true), listOf(v.phase, v.plan?.id, v.plan?.runes, v.code, v.takes(Button.BOARD)))
                BoardTap.Open
            }, { v ->
                assertEquals("the pane has the reading and the runes of this plan", listOf(at31, listOf(heart), emptyList<SetCell>()), v.shown())
                Tap.Back
            }, replan, { v ->
                assertEquals("the picture is gone at the PC: the same words as after Use", listOf(Phase.IDLE, "frame_gone", OLD, null), listOf(v.phase, v.code, v.said, v.plan))
                Tap.End
            })
            assertEquals(listOf("-", "3,1h", "3,1h", "3,1h", "3,1h"), sets())
            assertEquals(listOf(null, null, listOf("set-plan"), listOf("set-plan", "p3"), listOf("set-plan", "p3")), service.seen.filter { it.call == "plan" }.map { it.fields["exclude"] })
        }
    }

    @Test
    fun `with the real answers of the service of order 161 - two runes with a mark that nobody names, one more that is not touched, the path, and the GO for it`() {
        val water = SetCell(Cell(2, 2), 'w', true)
        val dark = SetCell(Cell(4, 3), 'd', true)
        val held = SetCell(Cell(0, 0), 'h', false)
        fun real(name: String) = HandBoard.real(name).answer
        script(
            "session/start" to START, "plan" to real("a rune with a mark that nobody names (the check of the cells)"), "plan" to real("set cells, and another unknown rune"), "plan" to real("a plan with set cells"),
            "ticket" to TICKET, "confirm" to real("the GO of a plan with set cells"), "result" to same(), "plan" to real("a rune without a colour of the PC (the reader of the board)").replace("\"f1\"", "\"f4\""), "session/stop" to "{}",
        ) {
            run(start, plan, open, { v ->
                assertEquals("the PC reads the colour and not the mark: this cell is the one to say", listOf(Cell(2, 2), 'w', "?"), listOf(v.pane!!.selected, v.pane!!.reading.base(Cell(2, 2)), v.pane!!.reading.marks[Cell(2, 2)]))
                BoardTap.Type('w')
            }, use, { v ->
                assertEquals(listOf(Phase.IDLE, "unknown_rune", listOf(Cell(4, 3))), listOf(v.phase, v.code, v.cells))
                assertTrue("Tap Board to set it." in dev.autospinner.client.ui.Presenter(clock).bar(v, dev.autospinner.client.ui.Form()).status)
                BoardTap.Open
            }, { v ->
                assertEquals(listOf(Cell(4, 3), listOf(water), emptyList<SetCell>()), v.shown())
                BoardTap.Type('d')
            }, pick(Cell(0, 0)), type('h'), { BoardTap.Hold }, use, { v ->
                assertEquals(listOf(Phase.READY, listOf(held, water, dark)), listOf(v.phase, v.plan!!.runes))
                val bar = dev.autospinner.client.ui.Presenter(clock).bar(v, dev.autospinner.client.ui.Form(noTouch = false)).status
                assertTrue(bar, bar.startsWith("W1 \u00B7 plain | Your runes: 0,0 Heart (not touched); 2,2 Water; 4,3 Dark. Look at the path before Go. ${v.plan.brief}"))
                assertEquals("the line of the service about them is not on the bar a second time", 1, Regex("Your runes").findAll(bar).count())
                assertTrue("the path does not come near the rune that is not touched", held.cell !in v.plan.path)
                Tap.Go(v.plan.id)
            }, { v ->
                assertEquals("the next board has another unknown rune, and nothing of the last one", listOf(Phase.IDLE, "unknown_rune", listOf(Cell(3, 0))), listOf(v.phase, v.code, v.cells))
                BoardTap.Open
            }, { v ->
                assertEquals(listOf(Cell(3, 0), emptyList<SetCell>(), emptyList<SetCell>()), v.shown())
                Tap.End
            })
            assertEquals(listOf("-", "2,2w", "0,0h! 2,2w 4,3d", "-"), sets())
            assertEquals("the GO of the real service was for this plan, and one move was played", 1, plays.size)
        }
        // what the PC remembers from a set that was played, a mark that it names, and a set that comes in auto-wave
        script("session/start" to START, "plan" to real("the same rune again after a played set: a proposal"), "session/stop" to "{}") {
            run(start, plan, open, { v ->
                assertEquals("dashed: Wood, two taps to a path", listOf(Cell(3, 0), emptyList<SetCell>(), listOf(SetCell(Cell(3, 0), 'g', true))), v.shown())
                Tap.End
            })
        }
        fun Rig.bar(v: View) = dev.autospinner.client.ui.Presenter(clock).bar(v, dev.autospinner.client.ui.Form(noTouch = false)).status
        val skull = Cell(4, 1)
        script(
            "session/start" to START, "plan" to real("a skull on a rune that the PC reads: it plays by itself"), "plan" to real("a set cell on a rune with a named mark"), "plan" to real("the same cell with \"Do not touch\""), "session/stop" to "{}",
        ) {
            run(start, plan, open, pick(skull), type('w'), use, { v ->
                // the first plan asked about the enemy icon, so "Enemy read" has the eighth place: the key Board is behind Strategy
                assertEquals("unknown", v.read?.iconRead)
                assertEquals("W1 \u00B7 plain | Look at the game. The PC sees a mark on a rune that you set. Tap Don't touch, or play this turn by hand. Tap Strategy, then Board, to set it.", bar(v))
                BoardTap.Open
            }, { v ->
                assertEquals("the pane opens at that rune, set: Don't touch is the next tap", listOf(skull, listOf(SetCell(skull, 'w', true)), emptyList<SetCell>(), "skull"), v.shown() + v.pane!!.reading.marks[skull])
                BoardTap.Hold
            }, use, { v ->
                assertEquals(listOf(Phase.READY, listOf(SetCell(skull, 'w', false))), listOf(v.phase, v.plan!!.runes))
                assertTrue(bar(v), bar(v).startsWith("W1 \u00B7 plain | Your runes: 4,1 Water (not touched). Look at the path before Go."))
                Tap.End
            })
        }
        // under the green grid no rune of the owner counts, and a mark that the PC does not play at all does not play with Don't touch either: the text says so, and the bar does not send him back to the pane
        script("session/start" to START, "plan" to real("a rune with a mark that nobody names under the green grid"), "plan" to real("set cells under the green grid"), "session/stop" to "{}") {
            run(start, plan, open, type('w'), use, { v ->
                assertEquals("W1 \u00B7 plain | Look at the game. Under the green grid the PC takes no rune that you set. Clear them, then tap Plan.", bar(v))
                Tap.End
            })
        }
        script("session/start" to START, "plan" to real("a frozen rune"), "plan" to real("a frozen rune is not taken with \"Do not touch\" either"), "session/stop" to "{}") {
            run(start, plan, open, type('f'), { BoardTap.Hold }, use, { v ->
                assertEquals(listOf(Phase.IDLE, "owner_cell_mark", listOf(Cell(1, 3))), listOf(v.phase, v.code, v.cells))
                assertEquals("W1 \u00B7 plain | Look at the game. The PC cannot play a rune with this mark. Play this turn by hand.", bar(v))
                Tap.End
            })
        }
    }

    @Test
    fun `a plan without a reading - it is a plan as before the pane, the key Board is grey, and auto plays on - but after a Use it is no path`() {
        // Review 162, M1: the service leaves `reading` out when only its reader for the pane has a fault. Before, the app took no plan at all then
        val bare = ByHand.with(quiet())
        script("session/start" to START, "plan" to REFUSED, "plan" to bare, "plan" to bare.replace(ID, "p2"), "ticket" to TICKET, "confirm" to goOn("p2"), "result" to same(), "plan" to bare.replace("[\"f1\"]", "[\"f4\"]"), "session/stop" to "{}") {
            val grey = { v: View -> assertEquals("${v.phase}: the key is there and dead", listOf(null, false), listOf(v.board!!.reading, v.takes(Button.BOARD))) }
            run(start, plan, plan, { v ->
                assertEquals(listOf(Phase.READY, true), listOf(v.phase, v.path != null))
                grey(v)
                Tap.Replan(v.plan!!.id)
            }, { v ->
                assertEquals(listOf(Phase.READY, "p2"), listOf(v.phase, v.plan!!.id))
                grey(v)
                Tap.Go("p2")
            }, { v ->
                assertEquals("the next path of preview", listOf(Phase.READY, 1), listOf(v.phase, plays.size))
                grey(v)
                Tap.End
            })
        }
        script("session/start" to START, "session/wave" to step(mode = "auto-wave", auto = GOES), "plan" to bare.replace("\"auto\": null", "\"auto\": $GOES"), "ticket" to TICKET, "confirm" to GO_ON, "result" to "!", "session/stop" to "{}") {
            run(start, auto)
            assertEquals("auto plays such a plan", 1, plays.size)
        }
        // with a rune of the owner, and with an empty pane: nothing in the answer says what the PC counted, so there is no path
        val named = bare.replace("\"frame_ids\": [\"f1\"], ", "").also { check(it != bare) }
        for ((first, taps) in listOf(REFUSED to arrayOf(open, type('h'), use), path() to arrayOf(open, use))) script("session/start" to START, "plan" to first, "plan" to named, "session/stop" to "{}") {
            run(start, plan, *taps, { v ->
                assertEquals(listOf(Phase.IDLE, "other_runes", null, null, false), listOf(v.phase, v.code, v.plan, v.path, v.takes(Button.BOARD)))
                Tap.End
            })
        }
    }

    @Test
    fun `the PC is still busy - it says nothing about the board, so the pane opens again and the next Use is one tap`() {
        // Review 162, L4: a Stop cut a plan, and the PC still searches. Before, the reading was gone, and the owner needed a new Plan and its whole search first
        script("session/start" to START, "plan" to REFUSED, "plan" to HandBoard.refused("busy", "The PC is still busy.", reading = null, again = "fresh_frame"), "plan" to counted(listOf(heart)), "session/stop" to "{}") {
            run(start, plan, open, type('h'), use, { v ->
                assertEquals(listOf(Phase.IDLE, "busy", null, true), listOf(v.phase, v.code, v.plan, v.takes(Button.BOARD)))
                BoardTap.Open
            }, { v ->
                assertEquals(listOf(at31, emptyList<SetCell>(), listOf(heart)), v.shown())
                BoardTap.Use(v.pane!!.cells)
            }, { v ->
                assertEquals(listOf(Phase.READY, listOf(heart)), listOf(v.phase, v.plan!!.runes))
                Tap.End
            })
            assertEquals("the same picture, two times", listOf("new", "f1", "f1"), pictures())
        }
    }

    @Test
    fun `the path after a Use or a Yes says so, for the longer rest of the key Go - and no other path does`() {
        script("session/start" to START, "plan" to path(), "plan" to counted(listOf(heart)), "plan" to counted(listOf(heart), id = "p3"), "plan" to counted(emptyList(), id = "p4"), "session/stop" to "{}") {
            run(start, plan, open, pick(at31), type('h'), use, open, back, replan, open, { Tap.Clear }, use)
            assertEquals("Plan, Use, Back from the pane, Re-plan, Use with an empty pane", listOf(false, true, false, false, true), views.filter { it.phase == Phase.READY }.map { it.used })
            assertTrue(views.none { it.used && it.phase != Phase.READY })
        }
        // Yes has the place of Go too, and this one makes a plan (review 162 round 2, R2-L1). The step of Auto was lost, so Plan asks
        script("session/start" to START, "session/wave" to "!", "session/wave" to step(), "plan" to path(), "plan" to path(), "session/stop" to "{}") {
            run(start, auto, plan, { v ->
                assertEquals(listOf(Phase.ASKING, "Still wave 1? Yes makes a plan"), listOf(v.phase, v.text))
                Tap.Yes
            }, replan)
            assertEquals("Yes, Re-plan", listOf(true, false), views.filter { it.phase == Phase.READY }.map { it.used })
            assertTrue(views.none { it.used && it.phase != Phase.READY })
        }
        // Plan after Auto makes the step too, but nobody was asked: the tap before the path was on Plan
        script("session/start" to START, "session/wave" to step(mode = "auto-wave", auto = GOES), "plan" to REFUSED, "session/wave" to step(), "plan" to path(), "session/stop" to "{}") {
            run(start, auto, plan)
            assertEquals("Plan over the step, without a question", listOf(false), views.filter { it.phase == Phase.READY }.map { it.used })
            assertTrue(views.none { it.phase == Phase.ASKING })
        }
    }

    // ---- the proposals

    @Test
    fun `a picture that is gone - no new one is taken, the bar names the two taps, and the runes are proposed and never sent before Use`() {
        script(
            "session/start" to START, "plan" to REFUSED, "plan" to HandBoard.refused("frame_gone", "The PC does not have this picture any more. Plan again.", reading = null, again = "new_plan"),
            "plan" to HandBoard.refused("unknown_rune", HandBoard.UNKNOWN, listOf("3,1"), HandBoard.reading("f2")), "plan" to counted(listOf(heart), frame = "f2"), "session/stop" to "{}",
        ) {
            run(start, plan, open, type('h'), use, { v ->
                assertEquals(listOf(Phase.IDLE, "frame_gone", "The picture is old. Tap Plan, then Board: your runes are kept.", false, false), listOf(v.phase, v.code, v.said, v.look, v.takes(Button.BOARD)))
                assertEquals("no picture came after the first plan", 1, captures)
                Tap.Plan
            }, { v ->
                assertEquals("Plan is an ordinary plan: the proposal is not sent", listOf(Phase.IDLE, "unknown_rune"), listOf(v.phase, v.code))
                BoardTap.Open
            }, { v ->
                assertEquals("dashed: his rune of the last picture. The cell of the refusal is selected", listOf(at31, emptyList<SetCell>(), listOf(heart)), v.shown())
                BoardTap.Use(v.pane!!.cells)
            }, { v ->
                assertEquals(listOf(Phase.READY, listOf(heart)), listOf(v.phase, v.plan!!.runes))
                Tap.End
            })
            assertEquals(listOf("-", "3,1h", "-", "3,1h"), sets())
            assertEquals(listOf("new", "f1", "new", "f2"), pictures())
        }
    }

    @Test
    fun `another unknown rune, or a mark on a set one - the runes stay set, the pane opens at the cell of the refusal, and one tap more says the rest`() {
        val rows = listOf("wfgldh", "fhw?ll", "gdfwh?", "wwgfdl", "hldgfw")
        val dark = SetCell(Cell(5, 2), 'd', true)
        fun refused(code: String, text: String, cells: List<String>, set: List<SetCell>) = HandBoard.refused(code, text, cells, HandBoard.reading(rows = rows, marks = mapOf("5,2" to "frozen"), cells = wire(set)))
        script(
            "session/start" to START, "plan" to refused("unknown_rune", HandBoard.UNKNOWN, listOf("3,1"), emptyList()), "plan" to refused("unknown_rune", HandBoard.UNKNOWN, listOf("5,2"), listOf(heart)),
            "plan" to refused("owner_cell_mark", HandBoard.MARK, listOf("5,2"), listOf(heart, dark)), "plan" to counted(listOf(heart, dark.copy(touch = false)), rows = rows), "session/stop" to "{}",
        ) {
            run(start, plan, open, type('h'), { v ->
                assertEquals("the next `?`, and only one of the two is set", listOf(Cell(5, 2), listOf(heart), emptyList<SetCell>()), v.shown())
                BoardTap.Use(v.pane!!.cells)
            }, { v ->
                assertEquals(listOf(Phase.IDLE, "unknown_rune", listOf(Cell(5, 2))), listOf(v.phase, v.code, v.cells))
                BoardTap.Open
            }, { v ->
                assertEquals("the answer counted the first rune: it is set, not proposed", listOf(Cell(5, 2), listOf(heart), emptyList<SetCell>()), v.shown())
                BoardTap.Type('d')
            }, use, { v ->
                assertEquals(listOf(Phase.IDLE, "owner_cell_mark", HandBoard.MARK, listOf(Cell(5, 2))), listOf(v.phase, v.code, v.said, v.cells))
                BoardTap.Open
            }, { v ->
                assertEquals("open at the cell with the mark: the box is the next tap", listOf(Cell(5, 2), listOf(heart, dark), emptyList<SetCell>()), v.shown())
                BoardTap.Hold
            }, use, { v ->
                assertEquals(listOf(Phase.READY, listOf(heart, dark.copy(touch = false))), listOf(v.phase, v.plan!!.runes))
                Tap.End
            })
            assertEquals(listOf("-", "3,1h", "3,1h 5,2d", "3,1h 5,2d!"), sets())
        }
    }

    @Test
    fun `what the PC remembers is a proposal - it is never sent without Use, a tap settles it, and the runes of the owner stand before it`() {
        val rows = listOf("?fgldh", "fhw?ll", "gdfwhl", "wwgfdl", "hldgf?")
        val known = listOf("0,0" to 'w', "3,1" to 'g', "5,4" to 'd').map { (c, b) -> HandBoard.cell(c, b, null) }
        val refused = HandBoard.refused("unknown_rune", HandBoard.UNKNOWN, listOf("0,0", "3,1", "5,4"), HandBoard.reading(rows = rows, marks = emptyMap(), known = known))
        val water = SetCell(Cell(0, 0), 'w', true)
        val dark = SetCell(Cell(5, 4), 'd', true)
        script("session/start" to START, "plan" to refused, "plan" to refused, "plan" to counted(listOf(water, heart, dark.copy(touch = false)), rows = rows), "session/stop" to "{}") {
            run(start, plan, open, { v ->
                assertEquals(listOf(Cell(0, 0), emptyList<SetCell>(), listOf(water, heart.copy(base = 'g'), dark)), v.shown())
                Tap.Back
            }, plan, open, pick(at31), type('h'), { v ->
                assertEquals("a type settles the proposal of its cell, and only that one", listOf(listOf(heart), listOf(water, dark)), v.shown().drop(1))
                BoardTap.Pick(Cell(5, 4))
            }, { BoardTap.Hold }, { v ->
                assertEquals("so does the box", listOf(listOf(heart, dark.copy(touch = false)), listOf(water)), v.shown().drop(1))
                BoardTap.Use(v.pane!!.cells)
            }, { v ->
                assertEquals("Use sends the set runes and the proposal that is left", listOf(Phase.READY, listOf(water, heart, dark.copy(touch = false))), listOf(v.phase, v.plan!!.runes))
                Tap.End
            })
            assertEquals("two plans went out while the proposals were there, and none had them", listOf("-", "-", "0,0w 3,1h 5,4d!"), sets())
        }
        // his last set was not counted (the picture was gone), and the PC remembers another colour for the same cell: his own word is the one that is proposed
        val wood = HandBoard.refused("unknown_rune", HandBoard.UNKNOWN, listOf("3,1"), HandBoard.reading("f2", known = listOf(HandBoard.cell("3,1", 'g', null))))
        script("session/start" to START, "plan" to REFUSED, "plan" to HandBoard.refused("frame_gone", "x", reading = null, again = "new_plan"), "plan" to wood, "session/stop" to "{}") {
            run(start, plan, open, type('h'), use, plan, open, { v ->
                assertEquals(listOf(at31, emptyList<SetCell>(), listOf(heart)), v.shown())
                Tap.End
            })
        }
        // Remove and Clear take a proposal away; then Use sends no rune
        script("session/start" to START, "plan" to refused, "plan" to refused, "session/stop" to "{}") {
            run(start, plan, open, { BoardTap.Remove }, { v ->
                assertEquals(listOf(emptyList<SetCell>(), listOf(heart.copy(base = 'g'), dark)), v.shown().drop(1))
                Tap.Clear
            }, use)
            assertEquals(listOf("-", ""), sets())
        }
    }

    @Test
    fun `the end of a proposal - a move, the next wave, a new session, and a picture that shows another board`() {
        fun gone(vararg middle: Pair<String, String>, taps: List<(View) -> Tap>, kept: Boolean, name: String, rows: List<String> = HandBoard.ROWS, sent: Boolean = true) = script(
            "session/start" to START, "plan" to REFUSED, "plan" to HandBoard.refused("no_plan", "No path meets the rules of this wave.", reading = HandBoard.reading(cells = wire(listOf(heart)))), *middle,
            "plan" to HandBoard.refused("unknown_rune", HandBoard.UNKNOWN, listOf("3,1"), HandBoard.reading("f8", rows)), "session/stop" to "{}",
        ) {
            if (!sent) played = { Played.NotSent("x") }
            run(start, plan, open, type('h'), use, *taps.toTypedArray(), plan, open, { v ->
                assertEquals(name, listOf(at31, emptyList<SetCell>(), if (kept) listOf(heart) else emptyList()), v.shown())
                Tap.End
            })
        }
        gone(taps = emptyList(), kept = true, name = "the same board: his rune is proposed")
        gone(taps = emptyList(), kept = true, name = "a picture on which the PC reads that rune now, and another one not: the same board", rows = listOf("?fgldh", "fhwhll", "gdfwhl", "wwgfdl", "hldgfw"))
        gone(taps = emptyList(), kept = false, name = "one rune is another one: a hand has played, and the app does not see that", rows = listOf("wfgldh", "fhw?ll", "gdfwhl", "wwgfdl", "hldgff"))
        gone(
            taps = emptyList(), kept = false, name = "the PC reads another colour on the rune that he set and that it could not read then: the hand has moved just this rune (review 162, L3)",
            rows = listOf("wfgldh", "fhwwll", "gdfwhl", "wwgfdl", "hldgfw"),
        )
        gone("session/wave" to step(wave = 2), taps = listOf({ _ -> Tap.Wave(WaveStep(next = true)) }, yes), kept = false, name = "the next wave")
        gone("session/start" to START, taps = listOf(start), kept = false, name = "a new session")
        gone(
            "plan" to path(), "ticket" to TICKET, "confirm" to GO_ON, "result" to same(), "plan" to HandBoard.refused("no_plan", "x", reading = HandBoard.reading("f4")), taps = listOf(plan, go), kept = false,
            name = "a move, also one without a rune of the owner",
        )
        // he corrects a rune that the PC reads: the PC reads the same as before, and that says nothing against his word
        val fire = SetCell(Cell(0, 0), 'f', true)
        script("session/start" to START, "plan" to REFUSED, "plan" to HandBoard.refused("no_plan", "x", reading = HandBoard.reading(cells = wire(listOf(fire)))), "plan" to HandBoard.refused("unknown_rune", HandBoard.UNKNOWN, listOf("3,1"), HandBoard.reading("f8")), "session/stop" to "{}") {
            run(start, plan, open, pick(fire.cell), type('f'), use, plan, open, { v ->
                assertEquals(listOf(at31, emptyList<SetCell>(), listOf(fire)), v.shown())
                Tap.End
            })
        }
        // a move that was NOT played leaves the board as it was, and the runes with it
        gone(
            "plan" to path(), "ticket" to TICKET, "confirm" to GO_ON, "result" to recorded("not_sent")[4].answer, taps = listOf(plan, go), kept = true, name = "nothing was played", sent = false,
        )
    }

    @Test
    fun `the end of a battle, a wave change and a wave that nobody knows - the reading and the runes are gone, and the key Board is grey, also in the panel of the strategy that opens from there`() {
        // work order 157: in these phases the key Strategy opens a panel (OVER and CHANGED: for the next wave; UNSURE: after "Still wave N?"). No reading of this wave is left for the pane there
        val before = arrayOf("session/start" to START, "plan" to REFUSED, "plan" to counted(listOf(heart)), "ticket" to TICKET, "confirm" to goOn("set-plan"))
        val taps = arrayOf(start, plan, open, type('h'), use, go)
        fun Rig.grey(v: View, phase: Phase, ahead: Boolean = false) {
            assertEquals(listOf(phase, ahead, null, true, false), listOf(v.phase, v.ahead, v.board!!.reading, v.takes(if (phase == Phase.RULES) Button.BACK else Button.RULES), v.takes(Button.BOARD)))
            assertFalse("Board in $phase", turns.tap(BoardTap.Open))
        }
        // the move ended the battle
        script(*before, "result" to same().replace("\"battle_over\": false", "\"battle_over\": true").also { check(it != same()) }, "session/stop" to "{}") {
            run(*taps, { v -> grey(v, Phase.OVER); Tap.Rules }, { v -> grey(v, Phase.RULES, ahead = true); Tap.Back }, { v -> grey(v, Phase.OVER); Tap.End })
            assertEquals(1, plays.size)
        }
        // the PC refuses a plan because the battle is over, or because the wave has changed. A reading that comes with it is not of this wave
        for ((code, phase) in mapOf("battle_over" to Phase.OVER, "wave_step" to Phase.CHANGED)) script("session/start" to START, "plan" to REFUSED, "plan" to HandBoard.refused(code, "A text."), "session/stop" to "{}") {
            run(start, plan, plan, { v -> grey(v, phase); Tap.Rules }, { v -> grey(v, Phase.RULES, ahead = true); Tap.End })
        }
        // no judgement of the move: Strategy asks, Yes says "the same wave", and the panel opens. The runes of the board before the move do not come back
        script(*before, "result" to "!", "result" to same(), "session/wave" to step(), "plan" to REFUSED, "session/stop" to "{}") {
            run(*taps, { v -> grey(v, Phase.UNSURE); Tap.Rules }, yes, { v -> grey(v, Phase.RULES); Tap.Back }, { v ->
                assertEquals(listOf(Phase.IDLE, false), listOf(v.phase, v.takes(Button.BOARD)))
                Tap.Plan
            }, open, { v ->
                assertEquals("a new reading, and no proposal", listOf(at31, emptyList<SetCell>(), emptyList<SetCell>()), v.shown())
                Tap.End
            })
        }
    }

    @Test
    fun `the key Board after a fold, after the read of the arena, after an older refusal, and when the PC gives its list again without the word board`() {
        // Review 162, L2: four changes of the code that no test saw
        script("session/start" to START, "plan" to REFUSED, "session/stop" to "{}") {
            run(start, plan, { Tap.Fold }, { v ->
                assertEquals("folded: only the handle", listOf(true, false), listOf(v.folded, v.takes(Button.BOARD)))
                Tap.Unfold
            }, { v ->
                assertEquals("the unfold brings the key back with its reading", listOf(false, true, "f1"), listOf(v.folded, v.takes(Button.BOARD), v.board?.reading?.frame))
                Tap.End
            })
        }
        script("session/start" to START, "plan" to HandBoard.refused("read_defender", "New enemy: read its text, close the dialog, then confirm the read."), "session/wave" to step(), "session/stop" to "{}") {
            run(start, plan, { v ->
                assertEquals("the refusal has a reading of this picture", listOf("unlisted", true), listOf(v.read?.defender, v.takes(Button.BOARD)))
                Tap.Enemy
            }, yes, { v ->
                assertEquals("the service has no picture of before the read: no pane for it", listOf(Phase.IDLE, null, false), listOf(v.phase, v.board!!.reading, v.takes(Button.BOARD)))
                Tap.End
            })
        }
        val rows = listOf("wfgldh", "fhw?ll", "gdfwhl", "wwgfdl", "hldgf?")
        val older = HandBoard.refused("unknown_rune", HandBoard.UNKNOWN, listOf("5,4"), HandBoard.reading(rows = rows))
        script("session/start" to START, "plan" to older, "plan" to HandBoard.refused("no_plan", "No path meets the rules of this wave.", reading = HandBoard.reading("f2", rows)), "session/stop" to "{}") {
            run(start, plan, plan, open, { v ->
                assertEquals("the last refusal names no cell: the first unknown rune, and not the cell of the refusal before", at31, v.pane!!.selected)
                Tap.End
            })
        }
        for (boards in listOf(true, false)) { // the PC service was started again: its list is another one now, and it has the word, or it has it no more
            var asks = 0
            val get = { name: String -> if (name == "health") asks++; (if ((asks < 2) == boards) HandBoard.get() else FakeService.listing(ByHand.LIST))(name) }
            script("session/start" to START, "session/rules" to ByHand.refused("options_changed", ByHand.CHANGED), "session/stop" to "{}", get = get) {
                run(start, { v ->
                    assertEquals(boards, v.board != null)
                    Tap.Rules
                }, { v -> Tap.Use(v.panel!!.flags()) }, { Tap.Rules }, { v ->
                    assertEquals("the panel with the new list, and the key as the new list says", listOf(Phase.RULES, !boards), listOf(v.phase, v.board != null))
                    Tap.End
                })
            }
        }
    }

    // ---- auto, the wave and the lost answer

    @Test
    fun `in auto at rest Use makes the wave step to preview first - and the tap on Auto after it is a plan without the runes`() {
        script(
            "session/start" to START, "session/wave" to step(mode = "auto-wave", auto = GOES), "plan" to HandBoard.refused("unknown_rune", HandBoard.UNKNOWN, listOf("3,1"), auto = "{\"may_continue\": false, \"reason\": \"x\"}"),
            "session/wave" to step(), "plan" to counted(listOf(heart)), "session/wave" to step(mode = "auto-wave", auto = GOES), "plan" to "!", "session/stop" to "{}",
        ) {
            run(start, auto, { v ->
                assertEquals("auto stopped at the unknown rune, and Board is alive", listOf(Phase.IDLE, "unknown_rune", false, true), listOf(v.phase, v.code, v.auto, v.takes(Button.BOARD)))
                BoardTap.Open
            }, { v ->
                for (tap in listOf(Tap.Auto, Tap.Plan, Tap.Yes)) assertFalse("auto never starts from the pane: ${tap.button}", turns.tap(tap))
                BoardTap.Type('h')
            }, use, { v ->
                assertEquals(listOf(Phase.READY, listOf(heart), false), listOf(v.phase, v.plan!!.runes, v.auto))
                assertEquals("preview: the plan waits for Go, and nothing was played", 0, plays.size)
                Tap.Auto
            })
            assertEquals(listOf("same preview"), service.seen.filter { it.call == "session/wave" }.drop(1).take(1).map { "${it.fields["step"]} ${it.fields["mode"]}" })
            assertEquals("the step of the tap on Auto carries no rune, and neither does its plan", listOf("-", "3,1h", "-"), sets())
        }
    }

    @Test
    fun `nobody knows the mode or the rules - Use asks first as Plan does, and the runes are kept`() {
        // the step to preview gets no answer: the mode is not known. The next Use asks, and only Yes sends the runes
        script(
            "session/start" to START, "session/wave" to step(mode = "auto-wave", auto = GOES), "plan" to REFUSED, "session/wave" to "!", "session/wave" to step(), "plan" to counted(listOf(heart)), "session/stop" to "{}",
        ) {
            run(start, auto, open, type('h'), use, { v ->
                assertEquals(listOf(Phase.IDLE, "no_connection", true), listOf(v.phase, v.code, v.takes(Button.BOARD)))
                BoardTap.Open
            }, { v ->
                assertEquals("no answer counted his rune yet", listOf(at31, emptyList<SetCell>(), listOf(heart)), v.shown())
                BoardTap.Use(v.pane!!.cells)
            }, { v ->
                assertEquals(listOf(Phase.ASKING, "Still wave 1? Yes makes a plan", true), listOf(v.phase, v.text, v.look))
                Tap.Yes
            }, { v ->
                assertEquals(listOf(Phase.READY, listOf(heart)), listOf(v.phase, v.plan!!.runes))
                Tap.End
            })
            assertEquals(listOf("-", "3,1h"), sets())
        }
        // the rules are not known: the app asks for them, shows them and stops. No plan follows, and the runes are kept
        script("session/start" to START, "plan" to REFUSED, "session/rules" to "!", "session/rules" to ByHand.ruled(emptyMap(), "plain"), "session/stop" to "{}") {
            run(start, plan, { Tap.Rules }, { v -> Tap.Use(v.panel!!.flags()) }, open, type('h'), use, { v ->
                assertEquals(listOf(Phase.IDLE, Rules("plain", false), false, null), listOf(v.phase, v.rules, v.unknown, v.plan))
                BoardTap.Open
            }, { v ->
                assertEquals(listOf(at31, emptyList<SetCell>(), listOf(heart)), v.shown())
                Tap.End
            })
            assertEquals("the runes were not sent", listOf("-"), sets())
        }
    }

    @Test
    fun `a lost answer and a Stop - nothing is sent again, the runes are a proposal, and the next Use is a tap of the owner`() {
        script("session/start" to START, "plan" to REFUSED, "plan" to "!", "plan" to counted(listOf(heart)), "session/stop" to "{}") {
            run(start, plan, open, type('h'), use, { v ->
                assertEquals(listOf(Phase.IDLE, "no_connection", null, true), listOf(v.phase, v.code, v.plan, v.takes(Button.BOARD)))
                assertEquals("one plan with the runes, and none after it", listOf("-", "3,1h"), sets())
                BoardTap.Open
            }, { v ->
                assertEquals(listOf(at31, emptyList<SetCell>(), listOf(heart)), v.shown())
                BoardTap.Use(v.pane!!.cells)
            }, { v ->
                assertEquals(listOf(Phase.READY, listOf(heart)), listOf(v.phase, v.plan!!.runes))
                Tap.End
            })
            assertEquals(1, captures)
        }
        lateinit var rig: Rig
        rig = Rig(get = HandBoard.get()) { i, r ->
            when {
                r.call == "session/start" -> Act.Answer(200, START)
                r.call == "plan" && "cells" in r.fields -> Act.Silence.also { rig.turns.tap(Tap.Stop) }
                r.call == "plan" -> Act.Answer(200, REFUSED)
                else -> Act.Answer(200, "{}")
            }
        }
        rig.use {
            it.run(start, plan, open, type('h'), use, { v ->
                assertEquals(listOf(Phase.IDLE, "Stopped", true), listOf(v.phase, v.text, v.takes(Button.BOARD)))
                Tap.End
            })
            assertEquals(listOf("-", "3,1h"), it.sets())
        }
    }

    @Test
    fun `the PC wants new pictures after a Use - they are taken, the path that comes with them is not shown, and the runes wait for another Use`() {
        // a board with GO and END marks behind the unknown rune: the tools want five pictures. Set cells cannot go with new pictures (the notes, section 3), so the answer to them is not the one of the Use
        val need = "{\"need\": {\"frames\": 5, \"gap_ms\": 200}, \"auto\": null}"
        val again = "The PC needed new pictures. Tap Board, then Use: your runes are kept."
        for ((name, answer) in listOf("a plan" to path(frames = List(5) { "f${it + 2}" }), "a refusal" to HandBoard.refused("unknown_rune", HandBoard.UNKNOWN, listOf("3,1"), HandBoard.reading("f2")))) {
            script("session/start" to START, "plan" to REFUSED, "plan" to need, "plan" to answer, "plan" to counted(listOf(heart), frame = "f2"), "session/stop" to "{}") {
                run(start, plan, open, type('h'), use, { v ->
                    assertEquals(name, if (name == "a plan") listOf(Phase.IDLE, "new_pictures", again, null) else listOf(Phase.IDLE, "unknown_rune", HandBoard.UNKNOWN, null), listOf(v.phase, v.code, v.said, v.plan))
                    BoardTap.Open
                }, { v ->
                    assertEquals(name, listOf(emptyList<SetCell>(), listOf(heart)), v.shown().drop(1))
                    BoardTap.Use(v.pane!!.cells)
                }, { v ->
                    assertEquals(name, listOf(Phase.READY, listOf(heart)), listOf(v.phase, v.plan!!.runes))
                    Tap.End
                })
                assertEquals(name, listOf("-", "3,1h", "-", "3,1h"), sets())
                assertEquals("the second Use names the new pictures", listOf("new", "f1", "new", "f2"), pictures())
                assertEquals(6, captures)
            }
        }
    }

    @Test
    fun `a live picture that shows another board - the reading is gone with it, and the next plan brings a new one`() {
        val changed = "{\"go\": false, \"refused\": {\"code\": \"board_changed\", \"text\": \"x\", \"cells\": [\"0,0\"], \"again\": \"new_plan\", \"phone\": \"The board changed. Plan again.\"}, \"auto\": null}"
        script("session/start" to START, "plan" to REFUSED, "plan" to counted(listOf(heart)), "ticket" to TICKET, "confirm" to changed, "session/stop" to "{}") {
            run(start, plan, open, type('h'), use, go, { v ->
                assertEquals(listOf(Phase.IDLE, "board_changed", null, false), listOf(v.phase, v.code, v.plan, v.takes(Button.BOARD)))
                Tap.End
            })
            assertEquals(0, plays.size)
        }
        // another refusal of the live picture says nothing against the reading: the owner can look at the runes, and set the one that it names
        val unknown = changed.replace("board_changed", "unknown_rune").replace("0,0", "2,2").replace("new_plan", "look")
        script("session/start" to START, "plan" to path(), "ticket" to TICKET, "confirm" to unknown, "session/stop" to "{}") {
            run(start, plan, go, open, { v ->
                assertEquals(Cell(2, 2), v.pane!!.selected)
                Tap.End
            })
        }
    }

    @Test
    fun `from the panel of the rules - its marks go as with Back, nothing is sent, and Back from the pane is a rest or the path`() {
        script("session/start" to START, "plan" to path(), "session/stop" to "{}") {
            run(start, plan, { Tap.Rules }, { Tap.Mark("--first-wave-no", "f") }, { v ->
                assertTrue("Board is alive in the panel of the rules", v.takes(Button.BOARD))
                BoardTap.Open
            }, { v ->
                assertEquals(listOf(Phase.BOARD, null, Rules("plain", false)), listOf(v.phase, v.panel, v.rules))
                assertFalse("no tap of the panel counts any more", turns.tap(Tap.Use(mapOf("--first-wave-no" to "f"))))
                Tap.Back
            }, { v ->
                assertEquals("the path that waited for Go is back", listOf(Phase.READY, true), listOf(v.phase, v.path != null))
                Tap.Rules
            }, { v ->
                assertTrue("the panel begins with the rules of the service again", v.panel!!.empty)
                Tap.End
            })
        }
    }

    @Test
    fun `the switch no Go - a tap on Use never plays, a path with a rune of the owner waits for Go and says so, and Re-plan keeps it that way`() {
        fun clean(answer: String) = answer.replaceFirst("{", "{\"infos\": [], ") // the PC says that no line only informs
        val bare = clean(counted(emptyList(), "empty")) // Use without a rune: what the PC reads. No line of the PC stops it, and it is still no tap on Plan
        script(
            "session/start" to START, "plan" to REFUSED, "plan" to clean(counted(listOf(heart), "one")), "plan" to clean(counted(listOf(heart), "two")), "ticket" to TICKET, "confirm" to goOn("two"), "result" to same(),
            "plan" to clean(path("next", listOf("f4"))), "plan" to bare.replace("\"frame\": \"f1\"", "\"frame\": \"f4\""), "ticket" to TICKET, "confirm" to goOn("empty"), "result" to same(), "plan" to clean(path("last", listOf("f4"))),
            "session/stop" to "{}", noGo = true,
        ) {
            fun waits(moves: Int, why: WhyGo?) = { v: View ->
                assertEquals("${v.text}", listOf(Phase.READY, why, moves), listOf(v.phase, v.go.why, plays.size))
                for (tap in listOf(Tap.Plan) + listOfNotNull(Tap.Go(v.plan!!.id, byPlan = true).takeIf { why != null })) assertFalse("${tap.button}", turns.tap(tap))
            }
            run(start, plan, open, type('h'), use, { v ->
                waits(0, WhyGo.RUNES)(v)
                Tap.Replan(v.plan!!.id)
            }, { v ->
                waits(0, WhyGo.RUNES)(v)
                Tap.Go(v.plan!!.id)
            }, { v ->
                waits(1, null)(v) // the next path: a new board, and no rune of his
                BoardTap.Open
            }, use, { v ->
                waits(1, null)(v)
                Tap.Go(v.plan!!.id, byPlan = true) // the key Plan
            }, { v ->
                waits(2, null)(v)
                Tap.End
            })
        }
    }

    private companion object {
        val TURN = recorded("uncertain") // start, plan, ticket, confirm, result (not settled), result (settled), stop
        val START = ByHand.with(TURN[0].answer)
        val TICKET = TURN[2].answer
        val GO_ON = TURN[3].answer
        val ID = TURN[1].fields.text("plan")
        const val GOES = """{"may_continue": true, "reason": null}"""
        const val OLD = "The picture is old. Tap Plan, then Board: your runes are kept."

        /** The refusal of a plan on a new picture: the PC cannot read the rune on 3,1. */
        val REFUSED = HandBoard.refused("unknown_rune", HandBoard.UNKNOWN, listOf("3,1"))

        /** Rows without a `?`. */
        val READ = listOf("wfgldh", "fhwhll", "gdfwhl", "wwgfdl", "hldgfw")

        fun wire(set: List<SetCell>) = set.map { HandBoard.cell("${it.cell.column},${it.cell.row}", it.base, it.touch) }

        private fun quiet(plan: String = TURN[1].answer) = plan.replace(Regex("\"warnings\": \\[.*?]"), "\"warnings\": []").also { check(it != plan) } // without the question about the enemy icon

        /** The recorded plan on the new pictures [frames], with a reading of a board that the PC reads whole. */
        fun path(id: String = ID, frames: List<String> = listOf("f1")) =
            HandBoard.with(ByHand.with(quiet().replace(ID, id).replace("[\"f1\"]", frames.joinToString("\", \"", "[\"", "\"]"))), HandBoard.reading(frames[0], READ, emptyMap()))

        /** The plan that answers a Use or a Re-plan: on the picture that the request named, so without `frame_ids`. It counts the runes [set]. [plan]: another recorded plan with its own path. */
        fun counted(set: List<SetCell>, id: String = "set-plan", frame: String = "f1", kind: String? = "owner_cells", rows: List<String> = HandBoard.ROWS, auto: String = "null", plan: String = TURN[1].answer): String {
            val lines = "\"Your runes: ${set.joinToString("; ") { "${it.cell.column},${it.cell.row} ${it.base}" }}.\""
            val answer = quiet(plan).replace("\"frame_ids\": [\"f1\"], ", "").replace(ID, id).replace("\"auto\": null", "\"auto\": $auto").let { if (set.isEmpty()) it else it.replace("\"warnings\": []", "\"warnings\": [$lines]") }
            check("frame_ids" !in answer)
            return HandBoard.with(ByHand.with(if (kind == null || set.isEmpty()) answer else "{\"first_live_kind\": \"$kind\", " + answer.drop(1)), HandBoard.reading(frame, rows, emptyMap(), wire(set)))
        }

        fun goOn(id: String) = GO_ON.replace(ID, id)

        /** The judgement of a move: the same wave, settled, and the picture f4 for the next plan. */
        fun same() = ByHand.with(TURN[5].answer)

        fun step(wave: Int = 1, mode: String = "preview", auto: String = "null") = """{"wave": $wave, "mode": "$mode", "flags": {}, "auto": $auto, ${ByHand.now("plain")}}"""
    }
}
