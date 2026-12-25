package dev.autospinner.client.ui

import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.Plan
import dev.autospinner.client.net.WaveStep
import dev.autospinner.client.session.Button
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.Phase
import dev.autospinner.client.session.Tap
import dev.autospinner.client.session.View
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File

class PresenterTest {
    private var now = 5_000L
    private val presenter = Presenter(object : Clock {
        override fun now() = now
        override fun sleep(ms: Long) = Unit
    })
    private val route = listOf(Cell(0, 0), Cell(1, 0), Cell(1, 1), Cell(0, 1), Cell(0, 0))
    private val plan = Plan("p1", 2, "f1", route, emptyList(), 5, 7, emptyList(), null, null, null)

    private fun view(
        phase: Phase, text: String = "x", code: String? = null, look: Boolean = false, cells: List<Cell> = emptyList(), wave: Int = 2, auto: Boolean = false, read: WaveStep? = null, dropped: Boolean = false,
        said: String? = null, word: Boolean = false, folded: Boolean = false,
    ) = View(phase, text, code, cells, look, wave, auto, if (phase == Phase.READY) plan else null, read, dropped, said, word, folded)

    private fun bar(v: View) = presenter.bar(v, Form(noTouch = false))
    private fun alive(v: View) = bar(v).keys.filter { it.tap != null }.map { it.label }

    @Test
    fun `the keys that are alive in each phase`() {
        val table = mapOf(
            Phase.OFF to listOf("Start"), Phase.IDLE to listOf("Plan", "Auto", "Next wave"), Phase.UNSURE to listOf("Plan", "Auto", "Next wave"), Phase.CHANGED to listOf("Next wave"),
            Phase.READY to listOf("Go", "Re-plan", "Auto", "Next wave", "Stop"), Phase.ASKING to listOf("Yes", "No", "Stop"), Phase.CLOSED to emptyList(), Phase.MOVING to emptyList(),
        )
        for (phase in Phase.entries) assertEquals("$phase", table[phase] ?: listOf("Stop"), alive(view(phase)))
        // Review 137, M1: at rest Stop is alive while the user has a "no rule" that counts, and only then. In each other phase the word changes no key
        assertEquals(listOf("Plan", "Auto", "Next wave", "Stop"), alive(view(Phase.IDLE, word = true)))
        assertEquals(Tap.Stop, bar(view(Phase.IDLE, word = true)).keys[5].tap)
        assertNull("no word: Stop is dead at rest, as before", bar(view(Phase.IDLE)).keys[5].tap)
        for (phase in Phase.entries - Phase.IDLE) assertEquals("$phase", alive(view(phase)), alive(view(phase, word = true)))
    }

    @Test
    fun `the bar of the overlay has its six keys in each phase - only the test screen has a bar without keys`() {
        for (phase in Phase.entries) assertEquals("$phase", 6, bar(view(phase)).keys.size) // `BarView` hides the row of the keys for a bar that has none
    }

    @Test
    fun `each tap is one that the state machine takes in this phase, and Go names the plan on the screen`() {
        for (phase in Phase.entries) for (key in bar(view(phase)).keys) key.tap?.let { assertTrue("${key.label} in $phase", it.button in phase.buttons) }
        // with a word about the enemy: what `View.takes` says, which is what `Turns.tap` takes (TurnsTest, `Stop at rest ...`). The one key more is Stop in IDLE
        for (phase in Phase.entries) {
            val v = view(phase, word = true)
            val more = bar(v).keys.mapNotNull { it.tap }.onEach { assertTrue("${it.button} in $phase", v.takes(it.button)) }.filter { it.button !in phase.buttons }
            assertEquals("$phase", if (phase == Phase.IDLE) listOf<Tap>(Tap.Stop) else emptyList(), more)
        }
        val keys = bar(view(Phase.READY)).keys.associateBy { it.label }
        assertEquals("p1", (keys["Go"]!!.tap as Tap.Go).plan)
        assertEquals("p1", (keys["Re-plan"]!!.tap as Tap.Replan).plan)
        assertTrue((keys["Next wave"]!!.tap as Tap.Wave).step.let { it.next && it.iconRead == null && it.defender == null })
        assertEquals("the tap on Auto carries nothing: it cannot say a word about the enemy", Tap.Auto, keys["Auto"]!!.tap)
        val start = bar(view(Phase.OFF)).keys[0].tap as Tap.Start
        assertEquals("fast", start.settings.speed)
    }

