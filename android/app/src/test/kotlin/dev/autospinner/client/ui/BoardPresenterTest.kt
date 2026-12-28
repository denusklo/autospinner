package dev.autospinner.client.ui

import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.Fields
import dev.autospinner.client.net.HandBoard
import dev.autospinner.client.net.Json
import dev.autospinner.client.net.Options
import dev.autospinner.client.net.Draft
import dev.autospinner.client.net.Plan
import dev.autospinner.client.net.Reading
import dev.autospinner.client.net.Rules
import dev.autospinner.client.net.SetCell
import dev.autospinner.client.net.WaveStep
import dev.autospinner.client.session.BoardDraft
import dev.autospinner.client.session.BoardNow
import dev.autospinner.client.session.BoardTap
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.GoNow
import dev.autospinner.client.session.Phase
import dev.autospinner.client.session.Tap
import dev.autospinner.client.session.View
import dev.autospinner.client.session.WhyGo
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Work order 162: the key Board, the keys and the parts of the pane, and the words of the bar about the runes of the owner. The readings are written by hand from the notes ([HandBoard]). */
class BoardPresenterTest {
    private var now = 5_000L
    private val presenter = Presenter(object : Clock {
        override fun now() = now
        override fun sleep(ms: Long) = Unit
    })
    private val at31 = Cell(3, 1)
    private val heart = SetCell(at31, 'h', true)
    private val water = SetCell(Cell(0, 4), 'w', false)
    private val noRule = WaveStep(next = false, iconRead = "unknown")
    private val plain = Rules("plain", false)

    private fun reading(cells: List<SetCell> = emptyList(), known: List<String> = emptyList(), marks: Map<String, String> = mapOf("3,1" to "?")) =
        Reading.of(Fields.of(Json.parse(HandBoard.reading(cells = cells.map { HandBoard.cell("${it.cell.column},${it.cell.row}", it.base, it.touch) }, known = known, marks = marks)), "reading"))

    private fun plan(runes: List<SetCell>, kind: String? = "owner_cells", warnings: List<String> = emptyList()) =
        Plan("p1", 2, "f1", listOf(Cell(0, 0), Cell(1, 0), Cell(1, 1)), emptyList(), 5, 7, warnings, null, null, null, kind, reading = reading(runes))

    private fun view(
        phase: Phase, text: String = "x", board: BoardNow? = BoardNow(reading(), null), read: WaveStep? = null, listed: Boolean = true, cells: List<Cell> = emptyList(), code: String? = null, said: String? = null, look: Boolean = false,
        plan: Plan? = null, rules: Rules? = plain, dropped: Boolean = false, folded: Boolean = false, wave: Int = 2, panel: Draft? = null, go: GoNow = GoNow(),
    ) = View(phase, text, code, cells, look, wave, false, plan, read, dropped, said, folded = folded, listed = listed, rules = if (listed) rules else null, panel = panel, board = board, go = go)

    private fun bar(v: View, noTouch: Boolean = false, enemyRead: Boolean = true) = presenter.bar(v, Form(noTouch = noTouch, enemyRead = enemyRead))
    private fun draft(named: List<Cell> = listOf(at31), last: List<SetCell> = emptyList(), reading: Reading = reading()) = BoardDraft.of(reading, named, last)
    private fun pane(d: BoardDraft) = view(Phase.BOARD, "Board: tap a rune, then its type. Then Use", BoardNow(d.reading, d))

    // ---- the key

    @Test
    fun `the key Board has the eighth place whenever Enemy read is not there, and in the panel of the rules - alive only with a reading of this wave, and there is no key without the word board`() {
        val list = Options.of(Fields.of(Json.parse(ByHand.answer()), "answer"))
        val alive = setOf(Phase.IDLE, Phase.READY, Phase.RULES)
        for (phase in Phase.entries) for (read in listOf(null, noRule)) for (known in listOf(true, false)) {
            val name = "$phase, a question about the enemy: ${read != null}, a reading: $known"
            val pane = if (phase == Phase.BOARD) draft() else null
            val v = view(phase, board = BoardNow(if (known) reading() else null, pane), read = read, plan = if (phase == Phase.READY) plan(emptyList(), null) else null, panel = if (phase == Phase.RULES) Draft.of(list, emptyMap()) else null)
            val eighth = bar(v).places[7]
            if (read != null && (phase == Phase.IDLE || phase == Phase.READY)) assertEquals(name, listOf("Enemy read", Tap.Enemy), listOf(eighth.label, eighth.tap))
            else assertEquals(name, listOf("Board", if (known && phase in alive) BoardTap.Open else null), listOf(eighth.label, eighth.tap))
            assertEquals("$name: the tap is one that the state machine takes", eighth.tap != null, eighth.tap?.let { v.takes(it.button) } ?: false)
            // a service without the word: the place is what it was before this order
            val old = bar(view(phase, board = null, read = read, plan = if (phase == Phase.READY) plan(emptyList(), null) else null))
            assertNull(name, old.board)
            assertEquals(name, if (read != null && (phase == Phase.IDLE || phase == Phase.READY)) "Enemy read" else "", old.places[7].label)
            if (phase != Phase.BOARD && phase != Phase.RULES) assertEquals("$name: the other seven places are the same with and without the pane", old.places.take(7).map { it.label to it.tap?.button }, bar(v).places.take(7).map { it.label to it.tap?.button })
        }
        assertNull("a folded bar has no key that counts", bar(view(Phase.IDLE, folded = true)).board!!.tap)
    }

    // ---- the pane

    @Test
    fun `the bar while the pane is open - Use, Clear and Back in the places of the panel of the rules, and no key in the place of a key that opened the pane`() {
        val d = draft().after(BoardTap.Type('h'))
        val bar = bar(pane(d))
        assertEquals(listOf("", "Use", "Clear", "", "", "Back", "Strategy", "Board"), bar.places.map { it.label })
        assertEquals("Use names the set that the pane shows", listOf(null, listOf(heart), Tap.Clear, null, null, Tap.Back, null, null), bar.places.map { (it.tap as? BoardTap.Use)?.cells ?: it.tap })
        assertNull("no Fold with the pane open", bar.fold!!.tap)
        assertEquals("W2 \u00B7 plain | Board: tap a rune, then its type. Then Use", bar.status)
        // no mark: Use is alive (it plans with what the PC reads), and Clear has nothing to clear
        assertEquals(listOf(emptyList<SetCell>(), null), bar(pane(draft())).let { listOf((it.keys[1].tap as BoardTap.Use).cells, it.keys[2].tap) })
        // a proposal alone can be cleared and used
        val proposal = draft(last = listOf(heart))
        assertEquals(listOf(listOf(heart), Tap.Clear), bar(pane(proposal)).let { listOf((it.keys[1].tap as BoardTap.Use).cells, it.keys[2].tap) })
        // a pane only in BOARD, never on a folded bar, and nothing else is above the board then
        assertNull(bar(view(Phase.BOARD, board = BoardNow(d.reading, d), folded = true)).pad)
        for (phase in Phase.entries - Phase.BOARD) assertNull("$phase", bar(view(phase, plan = if (phase == Phase.READY) plan(emptyList(), null) else null)).pad)
        assertNull(Presenter.drawing(pane(d)))
    }