    @Test
    fun `Yes and No are never in the place of a key that asks the question, and Stop never moves`() {
        val asking = bar(view(Phase.ASKING)).keys
        for (phase in Phase.entries) {
            val keys = bar(view(phase)).keys
            assertEquals(6, keys.size)
            assertEquals("Stop", keys[5].label)
            for (i in keys.indices) if (asking[i].label in setOf("Yes", "No")) assertFalse("$phase", keys[i].label in setOf("Plan", "Auto", "Next wave", "Start"))
        }
        assertEquals(listOf(Phase.ASKING), Phase.entries.filter { p -> bar(view(p)).keys.any { it.tap == Tap.Yes } })
    }

    private val noRule = WaveStep(next = false, iconRead = "unknown")
    private val rule = WaveStep(next = false, flags = mapOf("--total-combos" to "5+"))
    private val textRead = WaveStep(next = false, defender = "unlisted")

    @Test
    fun `Enemy read - alive only while the app has an answer and the machine takes the tap, in the place of the switch for the speed`() {
        for (phase in Phase.entries) for (read in listOf(null, noRule, rule, textRead)) {
            val bar = bar(view(phase, read = read))
            if (read != null && phase in setOf(Phase.IDLE, Phase.READY)) {
                assertEquals(listOf("Enemy read", Tap.Enemy), listOf(bar.enemy!!.label, bar.enemy!!.tap))
                assertFalse("the switch is dead then: it loses nothing", bar.speedFree)
            } else assertNull("$phase", bar.enemy)
            assertEquals("the six keys keep their places", 6, bar.keys.size)
            assertTrue(bar.keys.none { it.tap == Tap.Enemy })
            if (phase != Phase.ASKING) assertEquals("$phase", alive(view(phase)), alive(view(phase, read = read)))
        }
    }

    @Test
    fun `the question about the enemy - its keys say the answer, and a second tap on the place of Enemy read answers nothing`() {
        for ((read, word) in listOf(noRule to "No rule", rule to "Use rule", textRead to "No rule")) {
            val bar = bar(view(Phase.ASKING, "Look at the game. $word: I read the enemy text", look = true, read = read))
            assertEquals(listOf(word, "Back", "Stop"), bar.keys.filter { it.tap != null }.map { it.label })
            assertEquals(listOf(Tap.Yes, Tap.No), listOf(bar.keys[1].tap, bar.keys[2].tap)) // the places of Yes and No in each question
            assertNull(bar.enemy)
            assertEquals(listOf(Tone.LOOK, "W2 | Look at the game. $word: I read the enemy text"), listOf(bar.tone, bar.status))
        }
        assertEquals("the usual questions", listOf("Yes", "No", "Stop"), alive(view(Phase.ASKING)))
    }

    @Test
    fun `an enemy with a rule that the app cannot answer - the status line says it, and there is no key`() {
        val short = "The enemy has a rule that the settings do not cover. Read it."
        assertEquals("W2 | Look at the game. $short ${Presenter.THEN_TAP}", bar(view(Phase.IDLE, "x", "enemy_rule", look = true, read = rule)).status)
        // review 132, Low: the PC only cannot name the icon, and the answer of the app is "No rule". The bar does not say "has a rule" then
        assertEquals("W2 | Look at the game. The PC cannot name the enemy icon. Read the enemy text. Then tap Enemy read.", bar(view(Phase.IDLE, "x", "enemy_rule", look = true, read = noRule)).status)
        assertEquals("W2 | Look at the game. New enemy: read its text, close the dialog, then confirm the read. ${Presenter.THEN_TAP}", bar(view(Phase.IDLE, "x", "read_defender", look = true, read = textRead)).status)
        val shut = bar(view(Phase.IDLE, "x", "enemy_rule", look = true))
        assertEquals("W2 | Look at the game. $short ${Presenter.BY_HAND}", shut.status)
        assertNull(shut.enemy)
        assertEquals("W2 | Look at the game. The enemy icon reads `x` [icon_rule]", bar(view(Phase.IDLE, "The enemy icon reads `x`", "icon_rule", look = true)).status)
    }