    @Test
    fun `the parts of the pane - 30 cells with what the PC reads, the mark, the rune of the owner, and the six types, the box and Remove for the selected cell`() {
        val r = reading(cells = listOf(heart), known = emptyList(), marks = mapOf("3,1" to "?", "0,4" to "frozen"))
        val d = draft(last = listOf(heart, water), reading = r) // the PC counted the Heart; the Water is of the last picture
        val pad = bar(pane(d)).pad!!
        assertEquals(Reading.CELLS, pad.signs.map { it.cell })
        assertEquals("what the PC reads", "wfgldhfhw?llgdfwhlwwgfdlhldgfw", pad.signs.joinToString("") { "${it.read ?: '?'}" })
        assertEquals(mapOf(at31 to "?", Cell(0, 4) to "frozen"), pad.signs.filter { it.mark != null }.associate { it.cell to it.mark })
        assertEquals("one rune is set, one is proposed", listOf(Triple(at31, heart, false), Triple(Cell(0, 4), water, true)), pad.signs.filter { it.rune != null }.map { Triple(it.cell, it.rune, it.proposed) })
        assertEquals("one cell is selected", listOf(at31), pad.signs.filter { it.selected }.map { it.cell })
        assertEquals(38, pad.keys.size)
        assertEquals("each part has a place, in the same order", pad.keys.size, PadPlace.keys.size)
        assertEquals("a cell sends itself", Reading.CELLS, pad.keys.take(30).map { (it.tap as BoardTap.Pick).cell })
        assertEquals("the types in the order of the game", "wfgldh", pad.keys.subList(30, 36).joinToString("") { "${(it.tap as BoardTap.Type).base}" })
        assertEquals("the type of the selected cell is marked", listOf(false, false, false, false, false, true), pad.keys.subList(30, 36).map { it.on })
        assertEquals(listOf(BoardTap.Hold, false, BoardTap.Remove), listOf(pad.keys[36].tap, pad.keys[36].on, pad.keys[37].tap))
        assertEquals("the box of a rune that is not touched is marked", true, bar(pane(d.after(BoardTap.Pick(Cell(0, 4))))).pad!!.keys[36].on)
        // no cell is selected, or one without a colour: the keys that have nothing to do are grey
        val none = bar(pane(draft(named = emptyList(), reading = Reading("f1", List(5) { "wfgldh" }, emptyMap(), emptyList(), emptyMap())))).pad!!
        assertEquals(List(8) { null }, none.keys.drop(30).map { it.tap })
        assertEquals("a `?` without a colour: six types, no box, nothing to remove", listOf(true, true, true, true, true, true, false, false), bar(pane(draft())).pad!!.keys.drop(30).map { it.tap != null })
        // each alive part sends a tap that the pane takes
        for (key in pad.keys) assertTrue(key.name, d.takes(key.tap as BoardTap))
    }

    @Test
    fun `a double tap - after a type that moved the selection the six types wait, so no second rune is set, and a type that did not move it can be corrected at once`() {
        val rest = KeyRest(object : Clock {
            override fun now() = now
            override fun sleep(ms: Long) = Unit
        })
        fun show(d: BoardDraft) = rest.set(bar(pane(d)).pad!!.keys.map { Key(it.name, it.tap) }) // as `BoardView.set`
        fun types() = (30..35).map(rest::takes)
        val two = Reading("f1", listOf("wfgldh", "fhw?ll", "gdfwhl", "wwgfdl", "hldgf?"), emptyMap(), emptyList(), emptyMap())
        var d = draft(reading = two)
        show(d)
        now += KeyRest.DEAD_MS
        assertEquals(List(6) { true }, types())
        d = d.after(BoardTap.Type('h')) // the selection goes to the second `?`
        show(d)
        assertEquals("the second tap of a double tap is for nobody", List(6) { false }, types())
        now += KeyRest.DEAD_MS - 1
        assertEquals(List(6) { false }, types())
        now += 1
        assertEquals(List(6) { true }, types())
        d = d.after(BoardTap.Type('w')) // the last `?`: the selection stays
        show(d)
        assertEquals("nothing moved: another type corrects this rune at once", List(6) { true }, types())
        // a tap on a cell is at another place than the types: they do not wait for it
        d = d.after(BoardTap.Pick(at31))
        show(d)
        assertEquals(List(6) { true }, types())
        // the box changes with each tap on it, so it waits: a double tap marks it and does not take the mark away
        now += KeyRest.DEAD_MS
        assertTrue(rest.takes(36))
        d = d.after(BoardTap.Hold)
        show(d)
        assertEquals(listOf(false, true), listOf(rest.takes(36), d.on(at31)!!.touch.not()))
    }

    @Test
    fun `the key Go after a Use waits one second and a half, and each other key its half second`() {
        val used = View(Phase.READY, "x", null, emptyList(), false, 2, false, plan(listOf(heart)), listed = true, rules = plain, board = BoardNow(reading(), null), used = true)
        assertEquals(listOf(500L, 1_500L) + List(6) { 500L }, bar(used).places.map { it.restMs })
        val other = view(Phase.READY, plan = plan(listOf(heart)))
        assertEquals("a path with runes of the owner that no Use made: a Re-plan, or Back from the pane", List(8) { 500L }, bar(other).places.map { it.restMs })
        assertEquals("Use itself, and Yes in its place", listOf(500L, 500L), listOf(bar(pane(draft())), bar(view(Phase.ASKING))).map { it.places[1].restMs })
    }

    // ---- the words of the bar