    @Test
    fun `the word about the enemy is gone - the status line says it in front of each text, one line for a refusal with a short text and for a text of the app`() {
        val gone = "Enemy read is gone: read the enemy again."
        assertEquals(gone, Presenter.UNREAD)
        assertEquals("W2 | $gone The enemy may be another one. Look at the game.", bar(view(Phase.IDLE, "the enemy is not surely ...", "wave_not_same", look = true, dropped = true)).status)
        assertEquals("W2 | Look at the game. $gone Auto stopped: the enemy HP bar is ended", bar(view(Phase.IDLE, "Auto stopped: the enemy HP bar is ended", look = true, dropped = true)).status)
        assertEquals("W2 | $gone The wave has changed. x", bar(view(Phase.CHANGED, "The wave has changed. x", dropped = true)).status)
        assertFalse(gone in bar(view(Phase.IDLE, "Auto stopped: x", look = true)).status)
    }

    @Test
    fun `the wave has changed - the bar says it in each view of that phase, also when the text of the service names another reason`() {
        // Review 137, L5: the service names the first reason of its stop only. A touch that is not sure stands before the wave, and in CHANGED only Next wave is alive
        val unsure = "The phone is not sure of the last touch. Look at the game."
        assertEquals("The wave has changed.", Presenter.CHANGED)
        assertEquals("W2 | The wave has changed. $unsure", bar(view(Phase.CHANGED, "The wave has changed. x", "touch_unsure", look = true, said = unsure)).status)
        assertEquals("W2 | ${Presenter.UNREAD} The wave has changed. $unsure", bar(view(Phase.CHANGED, "The wave has changed. x", "touch_unsure", look = true, dropped = true, said = unsure)).status)
        // a later text in this phase: a refusal of the step to the next wave (the table of the app), a Stop on the question
        assertEquals("W2 | The wave has changed. The PC is still busy.", bar(view(Phase.CHANGED, "x", "busy")).status)
        assertEquals("W2 | The wave has changed. Stopped", bar(view(Phase.CHANGED, "Stopped")).status)
        // the codes whose text says it, and the text of the app that says it: not twice
        val next = "The wave changed. Read the enemy, then tap Next wave."
        for (code in listOf("wave_changed", "wave_step", "wave_banner")) assertEquals(code, "W2 | $next", bar(view(Phase.CHANGED, "x", code, said = next)).status)
        assertEquals("W2 | The wave has changed. the enemy is another one", bar(view(Phase.CHANGED, "The wave has changed. the enemy is another one")).status)
        // only in that phase
        for (phase in Phase.entries - Phase.CHANGED) assertFalse("$phase", Presenter.CHANGED in bar(view(phase, "x", "touch_unsure", said = unsure)).status)
    }

    @Test
    fun `the status line`() {
        assertEquals("Not connected", bar(view(Phase.OFF, "Not connected", wave = 0)).status)
        assertEquals("Wave 2", bar(view(Phase.IDLE, "Wave 2")).status)
        bar(view(Phase.PLANNING, "Planning"))
        now += 1_960
        assertEquals("W2 | 7 combos, first 5 | 1.9 s", bar(view(Phase.READY, "7 combos, first 5")).status)
        now += 60_000 // the user looks at the path: this is no plan time
        assertEquals("W2 | Checking: 7 combos, first 5 | 1.9 s", bar(view(Phase.CHECKING, "Checking: 7 combos, first 5")).status)
        assertEquals("MOVING: hands off", bar(view(Phase.MOVING, "MOVING: hands off")).status)
        assertEquals("W2 | Watching the board", bar(view(Phase.WATCHING, "Watching the board")).status)
    }

    @Test
    fun `a refusal - the short text of the service, else the text of the app with its code`() {
        assertEquals("W2 | The board changed. Plan again.", bar(view(Phase.IDLE, "Board comparison refused: `spin.sh` ...", "board_changed")).status)
        assertEquals("W2 | Too slow [too_late]", bar(view(Phase.IDLE, "Too slow", "too_late")).status)
        assertEquals("W2 | Look at the game. No connection to the PC (result) [no_connection]", bar(view(Phase.UNSURE, "No connection to the PC (result)", "no_connection", look = true)).status)
        assertEquals("W2 | A skill may be waiting for your choice. Look at the game.", bar(view(Phase.IDLE, "x", "selection_prompt_maybe", look = true)).status)
        assertEquals("W2 | There is no other path. The last one is still open. 7 combos, first 5", bar(view(Phase.READY, "x. 7 combos, first 5", "no_alternative")).status)
    }

    // ---- the texts of the answer (work order 137)