    @Test
    fun `the hint after a refusal that names cells - only where the key Board is alive, and never behind a text that asks for something else`() {
        fun line(code: String, said: String?, cells: List<Cell> = listOf(at31), read: WaveStep? = null, board: BoardNow? = BoardNow(reading(), null), phase: Phase = Phase.IDLE, listed: Boolean = true) =
            bar(view(phase, "a text of the tools", board, read, listed, cells, code, said)).status.substringAfter(" | ")
        assertEquals("A rune is not known. Look at the red cells. Tap Board to set it.", line("unknown_rune", HandBoard.UNKNOWN))
        for (code in listOf("answer_missing", "owner_cell_mark", "mark_colour_unreadable", "a_code_of_next_year")) assertEquals(code, "A text. Tap Board to set it.", line(code, "A text."))
        assertEquals("a refusal without a short text", "a text of the tools [a_code] Tap Board to set it.", line("a_code", null))
        // review 161B, N1: for most marks Don't touch does not help, and the text says so at once. Then the bar does not send him to the pane
        val closed = "The PC cannot play a rune with this mark. Play this turn by hand."
        val opens = "The PC sees a mark on a rune that you set. Tap Don't touch, or play this turn by hand."
        assertEquals(listOf(closed, "$opens Tap Board to set it."), listOf(closed, opens).map { line("owner_cell_mark", it) })
        // Enemy read has the eighth place: the key Board is behind Strategy
        assertEquals("${HandBoard.UNKNOWN} Tap Strategy, then Board, to set it.", line("unknown_rune", HandBoard.UNKNOWN, read = noRule))
        assertEquals("no way to the key: no hint", HandBoard.UNKNOWN, line("unknown_rune", HandBoard.UNKNOWN, read = noRule, listed = false))
        // no cell, no reading, no feature: no hint
        assertEquals(HandBoard.UNKNOWN, line("unknown_rune", HandBoard.UNKNOWN, cells = emptyList()))
        assertEquals("the key is grey", HandBoard.UNKNOWN, line("unknown_rune", HandBoard.UNKNOWN, board = BoardNow(null, null)))
        assertEquals("a service without the word board: the line of before this order", HandBoard.UNKNOWN, line("unknown_rune", HandBoard.UNKNOWN, board = null))
        // a decision, a shape, a skill, locked runes, no path, another board, the green grid: no word about a rune opens them
        assertEquals("the text of work order 157 for this code, and nothing behind it", "Shielded runes: tap Strategy and choose the shield rule.", line("shield_decision", "A text."))
        for (code in listOf("shape_outline", "selection_prompt", "selection_prompt_maybe", "locked_runes_cleared", "no_plan", "board_changed", "same_move", "grid_with_mark", "owner_cell_lock")) assertEquals(code, "A text.", line(code, "A text."))
        for (phase in listOf(Phase.UNSURE, Phase.CHANGED, Phase.OFF)) assertFalse("$phase", "Tap Board" in line("unknown_rune", HandBoard.UNKNOWN, phase = phase))
    }