    @Test
    fun `the bar shows the short text that the answer had - the table of the app is only for a code without one`() {
        // Each code of the table of the app, with an answer that has another text for it. The failure NAMES each code that the bar shows with the older text of the app although the answer had one.
        for (phase in listOf(Phase.IDLE, Phase.READY, Phase.CHANGED)) {
            val older = Words.TABLE.keys.filter { code ->
                val said = "The text of the answer for $code."
                val status = bar(view(phase, "a text of the tools: run spin.sh", code, said = said)).status
                said !in status || Words.TABLE.getValue(code) in status || "spin.sh" in status
            }
            assertEquals("$phase: shown with the text of the app although the answer had one", emptyList<String>(), older)
        }
        // the ONE exception: the PC cannot name the icon, the answer of the app is "No rule", and the short text of the service says "has a rule" (review 132)
        val hasRule = "The enemy has a rule that the settings do not cover. Read it."
        assertEquals("W2 | Look at the game. ${Presenter.UNNAMED} ${Presenter.THEN_TAP}", bar(view(Phase.IDLE, "x", "enemy_rule", look = true, read = noRule, said = hasRule)).status)
        assertEquals("with a rule to take, the text of the answer stands", "W2 | Look at the game. Another text. ${Presenter.THEN_TAP}", bar(view(Phase.IDLE, "x", "enemy_rule", look = true, read = rule, said = "Another text.")).status)
        // a code that the table of the app does not have: the stop of auto after a move (`auto.phone`), and a wish for another capture (`again.phone`) in a busy phase
        val full = "The enemy HP bar is still full. Did the move do damage? Look at the game."
        assertEquals("W2 | $full", bar(view(Phase.IDLE, "Auto stopped: the enemy HP bar is unknown: an enemy HP bar was full before and after the move", "no_damage", look = true, said = full)).status)
        assertEquals("W2 | ${Presenter.UNREAD} $full", bar(view(Phase.IDLE, "Auto stopped: x", "no_damage", look = true, dropped = true, said = full)).status)
        val looks = "Something is in front of an enemy HP bar. Looking again."
        for (phase in listOf(Phase.CHECKING, Phase.WATCHING, Phase.PLANNING)) assertEquals("$phase", "W2 | $looks", bar(view(phase, "x", said = looks)).status) // no plan was made here: no plan time
        // an answer without a short text (a service from before work order 130): the table of the app, and for a code that it does not have the text of the app with the code
        assertEquals("W2 | The board changed. Plan again.", bar(view(Phase.IDLE, "Board comparison refused", "board_changed")).status)
        assertEquals("W2 | Look at the game. Auto stopped: x [no_damage]", bar(view(Phase.IDLE, "Auto stopped: x", "no_damage", look = true)).status)
    }

    @Test
    fun `a plan of a kind that no live wave has proven - the name stands in front of the plan before Go`() {
        val held = Plan("p1", 2, "f1", route, emptyList(), 5, 7, emptyList(), null, null, null, "sticky+lock_glow")
        assertEquals("First live use (sticky+lock_glow): look at the path before Go", held.caution)
        assertNull(plan.caution)
        val again = View(Phase.READY, "x", "capture_too_old", emptyList(), false, 2, false, held, said = "The picture was too old. Capturing again.")
        // Work order 150, point 4: in preview nothing captures again by itself. The path waits for another Go, and the bar says so in the place of "Capturing again."
        assertEquals("W2 | First live use (sticky+lock_glow): look at the path before Go. The picture was too old. Tap Go again. 7 combos, first 5", presenter.bar(again, Form(noTouch = false)).status)
        assertEquals("W2 | The picture was too old. Tap Go again. 7 combos, first 5", bar(view(Phase.READY, "x", "capture_too_old")).status)
    }

    // ---- work order 150

    @Test
    fun `Capturing again - the bar says it only where the app takes another picture by itself, and at rest it names the key`() {
        // Each short text of the table of the app that promises a picture, from the answer (`said`) and from the table (an answer without a short text)
        val promise = Words.TABLE.filterValues { it.endsWith(Presenter.CAPTURING) }
        assertEquals(setOf("capture_too_old", "old_frame", "bad_frame", "base_gone", "ticket"), promise.keys)
        for ((code, text) in promise) for (said in listOf(text, null)) {
            val first = text.removeSuffix(" Capturing again.")
            assertEquals("$code READY", "W2 | $first Tap Go again. 7 combos, first 5", bar(view(Phase.READY, "x", code, said = said)).status)
            assertEquals("$code IDLE", "W2 | $first Tap Plan or Auto again.", bar(view(Phase.IDLE, "x", code, said = said)).status)
            assertEquals("$code UNSURE", "W2 | Look at the game. $first", bar(view(Phase.UNSURE, "x", code, look = true, said = said)).status) // Plan and Auto only ask "Still wave N?" there
            assertEquals("$code CHANGED", "W2 | The wave has changed. $first", bar(view(Phase.CHANGED, "x", code, said = said)).status)
            assertEquals("$code OFF", first, bar(view(Phase.OFF, "x", code, said = said)).status)
            // no view at rest says that a picture comes
            for (phase in listOf(Phase.OFF, Phase.IDLE, Phase.UNSURE, Phase.CHANGED, Phase.READY, Phase.ASKING)) assertFalse("$code $phase", "Capturing" in bar(view(phase, "x", code, said = said)).status)
            // a busy phase is not changed: there the app takes the next picture by itself
            for (phase in listOf(Phase.STARTING, Phase.CHECKING, Phase.WATCHING, Phase.STEPPING)) assertEquals("$code $phase", if (phase == Phase.STARTING) "W2 | Starting. Allow root when the phone asks" else "W2 | $text", bar(view(phase, "x", said = text)).status)
        }
        assertEquals("W2 | The picture was too old. Capturing again.", bar(view(Phase.PLANNING, "x", said = "The picture was too old. Capturing again.")).status)
        // with the word about the enemy gone (a Stop at rest keeps the reason of the stop, point 6): one line
        assertEquals("W2 | ${Presenter.UNREAD} The picture was too old. Tap Plan or Auto again.", bar(view(Phase.IDLE, "x", "capture_too_old", dropped = true, said = "The picture was too old. Capturing again.")).status)
        // each other text stays: the words in the middle of a text, and a text of the app with these words in it
        assertEquals("W2 | Capturing again. Then wait.", bar(view(Phase.IDLE, "x", "busy", said = "Capturing again. Then wait.")).status)
        assertEquals("W2 | The board changed. Plan again.", bar(view(Phase.IDLE, "x", "board_changed")).status)
    }

    @Test
    fun `the key Fold - alive only while the app rests without a path and without a question, and never on a folded bar`() {
        for (phase in Phase.entries) for (word in listOf(false, true)) {
            val fold = bar(view(phase, word = word)).fold!!
            assertEquals("Fold", fold.label)
            assertEquals("$phase", if (phase in setOf(Phase.OFF, Phase.IDLE, Phase.UNSURE, Phase.CHANGED)) Tap.Fold else null, fold.tap)
            assertFalse("$phase: the bar is on the screen", bar(view(phase, word = word)).folded)
        }
    }

    @Test
    fun `a folded bar - no key is alive, nothing is above the board, and the switch for the speed is not free`() {
        for (phase in Phase.entries) for (word in listOf(false, true)) {
            val v = view(phase, cells = listOf(Cell(3, 2)), word = word, read = noRule, folded = true)
            val bar = bar(v)
            assertTrue("$phase", bar.folded)
            assertEquals("$phase: no key of the bar takes a tap", emptyList<String>(), bar.keys.filter { it.tap != null }.map { it.label })
            assertEquals("$phase", listOf(null, null, false), listOf(bar.fold!!.tap, bar.enemy?.tap, bar.speedFree))
            assertNull("$phase: no path and no red cell above the board", Presenter.drawing(v))
            assertTrue("$phase", v.takes(Button.UNFOLD) && !v.takes(Button.FOLD))
        }
    }

    @Test
    fun `the plan time runs from the first picture - a second look of the service at the same plan does not start it again`() {
        bar(view(Phase.PLANNING, "Planning"))
        now += 1_000
        bar(view(Phase.PLANNING, "x", said = "Something is in front of an enemy HP bar. Looking again."))
        now += 960
        assertEquals("W2 | Checking: 7 combos, first 5 | 1.9 s", bar(view(Phase.CHECKING, "Checking: 7 combos, first 5")).status)
        now += 400 // the service asks for another live picture: this is no plan time
        assertEquals("W2 | The enemy picture moves. Looking again. | 1.9 s", bar(view(Phase.CHECKING, "x", said = "The enemy picture moves. Looking again.")).status)
    }