    @Test
    fun `a path with runes of the owner - the line begins with them, from what the plan counts, and the caution, the combos and the plan time are never cut away for them`() {
        fun ready(runes: List<SetCell>, kind: String?, rules: Rules, dropped: Boolean = false, said: String? = null, code: String? = null, wave: Int = 2, go: GoNow = GoNow()): View {
            val p = plan(runes, kind)
            val text = listOfNotNull(p.caution, p.brief, "first live use (x): a mark of an enemy skill that is long", "the enemy icon reads `unknown`. Auto needs Enemy read first").joinToString(". ")
            presenter.bar(view(Phase.PLANNING, wave = wave), Form(noTouch = false))
            now += 12_340
            return view(Phase.READY, text, BoardNow(p.reading, null), plan = p, rules = rules, dropped = dropped, said = said, code = code, wave = wave, go = go)
        }
        val two = bar(ready(listOf(heart, water), "owner_cells", plain)).status
        assertTrue(two, two.startsWith("W2 \u00B7 plain | Your runes: 3,1 Heart; 0,4 Water (not touched). Look at the path before Go. 7 combos, first 5. first live use (x): ") && two.endsWith("\u2026 | 12.3 s"))
        // a refusal of the live picture keeps the path: the runes are still the first words
        assertEquals(
            "W2 \u00B7 plain | Your runes: 3,1 Heart. Look at the path before Go. The picture was too old. Tap Go again. 7 combos, first 5 | 12.3 s",
            bar(ready(listOf(heart), "owner_cells", plain, said = "The picture was too old. Tap Go again.", code = "capture_too_old")).status,
        )
        assertTrue("a plan without a rune of the owner: the line of before this order", bar(ready(emptyList(), null, plain)).status.startsWith("W2 \u00B7 plain | 7 combos, first 5. first live use (x): "))
        // The longest front, with NO TOUCH, 1 to 30 runes, one kind more or not: the head, the runes, the caution, the combos and the time are whole
        val longest = Rules("first 8+ \u00B7 never: 5 colours \u00B7 path 48 +1", true)
        assertEquals(40, longest.line.length)
        for (n in listOf(1, 2, 3, 5, 9, 30)) for (kind in listOf("owner_cells", "owner_cells+no_entry_sign")) for (noTouch in listOf(true, false)) for (enemyRead in listOf(true, false)) for (rules in listOf(plain, longest)) {
            val runes = Reading.CELLS.take(n).mapIndexed { i, c -> SetCell(c, "wfgldh"[i % 6], i % 3 != 0) }
            val v = ready(runes, kind, rules)
            val status = bar(v, noTouch, enemyRead).status
            val name = "$n $kind $noTouch $enemyRead ${rules.line}: $status"
            assertTrue(name, status.length <= Presenter.STATUS_MOST && status.endsWith(" | 12.3 s"))
            // the shortest words only where nothing else fits: both switches in front, the longest line of the rules, and another kind of first live use
            val words = if (noTouch && !enemyRead && rules.open && kind != "owner_cells") "Runes: $n. " else "Your runes: "
            assertTrue(name, status.startsWith((if (noTouch) "NO TOUCH | " else "") + (if (enemyRead) "" else "no ER | ") + "W2 \u00B7 ${if (rules.open) "strategy? " else ""}${rules.line} | $words"))
            assertTrue("the caution and the combos: $name", "${v.plan!!.caution}. 7 combos, first 5" in status)
            assertTrue("two lines of the bar: $name", wide(status) <= 1_810)
        }
        // work order 172: with the switch "no Go" on there is one word more in front, and the caution can have shorter words. Nothing of it, of the combos and of the time is cut
        for (n in listOf(1, 2, 3, 5, 9, 30)) for (kind in listOf("owner_cells", "owner_cells+no_entry_sign")) for (noTouch in listOf(true, false)) for (enemyRead in listOf(true, false)) for (rules in listOf(plain, longest)) {
            val v = ready(Reading.CELLS.take(n).mapIndexed { i, c -> SetCell(c, "wfgldh"[i % 6], i % 3 != 0) }, kind, rules, go = GoNow(true, why = WhyGo.RUNES))
            val status = bar(v, noTouch, enemyRead).status
            val name = "$n $kind $noTouch $enemyRead ${rules.line}: $status"
            assertTrue(name, status.length <= Presenter.STATUS_MOST && status.endsWith(" | 12.3 s"))
            assertTrue(name, status.startsWith((if (noTouch) "NO TOUCH | " else "") + (if (enemyRead) "" else "no ER | ") + "no Go | W2 \u00B7 ${if (rules.open) "strategy? " else ""}${rules.line} | "))
            assertTrue(name, " | Your runes: " in status || " | Runes: $n. " in status)
            assertTrue("the caution and the combos: $name", "${v.plan!!.caution}. 7 combos, first 5".let { it in status || it.replace(" at the path", "") in status })
            assertTrue("two lines of the bar: $name", wide(status) <= 1_810)
        }
        // work order 173: three kinds more, and the longest line with three rules that are always named. The names of the kinds go, and everything else is there
        val all = Rules("2\u6D88 1st: \u6C34\u706B\u6728\u5149\u5FC3 (1 turn) \u00B7 \u8F49\u5316 30 (1 turn) \u00B7 shield: clear none +8", true)
        for (n in listOf(1, 30)) for (enemyRead in listOf(true, false)) for (noGo in listOf(false, true)) { // and with the switch "no Go" of work order 172 in front: only there the shortest caution
            val runes = Reading.CELLS.take(n).map { SetCell(it, 'w', true) }
            val status = bar(ready(runes, "owner_cells+turned_runes+turned_number+turned_start", all, go = if (noGo) GoNow(true, why = WhyGo.RUNES) else GoNow()), false, enemyRead).status
            val caution = if (noGo && !enemyRead) "(First live use: l|L)ook before Go" else "First live use: look before Go"
            assertTrue(status, status.startsWith((if (enemyRead) "" else "no ER | ") + (if (noGo) "no Go | " else "") + "W2 \u00B7 strategy? ${all.line} | ") && Regex("(Your r|R)unes: $n\\. $caution\\. 7 combos, first 5").containsMatchIn(status) && status.endsWith(" | 12.3 s"))
            assertTrue("two lines of the bar: $status", wide(status) <= 1_810)
        }
        // work order 179: a chance of the path is whole behind the combos, and the line about the runes takes only the room beside it
        val stays = listOf("\u6C34\u706B\u6728\u5149\u6697 stay 100%")
        for (n in listOf(1, 2, 9, 30)) for (kind in listOf("owner_cells", "owner_cells+no_entry_sign")) for (noTouch in listOf(true, false)) for (enemyRead in listOf(true, false)) for (rules in listOf(plain, longest, all)) {
            val p = plan(Reading.CELLS.take(n).mapIndexed { i, c -> SetCell(c, "wfgldh"[i % 6], i % 3 != 0) }, kind, stays)
            val text = listOfNotNull(p.caution, p.brief, stays[0], "Check it: tap Strategy".takeIf { rules.open }, "the enemy icon reads `unknown`. Auto needs Enemy read first").joinToString(". ")
            presenter.bar(view(Phase.PLANNING), Form(noTouch = false))
            now += 12_340
            val status = bar(view(Phase.READY, text, BoardNow(p.reading, null), plan = p, rules = rules), noTouch, enemyRead).status
            assertTrue(status, " | Your runes: " in status || " | Runes: $n. " in status)
            assertTrue("the combos and the chance: $status", "7 combos, first 5. ${stays[0]}${if (rules.open) ". Check it" else ""}" in status)
            assertTrue("two lines of the bar: $status", wide(status) <= 1_810)
        }
        // the four forms of the line
        val many = List(9) { SetCell(Reading.CELLS[it], 'w', it > 1) }
        assertEquals("Your runes: 3,1 Heart; 0,4 Water (not touched)", Runes.line(listOf(heart, water), 46))
        assertEquals(listOf("Your runes: 2, 1 not touched", "Your runes: 2", "Your runes: 2", "Runes: 2", "Runes: 2"), listOf(45, 27, 13, 12, 0).map { Runes.line(listOf(heart, water), it) })
        assertEquals("Your runes: 9, 2 not touched", Runes.line(many, 60))
        assertEquals("Your runes: 9", Runes.line(many.map { it.copy(touch = true) }, 60))
    }