    @Test
    fun `the question of UNSURE does not look like the question of Next wave`() {
        val usual = bar(view(Phase.ASKING, "Wave 3?"))
        val unsure = bar(view(Phase.ASKING, "Still wave 2? Yes starts auto", look = true))
        assertEquals(listOf(Tone.NORMAL, "Wave 3?"), listOf(usual.tone, usual.status))
        assertEquals(listOf(Tone.LOOK, "W2 | Look at the game. Still wave 2? Yes starts auto"), listOf(unsure.tone, unsure.status))
        assertEquals(Tone.MOVING, bar(view(Phase.MOVING)).tone)
    }

    @Test
    fun `the route only while it waits for Go, the red cells only while the app rests`() {
        val red = listOf(Cell(3, 2))
        for (phase in Phase.entries) {
            val d = Presenter.drawing(view(phase, cells = red))
            if (phase in setOf(Phase.OFF, Phase.IDLE, Phase.UNSURE, Phase.CHANGED, Phase.READY)) assertEquals(red, d!!.red) else assertNull("$phase", d)
            assertEquals(phase == Phase.READY, d?.route == route)
            assertEquals(phase == Phase.READY, Presenter.drawing(view(phase)) != null)
        }
    }

    @Test
    fun `the switch for the speed is free only without a session - in a session it would begin again at wave 1`() {
        for (phase in Phase.entries) assertEquals("$phase", phase == Phase.OFF, bar(view(phase)).speedFree)
        assertFalse(presenter.bar(view(Phase.IDLE), Form(fast = false)).fast)
    }

    @Test
    fun `NO TOUCH is at the front of the status line in each phase, and only when the switch is on`() {
        for (phase in Phase.entries) {
            assertTrue("$phase", presenter.bar(view(phase), Form()).status.startsWith("NO TOUCH | "))
            assertFalse("$phase", "NO TOUCH" in bar(view(phase)).status)
        }
        assertEquals("NO TOUCH | Wave 2", presenter.bar(view(Phase.IDLE, "Wave 2"), Form()).status)
        assertEquals("NO TOUCH | W2 | Too slow [too_late]", presenter.bar(view(Phase.IDLE, "Too slow", "too_late"), Form()).status)
        assertEquals("the keys are the same: all steps before the touch are done", alive(view(Phase.READY)), presenter.bar(view(Phase.READY), Form()).keys.filter { it.tap != null }.map { it.label })
    }

    @Test
    fun `a touch that is not sure - the bar is brown and names the reason in one word`() {
        val unsure = presenter.bar(view(Phase.UNSURE, "Look at the game: the touch is not sure", look = true), Form(noTouch = false), "touched")
        assertEquals(listOf(Tone.LOOK, "W2 | Look at the game: the touch is not sure (touch: touched)"), listOf(unsure.tone, unsure.status))
        assertEquals("W2 | Watching the board", presenter.bar(view(Phase.WATCHING, "Watching the board"), Form(noTouch = false), "late").status)
    }

    @Test
    fun `a cell that comes twice has two places in the line, and all are near their cell`() {
        val points = Lane.points(route)
        assertTrue(points.first().x != points.last().x && points.first().y != points.last().y)
        route.zip(points).forEach { (c, p) -> assertTrue(Math.abs(p.x - c.x) <= 30 && Math.abs(p.y + Place.BOARD_TOP - c.y) <= 30) }
        assertEquals(0, Lane.points(emptyList()).size)
    }

    @Test
    fun `the bar is below every board pixel that the service reads`() {
        assertTrue(Place.BAR_TOP / 2 >= 1072) // READ in bridge/gate_area.py: the first row after it
        assertEquals(2340, Place.BAR_TOP + Place.BAR_HEIGHT)
        assertEquals(Cell(0, 0).y - Cell.SIZE / 2, Place.BOARD_TOP)
        assertEquals(Cell(0, 4).y + Cell.SIZE / 2, Place.BOARD_TOP + Place.BOARD_HEIGHT)
    }

    /** Needs the whole repository: it skips in a copy of `android/` alone. */
    @Test
    fun `the short texts are those of the service`() {
        val core = File("../../bridge/core.py")
        assumeTrue(core.exists())
        val table = core.readText().substringAfter("\nPHONE = {").substringBefore("'}")
        val found = Regex("'([a-z_]+)': '([^']*)").findAll(table).associate { it.groupValues[1] to it.groupValues[2] }
        assertNotNull(found["board_changed"])
        assertEquals(found, Words.TABLE)
    }
}