    /** The width of a text of the status line at its smallest size, in pixels: the model of `PresenterTest` (an upper bound for each class of character; two lines have 1,810 pixels). */
    private fun wide(text: String) = 20 * text.sumOf { c -> if (c in "ijlI.,:;'|! ") 0.30 else if (c in "frt()[]-\"`\u00B7") 0.40 else if (c in "mwMW%@\u2026") 0.90 else if (c.isUpperCase()) 0.72 else 0.58 }

    @Test
    fun `the rings over the path are the runes that the PLAN counts, and only while the path is on the screen - never what the owner tapped`() {
        val p = plan(listOf(heart, water))
        val drawing = Presenter.drawing(view(Phase.READY, plan = p, board = BoardNow(p.reading, null)))!!
        assertEquals(listOf(p.path, listOf(heart, water)), listOf(drawing.route, drawing.runes))
        for (phase in Phase.entries - Phase.READY) assertEquals("$phase", emptyList<SetCell>(), Presenter.drawing(view(phase, plan = p, cells = listOf(at31)))?.runes.orEmpty())
        assertNull("a folded bar", Presenter.drawing(view(Phase.READY, plan = p, folded = true)))
        // the source: the path window draws `Drawing.runes`, and a view of a path has no draft at all (`Rig` checks it in each test of the state machine)
        assertTrue("PadDrawing.rings(d.runes, 0)" in PaneRig.source("PathView.kt"))
    }
}
