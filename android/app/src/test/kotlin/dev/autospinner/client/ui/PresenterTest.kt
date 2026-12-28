package dev.autospinner.client.ui

import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.Draft
import dev.autospinner.client.net.Fields
import dev.autospinner.client.net.Json
import dev.autospinner.client.net.LongList
import dev.autospinner.client.net.Options
import dev.autospinner.client.net.Plan
import dev.autospinner.client.net.Rules
import dev.autospinner.client.net.WaveStep
import dev.autospinner.client.session.Button
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.GoNow
import dev.autospinner.client.session.IconWay
import dev.autospinner.client.session.NO_ANSWER
import dev.autospinner.client.session.Phase
import dev.autospinner.client.session.Tap
import dev.autospinner.client.session.View
import dev.autospinner.client.session.WhyGo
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
        said: String? = null, word: Boolean = false, folded: Boolean = false, listed: Boolean = false, rules: Rules? = null, unknown: Boolean = false, panel: Draft? = null,
        go: GoNow = GoNow(), icon: IconWay = IconWay.WORDS, unanswered: Boolean = false, news: String? = null,
    ) = View(phase, text, code, cells, look, wave, auto, if (phase == Phase.READY) plan else null, read, dropped, said, word, folded, listed, rules, unknown, panel, news = news, go = go, icon = icon, unanswered = unanswered)

    private fun bar(v: View) = presenter.bar(v, Form(noTouch = false))
    private fun alive(v: View) = bar(v).keys.filter { it.tap != null }.map { it.label }

    @Test
    fun `the keys that are alive in each phase`() {
        val table = mapOf(
            Phase.OFF to listOf("Start"), Phase.IDLE to listOf("Plan", "Auto", "Next wave"), Phase.UNSURE to listOf("Plan", "Auto", "Next wave"), Phase.CHANGED to listOf("Next wave"), Phase.OVER to listOf("Next wave"),
            Phase.READY to listOf("Go", "Re-plan", "Auto", "Next wave", "Stop"), Phase.ASKING to listOf("Yes", "No", "Stop"), Phase.CLOSED to emptyList(), Phase.MOVING to emptyList(),
            Phase.RULES to listOf("Back"), // work order 153; without a panel in the view (the machine never shows that) Use and Clear are dead. The tests of the panel have the other keys
            Phase.BOARD to listOf("Back"), // work order 162: the same for the pane "Board" (`BoardPresenterTest` has its keys)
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
            assertEquals("$phase", if (phase == Phase.RULES || phase == Phase.BOARD) "Back" else "Stop", keys[5].label) // work order 153: while the panel of the rules is open, the one key that leaves it is there
            for (i in keys.indices) if (asking[i].label in setOf("Yes", "No")) assertFalse("$phase", keys[i].label in setOf("Plan", "Auto", "Next wave", "Start"))
        }
        assertEquals(listOf(Phase.ASKING), Phase.entries.filter { p -> bar(view(p)).keys.any { it.tap == Tap.Yes } })
    }

    private val noRule = WaveStep(next = false, iconRead = "unknown")
    private val rule = WaveStep(next = false, flags = mapOf("--total-combos" to "5+"))
    private val textRead = WaveStep(next = false, defender = "unlisted")

    @Test
    fun `Enemy read - alive only while the app has an answer and the machine takes the tap, in the eighth place of the row`() {
        for (phase in Phase.entries) for (read in listOf(null, noRule, rule, textRead)) {
            val bar = bar(view(phase, read = read))
            if (read != null && phase in setOf(Phase.IDLE, Phase.READY)) {
                assertEquals(listOf("Enemy read", Tap.Enemy), listOf(bar.enemy!!.label, bar.enemy!!.tap))
                assertEquals("the last of the eight places", bar.enemy, bar.places[7])
            } else {
                assertNull("$phase", bar.enemy)
                assertEquals("$phase: the place is empty and dead", listOf("", null), bar.places[7].let { listOf(it.label, it.tap) })
            }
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
        // issue #187: where the word of the service about the icon leads on. In a session with the list no text says that the wave is for the hand
        val fire = Rules("never: Fire", true)
        fun line(icon: IconWay, read: WaveStep? = null, listed: Boolean = true) = bar(view(Phase.IDLE, "x", "enemy_rule", look = true, listed = listed, rules = fire.takeIf { listed }, icon = icon, read = read)).status
        val head = "W2 \u00B7 strategy? never: Fire | Look at the game. "
        assertEquals("$head${Presenter.MARK_IN}", line(IconWay.MARK))
        assertEquals("the words of the service", head + short, line(IconWay.WORDS))
        assertEquals("the words of the service", head + short, line(IconWay.STOP))
        assertEquals("the key can add the rule: that is the shorter way", "$head$short ${Presenter.THEN_TAP}", line(IconWay.MARK, read = rule))
        assertEquals("the key does not open such an icon", head + short, line(IconWay.STOP, read = rule))
        assertEquals("a session without the list", "W2 | Look at the game. $short", line(IconWay.STOP, listed = false))
        assertEquals("the PC cannot name it", "$head${Presenter.UNNAMED} ${Presenter.THEN_TAP}", line(IconWay.WORDS, read = noRule))
        // the short words are whole behind the longest line of the rules, with each switch in front
        val longLine = "2\u6D88 1st: \u6C34\u706B\u6728\u5149\u5FC3 (1 turn) \u00B7 \u8F49\u5316 30 (1 turn) \u00B7 shield: clear none +8"
        val tight = presenter.bar(view(Phase.IDLE, "x", "enemy_rule", look = true, listed = true, rules = Rules(longLine, true), go = GoNow(on = true), icon = IconWay.MARK), Form(noTouch = true, enemyRead = false)).status
        assertTrue(tight, tight.endsWith(Presenter.MARK_IN))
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
        val full = "The enemy HP bar is still full. No damage: tap Auto. A NEW enemy: tap Next wave."
        assertEquals("W2 | Look at the game. $full", bar(view(Phase.IDLE, "Auto stopped: the enemy HP bar is unknown: an enemy HP bar was full before and after the move", "no_damage", look = true, said = full)).status)
        assertEquals("W2 | Look at the game. ${Presenter.UNREAD} $full", bar(view(Phase.IDLE, "Auto stopped: x", "no_damage", look = true, dropped = true, said = full)).status)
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
            for (phase in listOf(Phase.OFF, Phase.IDLE, Phase.UNSURE, Phase.CHANGED, Phase.OVER, Phase.READY, Phase.ASKING)) assertFalse("$code $phase", "Capturing" in bar(view(phase, "x", code, said = said)).status)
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
            assertEquals("$phase", if (phase in setOf(Phase.OFF, Phase.IDLE, Phase.UNSURE, Phase.CHANGED, Phase.OVER)) Tap.Fold else null, fold.tap)
            assertFalse("$phase: the bar is on the screen", bar(view(phase, word = word)).folded)
        }
    }

    @Test
    fun `a folded bar - no key is alive, and nothing is above the board`() {
        for (phase in Phase.entries) for (word in listOf(false, true)) {
            val v = view(phase, cells = listOf(Cell(3, 2)), word = word, read = noRule, folded = true, listed = true)
            val bar = bar(v)
            assertTrue("$phase", bar.folded)
            assertEquals("$phase: no key of the bar takes a tap", emptyList<String>(), bar.places.filter { it.tap != null }.map { it.label })
            assertEquals("$phase", listOf(null, null, null, null), listOf(bar.fold!!.tap, bar.enemy?.tap, bar.rules!!.tap, bar.panel))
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
            if (phase in setOf(Phase.OFF, Phase.IDLE, Phase.UNSURE, Phase.CHANGED, Phase.OVER, Phase.READY)) assertEquals(red, d!!.red) else assertNull("$phase", d)
            assertEquals(phase == Phase.READY, d?.route == route)
            assertEquals(phase == Phase.READY, Presenter.drawing(view(phase)) != null)
        }
    }

    @Test
    fun `the row has eight places and no key for the speed - the six keys, Strategy, Enemy read`() {
        // Work order 153: the key Fast / Full left the bar. The speed is a choice of the settings screen
        for (phase in Phase.entries) for (fast in listOf(true, false)) for (listed in listOf(true, false)) {
            val bar = presenter.bar(view(phase, read = noRule, listed = listed), Form(fast = fast, noTouch = false))
            assertEquals("$phase", 8, bar.places.size)
            assertEquals("$phase: the six keys first, in their order", bar.keys, bar.places.take(6))
            assertEquals("$phase: no key says the speed", emptyList<String>(), bar.places.map { it.label }.filter { it == "Fast" || it == "Full" })
        }
        assertEquals("the bar of the test screen has no key and no place", 0, Bar("x", Tone.NORMAL, emptyList()).places.size)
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
    fun `LIVE is on the keys Go and Auto in each phase while NO TOUCH is off - and on no other key, and never with NO TOUCH`() {
        // Issue #109: the switch stays off on the next day, and the bar had no word for it
        for (phase in Phase.entries) for (v in listOf(view(phase), listed(phase), view(phase, read = noRule))) {
            val bar = bar(v)
            assertEquals("$phase", bar.keys.map { it.label }.filter { it == "Go" || it == "Auto" }, bar.places.filter { it.live }.map { it.label })
            assertEquals("$phase: NO TOUCH", emptyList<String>(), presenter.bar(v, Form()).places.filter { it.live }.map { it.label })
        }
        assertEquals(listOf("Go", "Auto"), bar(view(Phase.READY)).places.filter { it.live }.map { it.label })
        // work order 172: with the switch "no Go" on a tap on Plan moves runes too
        for (phase in Phase.entries) {
            val bar = bar(view(phase, go = GoNow(true)))
            assertEquals("$phase", bar.keys.map { it.label }.filter { it == "Plan" || it == "Go" || it == "Auto" }, bar.places.filter { it.live }.map { it.label })
            assertEquals("$phase: NO TOUCH", emptyList<String>(), presenter.bar(view(phase, go = GoNow(true)), Form()).places.filter { it.live }.map { it.label })
        }
        assertEquals("the question about the enemy has no key that moves a rune", listOf("Auto"), bar(view(Phase.ASKING)).places.filter { it.live }.map { it.label })
        val source = PaneRig.source("BarView.kt")
        assertTrue("the bar draws it below the label", "if (key.live) \"\${key.label}\\n\${Key.LIVE}\" else key.label" in source && "keys[i].maxLines = if (key.live) 2 else 1" in source)
    }

    @Test
    fun `no ER is at the front of the status line in each phase while Enemy read is OFF - behind NO TOUCH, and never with ON`() {
        val off = Form(noTouch = false, enemyRead = false)
        for (phase in Phase.entries) {
            for (v in listOf(view(phase), listed(phase))) {
                val status = presenter.bar(v, off).status
                assertEquals("$phase: the rest of the line is the one of ON", "no ER | " + bar(v).status, status)
                assertEquals("$phase", "NO TOUCH | $status", presenter.bar(v, Form(enemyRead = false)).status)
                assertFalse("$phase", "ER" in bar(v).status)
                assertEquals("$phase: no key is another one", bar(v).places.map { it.label to it.tap?.button }, presenter.bar(v, off).places.map { it.label to it.tap?.button })
            }
        }
        // the first line after the start: the short word, the rules, and the whole sentence (`Turns.start`)
        val first = "Wave 1. Enemy read is OFF: you set the rules"
        assertEquals("NO TOUCH | no ER | W1 \u00B7 plain | Enemy read is OFF: you set the rules", presenter.bar(view(Phase.IDLE, first, wave = 1, listed = true, rules = plain), Form(enemyRead = false)).status)
        assertEquals("no ER | $first", presenter.bar(view(Phase.IDLE, first, wave = 1), off).status)
        // the read of the arena is asked with OFF too: the key Enemy read is there
        val read = presenter.bar(view(Phase.IDLE, "x", "read_defender", look = true, read = WaveStep(next = false, defender = "unlisted")), off)
        assertEquals(listOf("Enemy read", Tap.Enemy), listOf(read.enemy!!.label, read.enemy!!.tap))
        assertTrue(read.status, read.status.startsWith("no ER | W2 | ") && read.status.endsWith(Presenter.THEN_TAP))
    }

    @Test
    fun `no Go is at the front of the status line in each phase while that switch is on - behind the two others, and no word of the line is another one`() {
        for (phase in Phase.entries) for (v in listOf(view(phase), listed(phase))) for (form in listOf(Form(), Form(noTouch = false), Form(enemyRead = false), Form(noTouch = false, enemyRead = false))) {
            val on = View(v.phase, v.text, v.code, v.cells, v.look, v.wave, v.auto, v.plan, listed = v.listed, rules = v.rules, go = GoNow(true))
            val front = (if (form.noTouch) "NO TOUCH | " else "") + if (form.enemyRead) "" else "no ER | "
            val before = presenter.bar(v, form).status
            assertTrue(before, before.startsWith(front) && "no Go" !in before)
            assertEquals("$phase", front + "no Go | " + before.removePrefix(front), presenter.bar(on, form).status)
        }
    }

    @Test
    fun `Plan in front of a path - with no Go on it plays that path and names it, and in front of a path that needs his eye it is dead`() {
        fun keys(go: GoNow) = bar(view(Phase.READY, go = go)).keys
        for (why in WhyGo.entries) assertNull("$why", keys(GoNow(true, why = why))[0].tap)
        assertNull("the switch is off", keys(GoNow())[0].tap)
        val plays = keys(GoNow(true))[0]
        assertEquals(listOf("Plan", "p1", true, KeyRest.DEAD_MS), listOf(plays.label, (plays.tap as Tap.Go).plan, (plays.tap as Tap.Go).byPlan, plays.restMs))
        for (go in WhyGo.entries.map { GoNow(true, why = it) } + GoNow(true) + GoNow()) assertEquals("Go is the key of before", listOf<Any?>("Go", "p1", false), keys(go)[1].let { listOf(it.label, (it.tap as Tap.Go).plan, (it.tap as Tap.Go).byPlan) })
        // in each other phase Plan has the tap of before
        for (phase in Phase.entries - Phase.READY) assertEquals("$phase", bar(view(phase)).keys.map { it.label to it.tap?.button }, bar(view(phase, go = GoNow(true))).keys.map { it.label to it.tap?.button })
        // between its tap and its move Fold is alive (as a Stop: `NoGoTest`), but not while the finger moves
        for (phase in listOf(Phase.STEPPING, Phase.PLANNING, Phase.CHECKING, Phase.MOVING)) assertEquals("$phase", if (phase == Phase.MOVING) null else Tap.Fold, bar(view(phase, go = GoNow(true, turn = true))).fold!!.tap)
    }

    @Test
    fun `the switch in the head of the panel - its state, and its half second after each tap on it, behind the keys of the list`() {
        val draft = Draft.of(options(), emptyMap())
        fun panel(on: Boolean) = bar(view(Phase.RULES, listed = true, rules = plain, panel = draft, go = GoNow(on))).panel!!
        assertEquals(listOf(false, true), listOf(panel(false).noGo, panel(true).noGo))
        assertEquals("the keys of the list keep their numbers", panel(false).keys.map { it.label }, panel(true).keys.map { it.label })
        assertEquals(panel(true).keys.size + 1, panel(true).rests.size)
        assertEquals(listOf(Tap.NoGo, Tap.NoGo), listOf(panel(false), panel(true)).map { it.rests.last().tap })
        val rest = KeyRest(object : Clock {
            override fun now() = now
            override fun sleep(ms: Long) = Unit
        })
        val i = panel(false).keys.size
        rest.set(panel(false).rests)
        now += 499
        assertFalse("the panel has just come", rest.takes(i))
        now += 1
        assertTrue(rest.takes(i))
        rest.set(panel(true).rests) // the tap switched it on
        assertFalse("the second tap of a double tap", rest.takes(i))
        assertTrue("no value of the list waits for it", (0 until i).all { rest.takes(it) == (panel(true).keys[it].tap != null) })
        now += 500
        assertTrue(rest.takes(i))
        assertEquals(listOf("no Go: OFF", "no Go: ON"), listOf(NoGoKey.label(false), NoGoKey.label(true)))
        val source = PaneRig.source("RulesView.kt")
        assertEquals("the switch is the key behind the last one of the list, and no other number is a key", listOf(Tap.NoGo, null, null), listOf(i, i + 1, PanelHand.NONE).map(panel(false)::tap))
        assertTrue("the panel of the app draws this state", "noGo.set(panel.noGo)" in source)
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

    // ---- work order 153: the rules of a wave on the bar, and the panel

    private fun options(list: String = ByHand.LIST) = Options.of(Fields.of(Json.parse(ByHand.answer(list)), "answer"))
    private val plain = Rules("plain", false)
    private val fire = Rules("never: Fire", false)

    /** A view of a session whose service gave its list. */
    private fun listed(phase: Phase, text: String = "x", rules: Rules? = plain, panel: Draft? = null, code: String? = null, look: Boolean = false, dropped: Boolean = false, said: String? = null, unknown: Boolean = false) =
        view(phase, text, code, look, dropped = dropped, said = said, listed = true, rules = rules, unknown = unknown, panel = panel)

    @Test
    fun `the key Strategy - only with a list of the service, in the seventh place, and alive in each phase of a session at rest`() {
        // Work order 157: also after a wave change, after a move that nobody judged and after the end of a battle. The owner looked for this key there (2026-12-26), and it was dead
        val alive = setOf(Phase.IDLE, Phase.READY, Phase.UNSURE, Phase.CHANGED, Phase.OVER)
        for (phase in Phase.entries) {
            val bar = bar(listed(phase))
            assertEquals("$phase", listOf("Strategy", if (phase in alive) Tap.Rules else null), listOf(bar.rules!!.label, bar.rules!!.tap))
            assertEquals("$phase: its place", bar.rules, bar.places[6])
            assertEquals("$phase: the six keys are those of a session without a list", bar(view(phase)).keys.map { it.label to it.tap?.button }, bar.keys.map { it.label to it.tap?.button })
            // without a list: no key, and the place is empty and dead
            val old = bar(view(phase))
            assertNull("$phase", old.rules)
            assertEquals("$phase", listOf("", null), old.places[6].let { listOf(it.label, it.tap) })
        }
        assertNull("a folded bar has no key that counts", bar(view(Phase.IDLE, folded = true, listed = true, rules = plain)).rules!!.tap)
    }

    @Test
    fun `the status line has the rules of the last answer of the service after the wave - and never a mark of the panel`() {
        fun line(v: View) = bar(v).status
        assertEquals("W2 \u00B7 plain", line(listed(Phase.IDLE, "Wave 2")))
        assertEquals("W2 \u00B7 never: Fire \u00B7 shield: keep 1", line(listed(Phase.IDLE, "Wave 2", Rules("never: Fire \u00B7 shield: keep 1", false))))
        assertEquals("the text of a rest does not name the wave a second time", "W2 \u00B7 plain | Enemy read: no rule", line(listed(Phase.IDLE, "Wave 2. Enemy read: no rule")))
        assertEquals("the question about the next wave keeps its number", "W2 \u00B7 never: Fire | Wave 3?", line(listed(Phase.ASKING, "Wave 3?", fire)))
        assertEquals("W2 \u00B7 never: Fire | Wave 21", line(listed(Phase.IDLE, "Wave 21", fire))) // only the words "Wave 2" themselves are left out
        assertEquals("W2 \u00B7 never: Fire | Planning", line(listed(Phase.PLANNING, "Planning", fire)))
        assertEquals("W2 \u00B7 never: Fire | Strategy: sending", line(listed(Phase.SENDING, "Strategy: sending", fire)))
        assertEquals("W2 \u00B7 never: Fire | The wave has changed. Stopped. New wave: tap Strategy or Next wave.", line(listed(Phase.CHANGED, "Stopped", fire)))
        assertEquals("after Use took the word about the enemy away", "W2 \u00B7 never: Fire | Enemy read is gone: read the enemy again.", line(listed(Phase.IDLE, "Wave 2", fire, dropped = true)))
        assertEquals("NO TOUCH | W2 \u00B7 plain", presenter.bar(listed(Phase.IDLE, "Wave 2"), Form()).status)
        bar(listed(Phase.PLANNING, "Planning"))
        now += 1_960
        assertEquals("W2 \u00B7 plain | 7 combos, first 5 | 1.9 s", line(listed(Phase.READY, "7 combos, first 5")))
        // the rules are to check: a brown bar, also without "look at the game"
        val open = bar(listed(Phase.IDLE, "Wave 2", Rules("never: Fire", true)))
        assertEquals(listOf("W2 \u00B7 strategy? never: Fire", Tone.LOOK), listOf(open.status, open.tone))
        val check = bar(listed(Phase.IDLE, "x", Rules("never: Fire", true), code = "rules_check", look = true, said = ByHand.CHECK))
        assertEquals(listOf("W2 \u00B7 strategy? never: Fire | Look at the game. The enemy may have changed. Tap Strategy, then Use, then Auto.", Tone.LOOK), listOf(check.status, check.tone))
        // an answer of `session/rules` was lost: the bar does not show the rules of before, and it is brown
        val lost = bar(listed(Phase.IDLE, "No connection to the PC (session/rules). Strategy: not known. Tap Strategy", fire, code = "no_connection", look = true, unknown = true))
        assertEquals(listOf("W2 \u00B7 not known: tap Strategy | Look at the game. No connection to the PC (session/rules). Strategy: not known. Tap Strategy [no_connection]", Tone.LOOK), listOf(lost.status, lost.tone))
        assertEquals(Tone.LOOK, bar(listed(Phase.IDLE, "Wave 2", fire, unknown = true)).tone)
        assertFalse("never: Fire" in bar(listed(Phase.IDLE, "Wave 2", fire, unknown = true)).status)
        // the panel is open with other marks than the rules: the bar says what COUNTS
        val draft = Draft.of(options(), mapOf("--shield-rule" to "keep_one")).tap("--first-wave-no", "w")!!
        val panel = bar(listed(Phase.RULES, "Strategy: tap the choices. Then Use", fire, draft))
        assertEquals("W2 \u00B7 never: Fire | Strategy: tap the choices. Then Use", panel.status)
        assertFalse("no mark of the panel is on the bar", "Water" in panel.status || "keep" in panel.status)
        // without a session, without a wave, and while the finger moves: no rules in the line. Without a list: the line of before this order
        assertEquals("Not connected", line(listed(Phase.OFF, "Not connected", null)))
        assertEquals("Starting. Allow root when the phone asks", bar(view(Phase.STARTING, "Connecting", wave = 0, listed = true)).status)
        assertEquals("MOVING: hands off", line(listed(Phase.MOVING, "MOVING: hands off", fire)))
        assertEquals(listOf("Wave 2", "W2 | Planning", Tone.NORMAL), bar(view(Phase.IDLE, "Wave 2")).let { listOf(it.status, bar(view(Phase.PLANNING, "Planning")).status, it.tone) })
        assertEquals("a service without a list sends no line: a view with one and without `listed` shows none", "Wave 2", bar(view(Phase.IDLE, "Wave 2", rules = fire)).status)
    }

    /**
     * A model of the width of a text of the status line, in parts of the height of the font: an upper bound for each class of character of the usual font of Android (Roboto), from its
     * table of widths as the builder knows it. The font of the phone is not measured: the phone checklist has a line for it.
     */
    private fun em(c: Char) = when {
        c > '\u2E80' -> 1.0 // a Chinese sign: the signs of the rune types in the line of the rules (work order 169)
        c in "ijlI.,:;'|! " -> 0.30
        c in "frt()[]-\"`\u00B7" -> 0.40
        c in "mwMW%@\u2026" -> 0.90
        c.isUpperCase() -> 0.72
        else -> 0.58
    }

    /** The lines that [text] needs in the status line: 905 pixels wide (1080 less the lamp and the key Fold), at the smallest size of its font, 20 pixels; words are not cut. */
    private fun lines(text: String): Int {
        var lines = 1
        var used = 0.0
        for (word in text.split(' ')) {
            val width = word.sumOf(::em) * 20
            if (used == 0.0) used = width else if (used + em(' ') * 20 + width <= 905) used += em(' ') * 20 + width else { lines++; used = width }
        }
        return lines
    }

    @Test
    fun `the status line with the longest texts has 2 lines at most - and a line that is too long loses the end of its text, never its front, the word about the touch or the plan time`() {
        val longest = Rules("never: Fire \u00B7 shield: keep 1 \u00B7 first 5+ \u00B7 +2".take(40), true)
        assertEquals(40, longest.line.length)
        // Work order 169: a rune type is a sign in the line of the rules, and a sign is wider than a letter (review 162, L1). Two real lines with ten and eleven signs (`options.line` in bridge/)
        val five = "\u6C34\u706B\u6728\u5149\u5FC3"
        val signs = listOf(Rules("must: $five \u00B7 2\u6D88: $five", true), Rules("never: $five \u00B7 every: $five", true))
        fun letters(text: String) = text.length + text.count { it > '\u2E80' } // as the service counts them: 40 at most in one line of the rules
        assertEquals(listOf(34, 37), signs.map { letters(it.line) })
        // each text of the table of the service, the texts of this order, a text of the app, and a text of the longest size that the app takes from an answer (120 characters)
        val texts = Words.TABLE.values + listOf(ByHand.CHECK, ByHand.REFUSED, ByHand.CHANGED, "Something is in front of an enemy HP bar. Looking again. ".repeat(3).take(119) + "\u2026")
        assertTrue("the table has a text of 85 characters or more", texts.maxOf { it.length } == 120 && Words.TABLE.values.maxOf { it.length } >= 85)
        var widest = 0.0
        var count = 0
        var cut = 0
        for (noGo in listOf(false, true)) for (said in texts) for (noTouch in listOf(true, false)) for (enemyRead in listOf(true, false)) for (rules in signs + longest + null) for (unknown in listOf(false, true)) for (dropped in listOf(true, false)) for (look in listOf(true, false)) {
            for ((phase, doubt) in listOf(Phase.IDLE to "touched", Phase.IDLE to null, Phase.CHANGED to null, Phase.READY to null, Phase.UNSURE to null)) {
                if (phase == Phase.READY) { // a plan time for this view
                    presenter.bar(view(Phase.PLANNING, wave = 12), Form(noTouch = false))
                    now += 12_340
                }
                val v = view(phase, "a text of the tools", "a_code", look, wave = 12, dropped = dropped, said = said, listed = rules != null, rules = rules, unknown = unknown, go = GoNow(noGo))
                val status = presenter.bar(v, Form(noTouch = noTouch, enemyRead = enemyRead), doubt).status
                val name = "$phase $noTouch $enemyRead $noGo $rules $unknown $dropped $look $doubt: $status"
                assertTrue(name, letters(status) <= Presenter.STATUS_MOST)
                assertTrue(name, lines(status) <= 2)
                val front = (if (noTouch) "NO TOUCH | " else "") + (if (enemyRead) "" else "no ER | ") + (if (noGo) "no Go | " else "") + (if (rules == null) "W12 | " else if (unknown) "W12 \u00B7 not known: tap Strategy | " else "W12 \u00B7 strategy? ${rules.line} | ")
                assertTrue("the front: $name", status.startsWith(front))
                if (dropped) assertTrue("the word about the enemy: $name", Presenter.GONE in status || Presenter.UNREAD in status)
                if (look && doubt != null) assertTrue("the word about the touch: $name", status.endsWith(" (touch: touched)"))
                if (phase == Phase.READY) assertTrue("the plan time: $name", status.endsWith(" | 12.3 s"))
                if (letters(status) == Presenter.STATUS_MOST) cut++ // a line that was too long has exactly the longest length
                widest = maxOf(widest, status.sumOf(::em) * 20)
                count++
            }
        }
        // 56,320 lines of the bar (work order 157: UNSURE is a row more; work order 159: each one also with `no ER` in front; review 162: two lines of the rules with signs; work order 172: each one also with
        // `no Go`); the widest one has 1,771 of the 1,810 pixels of two lines in this model, and 5,859 of them have the longest length: they lost the end of their text (with NO TOUCH and another switch in front the
        // longest line has two or four letters less, and is not counted here). Issue #134: 6,487 of the first 28,160 before the words in front of a long text could go, and 3,241 after it
        assertEquals(listOf(56320, 1771, 5859), listOf(count, widest.toInt(), cut))
        // a text that fits is not changed, and a cut text ends with the mark
        assertEquals("W12 | " + "x".repeat(164), bar(view(Phase.IDLE, "x".repeat(164), wave = 12)).status)
        assertEquals("W12 | " + "x".repeat(163) + "\u2026", bar(view(Phase.IDLE, "x".repeat(165), wave = 12)).status)
        assertEquals("a sign in the text counts as two letters too", "W12 | " + "\u706B".repeat(81) + "\u2026", bar(view(Phase.IDLE, "\u706B".repeat(90), wave = 12)).status)
        assertEquals("the end stays, and `look at the game` goes for more of the text", "W12 | " + "x".repeat(149) + "\u2026 (touch: late)", presenter.bar(view(Phase.IDLE, "x".repeat(165), look = true, wave = 12), Form(noTouch = false), "late").status)
    }

    @Test
    fun `a Use without an answer - each rest says the one way on, whole in two lines, and the line of the rules gives way for it`() {
        // Issue #138. The words of the owner stand behind each reason. The rules that the PC said last are in front with `strategy?`. Where there is no room for the two, "not known: tap Strategy" stands in their place
        val said = "The PC did not answer to Use. Tap Strategy, then Use."
        assertEquals(said, NO_ANSWER)
        val fire = Rules("never 1st: \u706B", false)
        fun held(text: String, code: String? = null, look: Boolean = false, unknown: Boolean = false, phone: String? = null, rules: Rules = fire, news: String? = null) = view(Phase.IDLE, text, code, look, said = phone, listed = true, rules = rules, unknown = unknown, unanswered = true, news = news)
        val front = "W2 \u00B7 strategy? never 1st: \u706B | "
        assertEquals(listOf("W2 \u00B7 not known: tap Strategy | Look at the game. $said", Tone.LOOK), bar(held("No connection. $said", "timeout", look = true, unknown = true, phone = said)).let { listOf(it.status, it.tone) })
        assertEquals(listOf(front + said, Tone.LOOK), bar(held(said)).let { listOf(it.status, it.tone) })
        assertEquals("a plain rest", front + said, bar(held("Wave 2")).status)
        assertEquals("a rest with a text of its own", "${front}Stopped. $said", bar(held("Stopped")).status)
        assertEquals("the PC did answer, and said no", "${front}The PC is still busy. Tap Strategy, then Use.", bar(held("x", "busy")).status)
        assertEquals("a text that names the key already", "${front}The list of rules on the PC is new. Tap Strategy again.", bar(held("x", "options_changed", phone = ByHand.CHANGED)).status)
        assertEquals("what was cleared stands behind it", "$front$said New wave. Cleared: total 5+.", bar(held(said, news = "New wave. Cleared: total 5+.")).status)
        // the other phases have their own way on. The rules are to check in each of them
        assertEquals("${front}Strategy: asking the PC", bar(view(Phase.SENDING, "Strategy: asking the PC", listed = true, rules = fire, unanswered = true)).status)
        assertEquals("${front}Look at the game. Same enemy: tap Plan or Strategy. New enemy: tap Next wave.", bar(view(Phase.UNSURE, "Wave 2", look = true, listed = true, rules = fire, unanswered = true)).status)
        assertEquals("${front}The wave has changed. New wave: tap Strategy or Next wave.", bar(view(Phase.CHANGED, "The wave has changed.", listed = true, rules = fire, unanswered = true)).status)
        val panel = bar(view(Phase.RULES, "Strategy: tap the choices. Then Use", listed = true, rules = fire, unanswered = true, panel = Draft.of(options(), emptyMap())))
        assertEquals("${front}Strategy: tap the choices. Then Use", panel.status)
        assertTrue(panel.panel!!.head, panel.panel!!.head.startsWith("Strategy of wave 2 | counts now: strategy? never 1st: \u706B | "))
        assertFalse("without such a Use nothing of it", "Use" in bar(listed(Phase.IDLE, "Wave 2", fire)).status || "strategy?" in bar(listed(Phase.IDLE, "Wave 2", fire)).status)

        fun letters(text: String) = text.length + text.count { it > '\u2E80' }
        val signs = "\u6C34\u706B\u6728\u5149\u5FC3"
        val every = listOf("plain", "never 1st: \u706B", "never: Fire \u00B7 shield: keep 1 \u00B7 first 5+ \u00B7 +2".take(40), "must: $signs \u00B7 2\u6D88: $signs", "2\u6D88 1st: $signs (1 turn) \u00B7 \u8F49\u5316 30 (1 turn) \u00B7 shield: clear none +8")
        // the longest words of the PC about a Use: the title of the longest row, a pair of the list, and a Use that came late
        val refusals = listOf("The PC does not take this rule: Enhanced runes, 1st batch. The rules did not change.", "One colour cannot be in 'Must clear, 1st batch' and in 'Not in 1st batch'.", "That Use came late or was for another wave: it changed no rule. Check the rules.")
        var shown = 0
        for (line in every) for (open in listOf(true, false)) for (dropped in listOf(true, false)) for (look in listOf(true, false)) for (noTouch in listOf(true, false)) for (enemyRead in listOf(true, false)) for (noGo in listOf(true, false)) for (phone in refusals + null) {
            val v = view(Phase.IDLE, "Wave 12", "rules_refused".takeIf { phone != null }, look, wave = 12, dropped = dropped, said = phone, listed = true, rules = Rules(line, open), unanswered = true, go = GoNow(noGo))
            val status = presenter.bar(v, Form(noTouch = noTouch, enemyRead = enemyRead)).status
            val switches = (if (noTouch) "NO TOUCH | " else "") + (if (enemyRead) "" else "no ER | ") + if (noGo) "no Go | " else ""
            assertTrue(status, letters(status) <= Presenter.STATUS_MOST && lines(status) <= 2)
            val ruled = status.startsWith("${switches}W12 \u00B7 strategy? $line | ")
            assertTrue("the rules, or the way on in their place: $status", ruled || status.startsWith("${switches}W12 \u00B7 not known: tap Strategy | "))
            if (phone == null) assertTrue("the words of the owner are whole: $status", status.endsWith(said))
            else assertTrue("the way on: $status", status.endsWith(Presenter.USE_FIRST) || !ruled)
            if (letters("${switches}W12 \u00B7 strategy? $line | ${if (dropped) "${Presenter.GONE} " else ""}${phone?.let { "$it ${Presenter.USE_FIRST}" } ?: said}") <= 166) assertTrue("the rules stay where there is room: $status", ruled)
            if (ruled) shown++
        }
        assertEquals("lines with the rules in front, of 1,280", 672, shown)
    }

    @Test
    fun `the longest line with the two rules that are always named - two lines, and the caution and the combos stay whole while Go can touch`() {
        // Work order 171: 2\u6D88 and the shield rule never stand behind `+N`, so this line has up to 52 letters in the place of 40. Then the END of the text gives way.
        val signs = "\u6C34\u706B\u6728\u5149\u5FC3"
        val long = "2\u6D88 1st: $signs (1 turn) \u00B7 shield: clear none +6"
        fun letters(text: String) = text.length + text.count { it > '\u2E80' }
        assertEquals(52, letters(long))
        for ((line, kind) in listOf(long to "two_match_first", "2\u6D88 1st: \u6C34\u706B (1 turn) \u00B7 shield: keep 1+ +2" to "two_match_first", "2\u6D88: $signs (1 turn) \u00B7 shield: clear none +6" to "two_match"))
            for (open in listOf(true, false)) for (noTouch in listOf(true, false)) for (enemyRead in listOf(true, false)) for (noGo in listOf(false, true)) {
                val text = "First live use ($kind): look at the path before Go. 10 combos, first 10"
                presenter.bar(view(Phase.PLANNING, wave = 12), Form(noTouch = false))
                now += 12_340
                val status = presenter.bar(view(Phase.READY, "$text. first live use ($kind): this board has a rule for runes that clear in twos", wave = 12, listed = true, rules = Rules(line, open), go = GoNow(noGo, why = WhyGo.FIRST_LIVE.takeIf { noGo })), Form(noTouch = noTouch, enemyRead = enemyRead)).status
                val front = (if (noTouch) "NO TOUCH | " else "") + (if (enemyRead) "" else "no ER | ") + (if (noGo) "no Go | " else "") + "W12 \u00B7 ${if (open) "strategy? " else ""}$line | "
                assertTrue(status, status.startsWith(front) && status.endsWith(" | 12.3 s") && letters(status) <= Presenter.STATUS_MOST)
                assertTrue("${lines(status)} lines: $status", lines(status) <= 2)
                val said = if (text in status || !noGo) text else text.replace(" at the path", "") // work order 172: a third word in front, and the caution is shorter
                assertTrue("the caution: $status", "$front${said.substringBefore(" 10 combos")}" in status)
                if (!noTouch) assertTrue("the combos: $status", said in status)
            }
    }

    @Test
    fun `the longest line with the three rules that are always named - two lines, what he must do and the combos stay whole, and in the lines of every day the word about the turn too`() {
        // Work order 173: the runes that turn never stand behind `+N` either. A path with them has two or three names of a first live use, and one more with 2\u6D88: the bar has the first name and how many more, and no name
        // when what he must do, the combos and the word about the turn had no room beside it (review 173P, L2; with NO TOUCH too: L3)
        val turned = "\u8F49\u5316"
        val signs = "\u6C34\u706B\u6728\u5149\u5FC3"
        val long = "2\u6D88 1st: $signs (1 turn) \u00B7 $turned 30 (1 turn) \u00B7 shield: clear none +8" // the longest one of `options.line`
        fun letters(text: String) = text.length + text.count { it > '\u2E80' }
        assertEquals(71, letters(long))
        val some = "turned_runes+turned_number"
        val every = listOf("$turned 5" to some, "$turned 5 (1 turn)" to "$some+turned_start", "first 5+ \u00B7 $turned 10" to "turned_runes", "2\u6D88: \u6C34\u706B \u00B7 $turned 5 (1 turn)" to "two_match+$some") // the lines of every day
        val names = mapOf(some to "turned_runes + 1 more", "$some+turned_start" to "turned_runes + 2 more", "turned_runes" to "turned_runes", "two_match+$some" to "two_match + 2 more", "two_match_first+$some+turned_start" to "two_match_first + 3 more",
            "grid+two_match_first+$some+turned_start+shocked_series" to "grid + 5 more")
        var named = 0
        val over = "$turned (1 turn) is over"
        for (word in listOf(over, "Was the last move played? $turned (1 turn) still counts")) for ((line, kind) in every + (long to "two_match_first+$some+turned_start") + (long to "grid+two_match_first+$some+turned_start+shocked_series")) for (open in listOf(true, false)) for (noTouch in listOf(true, false)) for (enemyRead in listOf(true, false)) {
            presenter.bar(view(Phase.PLANNING, wave = 12), Form(noTouch = false))
            now += 12_340
            val status = presenter.bar(view(Phase.READY, "First live use ($kind): look at the path before Go. ${plan.brief}. $word${if (word == over) ": the $turned of the battle counts again" else ""}. first live use ($kind): this board has runes that turn", wave = 12, listed = true, rules = Rules(line, open)), Form(noTouch = noTouch, enemyRead = enemyRead)).status
            val front = (if (noTouch) "NO TOUCH | " else "") + (if (enemyRead) "" else "no ER | ") + "W12 \u00B7 ${if (open) "strategy? " else ""}$line | "
            assertTrue(status, status.startsWith(front) && status.endsWith(" | 12.3 s") && letters(status) <= Presenter.STATUS_MOST)
            assertTrue("${lines(status)} lines: $status", lines(status) <= 2)
            val whole = "First live use (${names.getValue(kind)}): look at the path before Go"
            val said = listOf(whole, "First live use: look before Go", "Look before Go").firstOrNull { "$front$it. ${plan.brief}" in status }
            assertNotNull("what he must do, and the combos: $status", said)
            if (said == whole) named++
            if (line != long) assertTrue("the word about the turn: $status", "$front$said. ${plan.brief}. $word" in status)
            if (line != long && !noTouch && word == over) assertEquals("the names stay where they have room: $status", whole, said)
        }
        assertEquals("the lines with the names: of the 32 of every day with each of the two words", 28 + 2, named)
        assertTrue("two short names stay whole", "First live use (sticky+lock_glow): look at the path before Go. " in bar(view(Phase.READY, "First live use (sticky+lock_glow): look at the path before Go. ${plan.brief}", wave = 12, listed = true, rules = plain)).status)
        // Review REL5, L2: another battle that the PC did not see begin. `Turns.ready` puts its name in front of the caution (`TwosStayTest`, `another battle that ...`), and it is whole in each line, also in the longest one
        for (line in listOf("$turned 5", "2\u6D88: \u6C34\u706B \u00B7 $turned 5 (1 turn)", long)) for (kind in names.keys) for (noTouch in listOf(true, false)) for (enemyRead in listOf(true, false)) for (noGo in listOf(true, false)) {
            val text = "Another battle. First live use ($kind): look at the path before Go. ${plan.brief}. Check 2\u6D88 and $turned. first live use ($kind): this board has runes that turn"
            val status = presenter.bar(view(Phase.READY, text, wave = 12, listed = true, rules = Rules(line, true), go = GoNow(noGo, why = WhyGo.STRATEGY.takeIf { noGo })), Form(noTouch = noTouch, enemyRead = enemyRead)).status
            assertTrue(status, " | Another battle. " in status && lines(status) <= 2)
            if (!noTouch) assertTrue("what he must do, and the combos: $status", listOf("First live use (${names.getValue(kind)}): look at the path before Go", "First live use (${names.getValue(kind)}): look before Go", "First live use: look before Go", "Look before Go").any { "Another battle. $it. ${plan.brief}" in status })
        }
        // Review REL5, L1: two names with 19 or 20 letters are one word that the bar does not break, and with some lines of the rules it left such a hole that the line needed a third row
        for (kind in listOf("sticky+lock_glow", "lock_glow+two_match", "sticky+turned_number", "grid+shocked_series")) for (n in 1..40) for (open in listOf(true, false)) for (enemyRead in listOf(true, false)) for (noGo in listOf(true, false)) for (word in listOf("", ". " + "x yz ".repeat(30))) {
            val rule = "keep: x \u00B7 total 5+ \u00B7 time 2.5 s \u00B7 path 12".take(n).trim() // words as those of the service, in each length
            val v = view(Phase.READY, "First live use ($kind): look at the path before Go. ${plan.brief}$word", wave = 12, listed = true, rules = Rules(rule, open), go = GoNow(noGo, why = WhyGo.FIRST_LIVE.takeIf { noGo }))
            val status = presenter.bar(v, Form(noTouch = false, enemyRead = enemyRead)).status
            assertTrue("${lines(status)} lines: $status", lines(status) <= 2)
            assertTrue(status, plan.brief in status)
        }
        // another text of READY, and another phase: nothing is taken away
        val other = "Look at the path before Go. ${plan.brief}. " + "x".repeat(200)
        assertTrue("Look at the path before Go. ${plan.brief}" in bar(view(Phase.READY, other, wave = 12, listed = true, rules = Rules(long, true))).status)
        assertTrue("First live use ($some)" in bar(view(Phase.IDLE, "First live use ($some): auto does not play this board. ${"x".repeat(200)}", wave = 12, listed = true, rules = Rules(long, true))).status)
    }

    @Test
    fun `a chance of the path is never cut - the names of the kinds go for it, then the words tap Strategy, then the end of the longest lines of the rules, and never the word that a rule is to check`() {
        // Work order 179 (2026-12-28): he must always see `\u706B stays 79%`, also with NO TOUCH on, beside a first live use, and while the rules are to check. The texts are those of `Turns.ready` (`NoGoTest`)
        fun letters(text: String) = text.length + text.count { it > '\u2E80' }
        val both = "2\u6D88 and \u8F49\u5316"
        val rules = listOf("keep: \u706B", "keep: \u706B \u00B7 2\u6D88: \u706B\u6728\u5FC3", "keep: \u6C34\u706B\u6728 \u00B7 2\u6D88: \u706B\u6728\u5FC3 \u00B7 shield: all", "2\u6D88 1st: \u6C34\u706B\u6728\u5149\u5FC3 (1 turn) \u00B7 \u8F49\u5316 30 (1 turn) \u00B7 shield: clear none +8")
        assertEquals("a usual line, the one of his battle of 2026-12-27, one with 40 letters, and the longest one of `options.line`", listOf(8, 22, 40, 71), rules.map(::letters))
        val kinds = listOf(null, "two_match", "two_match_first+turned_runes+turned_number+turned_start")
        val gone = java.util.TreeMap<String, Int>()
        for (line in rules) for (chances in listOf(listOf("\u706B stays 79%"), listOf("<= 4 holds 97%"), listOf("\u6C34\u706B\u6728\u5149\u6697 stay 100%", "<= 20 holds 100%"))) for (kind in kinds)
            for (word in listOf(null, "2\u6D88 (1 turn) is over.", "Was the last move played? $both (1 turn) still count.")) for ((open, battle) in listOf(false to false, true to false, true to true))
                for (noTouch in listOf(true, false)) for (enemyRead in listOf(true, false)) for (noGo in listOf(true, false)) {
                    val p = Plan("p1", 12, "f1", route, emptyList(), 10, 12, chances, null, null, null, kind)
                    val why = if (!noGo) null else if (kind != null) WhyGo.FIRST_LIVE else if (open) WhyGo.STRATEGY else null
                    val check = if (!open) null else if (battle) "Check $both" else "Check it: tap Strategy"
                    val texts = listOfNotNull("Another battle".takeIf { battle }, p.caution, why?.text, p.brief) + chances + listOfNotNull(check, word, "first live use (x): this board has a rule that no live wave has proven: look at the path before Go")
                    presenter.bar(view(Phase.PLANNING, wave = 12), Form(noTouch = false))
                    now += 12_340
                    val text = texts.reduce { a, b -> a + (if (a.endsWith(".")) " " else ". ") + b }
                    val v = View(Phase.READY, text, null, emptyList(), false, 12, false, p, null, false, null, listed = true, rules = Rules(line, open), go = GoNow(noGo, why = why))
                    val status = presenter.bar(v, Form(noTouch = noTouch, enemyRead = enemyRead)).status
                    val name = "$line, $kind, $open $battle, $word, NO TOUCH $noTouch, Enemy read $enemyRead, no Go $noGo: $status"
                    assertTrue(name, letters(status) <= Presenter.STATUS_MOST && lines(status) <= 2 && status.endsWith(" | 12.3 s"))
                    val whole = (listOf(p.brief) + chances).joinToString(". ")
                    assertTrue("the combos and each chance: $name", "$whole." in status || "$whole\u2026" in status || "$whole |" in status)
                    val head = status.substringAfter("W12 \u00B7 ").substringBefore(" | ")
                    assertTrue("the front: $name", status.startsWith((if (noTouch) "NO TOUCH | " else "") + (if (enemyRead) "" else "no ER | ") + (if (noGo) "no Go | " else "") + "W12 \u00B7 ") && (if (open) "strategy? " else "") + line == head || (head.endsWith("\u2026") && (!open || head.startsWith("strategy? "))))
                    // what gave way, in this order
                    val named = "First live use (" in status
                    val short = open && "$whole. $check" !in status
                    val cut = head.endsWith("\u2026")
                    // (with "no Go" the reason for Go says it in front of the combos: then the second word is the first one that gives way)
                    if (open) assertTrue("the word that a rule is to check: $name", "$whole. Check it" in status || "$whole. Check $both" in status || " | strategy" in " | $head" && "Check the strategy before Go. ${p.brief}" in status)
                    if (named) assertFalse("the names go first: $name", short || cut)
                    if (cut && open) assertTrue("then the words tap Strategy: $name", short)
                    if (cut && kind != null) assertTrue("a line of the rules gives way last: $name", " | Look before Go. " in status || " | Another battle. Look before Go. " in status)
                    if (cut && chances.size == 1) assertTrue("with one chance only the longest line, or one with 40 letters with NO TOUCH on after another battle has begun: $name", letters(line) == 71 || (letters(line) == 40 && noTouch && battle))
                    if (kind != null) gone.merge("${chances.size}: " + (if (named) "all" else "no names") + (if (short) ", Check it" else "") + if (cut) ", a cut line of ${letters(line)}" else "", 1, Int::plus)
                }
        // beside a first live use, with the largest numbers of a path, 288 lines for each line of the rules with one chance and 144 with two
        assertEquals(
            "how often each of them, with one chance and with two",
            "{1: all=215, 1: no names=443, 1: no names, Check it=326, 1: no names, Check it, a cut line of 40=12, 1: no names, Check it, a cut line of 71=150, 1: no names, a cut line of 71=6, " +
                "2: all=45, 2: no names=133, 2: no names, Check it=182, 2: no names, Check it, a cut line of 22=18, 2: no names, Check it, a cut line of 40=60, 2: no names, Check it, a cut line of 71=96, 2: no names, a cut line of 71=42}",
            gone.toString(),
        )
    }

    @Test
    fun `a refused Go with a long text - the chance is whole or it is not there, and never the half of a number`() {
        // The text of the PC stands in front of the combos and names the key to tap: the two of today, and one of each length up to the 90 letters that the PC promises. With the longest line of the rules in front there is
        // no room for all of it
        val today = listOf("The picture was too old. Tap Go again.", "A rune was not clear under the green grid. Tap Go again.")
        val every = today + (46..76).map { "The light of a rune is not clear here. ".repeat(3).take(it).trim() + " Tap Go again." }
        val rules = listOf("keep: \u706B", "2\u6D88 1st: \u6C34\u706B\u6728\u5149\u5FC3 (1 turn) \u00B7 \u8F49\u5316 30 (1 turn) \u00B7 shield: clear none +8")
        val not = every.map { said ->
            rules.sumOf { line ->
                (0..15).count { n -> // each switch, and a first live use or not
                    val noGo = n and 1 == 1
                    val p = Plan("p1", 12, "f1", route, emptyList(), 10, 12, listOf("\u706B stays 79%"), null, null, null, "two_match".takeIf { n and 2 == 2 })
                    val v = View(Phase.READY, "x", "capture_too_old", emptyList(), false, 12, false, p, null, false, said, listed = true, rules = Rules(line, true), go = GoNow(noGo, why = WhyGo.REFUSED.takeIf { noGo }))
                    val status = presenter.bar(v, Form(noTouch = n and 4 == 4, enemyRead = n and 8 == 0)).status
                    assertTrue(status, lines(status) <= 2 && " \u00B7 strategy?" in status)
                    ("${p.brief}. \u706B stays 79%" !in status).also { if (it) assertFalse(status, "${p.brief}. \u706B" in status) }
                }
            }
        }
        assertEquals("of 32 lines with each of the two texts of today", listOf(0, 2), not.take(today.size))
        assertTrue("and with the longest text: ${not.last()}", not.last() in 10..20)
    }

    @Test
    fun `his battle of 2026-12-27 - the rules are to check, a first live use and Never clear, with each switch in front`() {
        val rules = Rules("keep: \u706B \u00B7 2\u6D88: \u706B\u6728\u5FC3", true)
        val pairs = "Pairs of \u706B did not clear. Does 2\u6D88 count in the 1st batch only? Tap Strategy."
        val p = Plan("p1", 1, "f1", route, emptyList(), 2, 2, listOf("\u706B stays 82%"), null, null, null, "two_match")
        fun line(noTouch: Boolean, noGo: Boolean): String {
            val v = View(Phase.READY, "${p.caution}. ${p.brief}. \u706B stays 82%. Check it: tap Strategy. $pairs", null, emptyList(), false, 1, false, p, null, false, null, listed = true, rules = rules, go = GoNow(noGo, why = WhyGo.FIRST_LIVE.takeIf { noGo }))
            return presenter.bar(v, Form(noTouch = noTouch, enemyRead = false)).status
        }
        val head = "W1 \u00B7 strategy? ${rules.line}"
        val said = "2 combos, first 2. \u706B stays 82%. Check it: tap Strategy. Pairs of" // the app of before: "2 combos, first 2. Check it: tap Strategy. Pairs of ...", and with NO TOUCH on nothing of the chance
        assertEquals(
            listOf("no ER | HEAD | First live use (two_match): look at the path before Go. $said\u2026", "NO TOUCH | no ER | HEAD | First live use: look before Go. $said \u706B did not\u2026",
                "no ER | no Go | HEAD | First live use (two_match): look before Go. $said \u706B \u2026", "NO TOUCH | no ER | no Go | HEAD | First live use: look before Go. $said \u2026"),
            listOf(line(false, false), line(true, false), line(false, true), line(true, true)).map { it.replace(head, "HEAD") },
        )
    }

    @Test
    fun `the question about another enemy is whole in two lines - with both switches in front and with each strategy in which it can come`() {
        // Work order 162 round 2: the service asks it only with Enemy read OFF and only while no rule is about the enemy (bridge/options.py, `enemy`): then nothing is "to check" and no word about the enemy is gone.
        val question = "Another enemy? New battle or wave: tap Next wave. The same enemy: tap Auto again."
        val signs = "\u6C34\u706B\u6728\u5149\u5FC3" // five signs: the longest colour set (six are "all 6")
        for (line in listOf("plain", "total most", "first try most \u00B7 time 4.5 s", "2\u6D88 later: $signs", "2\u6D88 1st: $signs \u00B7 time 4.5 s", "total most \u00B7 2\u6D88 later: $signs \u00B7 +1")) for (noTouch in listOf(true, false)) for (noGo in listOf(false, true)) {
            val v = view(Phase.IDLE, "a text of the tools", "another_enemy", look = true, wave = 12, said = question, listed = true, rules = Rules(line, false), go = GoNow(noGo))
            val status = presenter.bar(v, Form(noTouch = noTouch, enemyRead = false)).status
            val front = (if (noTouch) "NO TOUCH | " else "") + "no ER | " + (if (noGo) "no Go | " else "") + "W12 \u00B7 $line | "
            assertTrue(status, status == "${front}Look at the game. $question" || (noGo && status == front + question)) // the brown bar says the first words too
            assertTrue("${lines(status)} lines: $status", lines(status) <= 2)
        }
    }

    @Test
    fun `the key Auto waits one second and a half in front of the question about another enemy - a double tap on Auto is no answer`() {
        // Review 159 round 2, R2-L3. The question comes 0.7 to 2.6 s after the tap on Auto, and the next tap on the same key says "the same enemy": then auto plays.
        val rest = KeyRest(object : Clock {
            override fun now() = now
            override fun sleep(ms: Long) = Unit
        })
        fun show(phase: Phase, code: String? = null) = bar(view(phase, "a text of the tools", code, look = code != null, said = "A text.", listed = true, rules = plain)).places.also(rest::set)
        fun long(code: String?) = show(Phase.IDLE, code).filter { it.restMs != KeyRest.DEAD_MS }.map { it.label to it.restMs }
        assertEquals(listOf("Auto" to 1_500L), long("another_enemy"))
        for (code in listOf(null, "enemy_rule", "rules_check", "battle_over", "wave_unsure", "wave_not_same")) assertEquals("each other text: half a second, as before ($code)", emptyList<Any>(), long(code))
        val auto = show(Phase.IDLE).indexOfFirst { it.label == "Auto" }
        now += 60_000
        assertTrue("the first tap", rest.takes(auto))
        show(Phase.PLANNING)
        now += 700
        show(Phase.IDLE, "another_enemy")
        assertEquals("the second tap, and taps 0.5 s, 1.0 s and 1.499 s after the question came", List(4) { false }, listOf(0L, 500L, 500L, 499L).map { now += it; rest.takes(auto) })
        show(Phase.IDLE, "another_enemy") // the same bar again does not begin the time again
        now += 1
        assertTrue("a tap after one second and a half is his answer", rest.takes(auto))
    }

    @Test
    fun `a status line that is too long first loses the words that the bar says in another way - so the key to tap at the end of the text stays`() {
        // Issue #134 (review 153, L6). The longest line of the rules, both switches in front, the word about the enemy gone, and the texts whose end names the key
        val rules = Rules("must: Water \u00B7 every: 5 colours \u00B7 path 12", true)
        assertEquals(40, rules.line.length)
        fun line(v: View, noTouch: Boolean = true) = presenter.bar(v, Form(noTouch = noTouch)).status
        val check = "The enemy may have changed. Tap Strategy, then Use, then Auto."
        val long = listed(Phase.IDLE, "x", rules, code = "rules_check", look = true, dropped = true, said = ByHand.CHECK)
        assertEquals("NO TOUCH | W2 \u00B7 strategy? ${rules.line} | Enemy read is gone. $check", line(long))
        assertEquals(Tone.LOOK, bar(long).tone)
        // in the order of what the bar says in another way: first `look at the game`, which the brown bar says too, then the second half of the word about the enemy
        assertEquals("W2 \u00B7 strategy? ${rules.line} | ${Presenter.UNREAD} $check", line(long, noTouch = false))
        assertEquals("W2 \u00B7 plain | Look at the game. ${Presenter.UNREAD} $check", line(listed(Phase.IDLE, "x", plain, code = "rules_check", look = true, dropped = true, said = ByHand.CHECK), noTouch = false))
        // the refusal of a set: the title of the rule and the second sentence are whole
        val refused = "The PC does not take this rule: Non-Heart combos, 1st batch. The rules did not change."
        assertEquals("NO TOUCH | W2 \u00B7 strategy? ${rules.line} | $refused", line(listed(Phase.IDLE, "x", rules, code = "rules_refused", look = true, said = refused)))
        // nobody knows the wave: both keys are named
        assertEquals("NO TOUCH | W2 \u00B7 strategy? ${rules.line} | ${Presenter.UNREAD} ${Presenter.WHICH}", line(listed(Phase.UNSURE, "", rules, look = true, dropped = true)))
    }

    /** How many lines a text of the panel has in a view with this width, in its smallest letters, with the model of the width of a letter. */
    private fun lines(text: String, width: Int): Int {
        var lines = 1
        var used = 0.0
        for (word in text.split(' ')) {
            val wide = word.sumOf(::em) * RulesView.SMALLEST
            if (used == 0.0) used = wide else if (used + em(' ') * RulesView.SMALLEST + wide <= width) used += em(' ') * RulesView.SMALLEST + wide else { lines++; used = wide }
        }
        return lines
    }

    @Test
    fun `the head of the panel names every mark - three lines at most, whatever counts now, the first marks whole, and how many more there are`() {
        // Work order 178: he does not see each row at each moment. The marks of the whole list in its order, one more at each step: the last key of a row that still takes a tap
        val long = options(LongList.of(40))
        val drafts = ArrayList(listOf(Draft.of(long, emptyMap())))
        for (row in long.wave) row.choices.lastOrNull { drafts.last().takes(row.id, it.value) }?.let { drafts += drafts.last().tap(row.id, it.value)!! }
        assertTrue("${drafts.size}", drafts.size > 30)
        fun fits(text: String) = text.split('\n').sumOf { lines(it, PanelPlace.HEAD_WIDTH) } <= 3
        val rules = listOf("plain", "total 5+ \u00B7 never: \u6C34 \u00B7 path 12", "2\u6D88 1st: \u6C34\u706B\u6728\u5149\u5FC3 (1 turn) \u00B7 \u8F49\u5316 30 (1 turn) \u00B7 shield: clear none +8")
        val whole = HashMap<String, Int>()
        for (line in rules) for (team in listOf("", "1-28", "a".repeat(48))) for (draft in drafts) {
            val panel = presenter.bar(listed(Phase.RULES, "x", Rules(line, true), draft), Form(team = team, fast = false)).panel!!
            val words = draft.flags().map { (id, value) -> long.words(id, value)!! }
            assertEquals(words, panel.marks)
            val head = panel.headline(::fits)
            assertTrue(head, fits(head) && "counts now: strategy? $line" in head)
            val said = head.substringAfter("\nMarked: ").split(" \u00B7 ")
            val named = said.filterNot { it.startsWith("+") }
            if (words.isEmpty()) assertEquals(listOf("nothing"), said) else {
                assertEquals("the first ones, each one whole", words.take(named.size), named)
                assertEquals("and never one left out in silence", if (named.size == words.size) emptyList() else listOf("+${words.size - named.size}"), said - named.toSet())
                if (named.size == words.size) whole.merge("$line|$team", named.size, ::maxOf)
            }
            assertTrue("the words about the search are there, or a mark in their place", "search: Full" in head || " | \u2026\n" in head)
        }
        assertEquals("so many marks are named whole: with a plain wave, with a usual line, and with the longest one", listOf(4, 4, 2), rules.map { whole["$it|1-28"] })
    }

    @Test
    fun `the texts of the panel fit in its views - the head with the longest line of the rules and the longest team, and each title of the lists`() {
        // Issue #134 (review 153, L8), with the model of the width of a letter. The word of a part has a line of its own, so no title takes it away
        val room = Place.WIDTH - 50 - NoGoKey.WIDTH - 12 // the switch "no Go" is at the right end of the head (work order 172)
        assertEquals(room, PanelPlace.HEAD_WIDTH)
        val head = presenter.bar(listed(Phase.RULES, "x", Rules("must: Water \u00B7 every: 5 colours \u00B7 path 12", true), Draft.of(options(), emptyMap())), Form(team = "a".repeat(48))).panel!!.head
        assertTrue("$head", lines(head, room) <= 3)
        // work order 171: only 2\u6D88 beside the shield rule makes the line longer than 40 letters
        val twos = presenter.bar(listed(Phase.RULES, "x", Rules("2\u6D88 1st: \u6C34\u706B\u6728\u5149\u5FC3 (1 turn) \u00B7 shield: clear none +6", true), Draft.of(options(), emptyMap())), Form(team = "a".repeat(48), fast = false)).panel!!.head
        assertTrue("$twos", lines(twos, room) <= 3)
        val today = Options.of(Fields.of(Json.parse(ByHand.RECORDED), "answer"))
        val turned = Options.of(Fields.of(Json.parse(ByHand.NUMBER), "answer"))
        val long = options(LongList.of(40)) // work order 178
        assertEquals("the list of the service for an app of before, for one of work order 173, for one that scrolls, and the room", listOf(12, 13, 40, 40), listOf(today, turned, long).map { list -> list.wave.sumOf { it.height } } + Options.MOST_LINES)
        for (row in options().wave + today.wave + turned.wave + long.wave) assertTrue(row.title, lines(row.title, RulesView.TITLE_WIDTH) <= if (row.count != null || row.lines.first().first().part == null) 3 else 2)
        val all = "2\u6D88 1st: \u6C34\u706B\u6728\u5149\u5FC3 (1 turn) \u00B7 \u8F49\u5316 30 (1 turn) \u00B7 shield: clear none +8" // the longest line of the rules, in the head of the panel
        val rules = presenter.bar(listed(Phase.RULES, "x", Rules(all, true), Draft.of(turned, emptyMap())), Form(team = "1-28")).panel!!.head
        assertTrue(rules, all in rules && lines(rules, room) <= 3) // in the width of today, beside the switch (review REL5, L4)
        val view = PaneRig.source("RulesView.kt")
        assertEquals("a cut has a mark: the head, and each title and each part (the texts without a box)", 2, Regex("ellipsize = TextUtils\\.TruncateAt\\.END").findAll(view).count())
        assertTrue("if (face.ground == null) {" in view.substringBeforeLast("ellipsize = TextUtils.TruncateAt.END"))
    }

    @Test
    fun `the panel draws each entry of the list of the service and nothing else - a list of 0, of 1 and of 14 rows that is made for the test`() {
        for (n in listOf(0, 1, 14)) {
            val made = options(ByHand.made(n))
            val bar = bar(listed(Phase.RULES, "x", plain, Draft.of(made, emptyMap())))
            val panel = bar.panel!!
            assertEquals("$n rows, in the order of the list", (1..n).map { "Title of row $it" }, panel.rows.map { it.title })
            for ((i, row) in panel.rows.withIndex()) {
                val r = i + 1
                assertEquals("row $r: one line of keys, without a part", listOf(1, null), listOf(row.lines.size, row.lines[0].part))
                assertEquals("row $r: each choice with the label of the service", (1..minOf(r, 6)).map { "label $r.$it" }, row.lines[0].keys.map { it.label })
                assertEquals("row $r: each key sends the row and the value of the service", (1..minOf(r, 6)).map { "id-$r" to "v$r.$it" }, row.lines[0].keys.map { (it.tap as Tap.Mark).let { t -> t.id to t.value } })
                assertTrue("row $r: no mark", row.lines[0].keys.none { it.on })
            }
            assertEquals("no key more than the choices of the list", (1..n).sumOf { minOf(it, 6) }, panel.keys.size)
            assertEquals("Strategy of wave 2 | counts now: plain | search: Fast", panel.head)
            assertNull(panel.note)
            // nothing else: each text of the rows is a text of the list
            val known = made.wave.flatMap { e -> listOf(e.title) + e.choices.map { it.label } }.toSet()
            assertEquals(emptySet<String>(), (panel.rows.map { it.title } + panel.keys.map { it.label }).toSet() - known)
        }
        // no name of an option, no value and no title of the list of the design is in the code of the app: the panel can only come from the list
        val list = options()
        val names = list.wave.flatMap { e -> listOf(e.id) + e.choices.map { it.value } }.filter { it.length >= 4 }.toSet()
        assertTrue(names.containsAll(listOf("--first-combos", "--shield-rule", "keep_one", "clear_none")))
        val main = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "android/app/src/main/kotlin/dev/autospinner/client") }.first { it.isDirectory }
        val sources = main.walkTopDown().filter { it.extension == "kt" }.toList()
        assertTrue(sources.size > 30)
        for (file in sources) file.readText().let { text -> assertEquals(file.name, emptyList<String>(), names.filter { it in text }) }
    }

    @Test
    fun `the panel of the list of the design - a row with parts has a line for each part, a mark is shown, and a value that cannot go with a marked one is grey`() {
        val list = options()
        val draft = Draft.of(list, mapOf("--first-wave-have" to "f", "--first-combos" to "6"))
        val panel = presenter.bar(listed(Phase.RULES, "x", Rules("must: Fire \u00B7 first =6", false), draft), Form(team = "1-28", fast = false, noTouch = false)).panel!!
        assertEquals(list.wave.map { it.title }, panel.rows.map { it.title })
        assertEquals("Strategy of wave 2 | counts now: must: Fire \u00B7 first =6 | search: Full, team 1-28", panel.head)
        val first = panel.rows[0]
        assertEquals(listOf("at least" to listOf("4", "5", "6", "7", "8"), "exactly" to listOf("4", "5", "6", "7", "8")), first.lines.map { line -> line.part to line.keys.map { it.label } })
        assertEquals("the mark: exactly 6, and not at least 6", listOf(false, true), listOf(first.lines[0].keys[2].on, first.lines[1].keys[2].on))
        assertEquals(listOf("at least" to 6, null to 1), panel.rows[1].lines.map { it.part to it.keys.size })
        fun keys(row: Int) = panel.rows[row].lines.flatMap { it.keys }
        assertEquals("Fire is marked in `must clear`, and a tap takes the mark away", listOf(true, Tap.Mark::class.java), keys(2)[1].let { listOf(it.on, it.tap!!.javaClass) })
        assertEquals("Fire cannot be `never` then: the key is grey. Each other colour takes a tap", listOf("Fire"), keys(3).filter { it.tap == null }.map { it.label })
        assertEquals("`clear all` is in no pair with `must clear`", emptyList<String>(), keys(4).filter { it.tap == null }.map { it.label })
        assertEquals(45, panel.keys.size)
        assertEquals("the place of a key in the list is its number for the half second", keys(3)[1], panel.keys[10 + 7 + 6 + 1])
        // rules to check, in the head
        assertEquals("Strategy of wave 2 | counts now: strategy? never: Fire | search: Fast", bar(listed(Phase.RULES, "x", Rules("never: Fire", true), draft)).panel!!.head)
        // a panel only in RULES, and never on a folded bar
        for (phase in Phase.entries - Phase.RULES) assertNull("$phase", bar(listed(phase, "x", plain, draft)).panel)
        assertNull(bar(view(Phase.RULES, folded = true, listed = true, rules = plain, panel = draft)).panel)
    }

    @Test
    fun `the bar while the panel is open - Use and Clear in the places of Go and Re-plan, Back in the place of Stop, and no key where a key opened the panel`() {
        val list = options()
        val marked = Draft.of(list, mapOf("--shield-rule" to "keep_one"))
        val bar = bar(listed(Phase.RULES, "x", plain, marked))
        assertEquals(listOf("", "Use", "Clear", "", "", "Back", "Strategy", ""), bar.places.map { it.label })
        assertEquals(listOf(null, mapOf("--shield-rule" to "keep_one"), Tap.Clear, null, null, Tap.Back, null, null), bar.places.map { (it.tap as? Tap.Use)?.flags ?: it.tap })
        assertNull("no Fold with the panel open", bar.fold!!.tap)
        // the key Strategy opened the panel (in UNSURE behind a question): a second tap on its place, or on the place of Plan, Auto or Next wave, does nothing
        for (phase in listOf(Phase.IDLE, Phase.READY, Phase.UNSURE, Phase.CHANGED, Phase.OVER)) for ((i, key) in bar(listed(phase)).places.withIndex()) {
            if (key.label in setOf("Plan", "Auto", "Next wave", "Strategy")) assertNull("$phase ${key.label}", bar.places[i].tap)
        }
        // no mark: Use is alive (the plain wave, or "they are still right"), and Clear has nothing to clear
        val none = bar(listed(Phase.RULES, "x", plain, Draft.of(list, emptyMap())))
        assertEquals(listOf(emptyMap<String, String>(), null), listOf((none.keys[1].tap as Tap.Use).flags, none.keys[2].tap))
        assertNull(none.panel!!.note)
        // rules of the service that the list itself forbids together: the panel names the pair, and Use is dead until a mark is taken away
        val apart = bar(listed(Phase.RULES, "x", plain, Draft.of(list, mapOf("--first-wave-have" to "f", "--first-wave-no" to "f"))))
        assertEquals(listOf(null, "One colour cannot be 'must clear' and 'never' in the first batch."), listOf(apart.keys[1].tap, apart.panel!!.note))
        val both = options(ByHand.made(3).replace("\"not_together\": []", "\"not_together\": [{\"ids\": [\"id-2\", \"id-3\"], \"rule\": \"both\"}]"))
        assertEquals("a pair without words of the service", Presenter.APART, bar(listed(Phase.RULES, "x", plain, Draft.of(both, mapOf("id-2" to "v2.1", "id-3" to "v3.1")))).panel!!.note)
        // a rule of the wave that the list cannot show: the panel says that Use takes it away
        assertEquals("1 of the rules that count is not in this list: Use takes it away.", bar(listed(Phase.RULES, "x", plain, Draft.of(list, mapOf("--first-attr-combos" to "5+", "--max-moves" to "16")))).panel!!.note)
        assertEquals("2 of the rules that count are not in this list: Use takes them away.", bar(listed(Phase.RULES, "x", plain, Draft.of(list, mapOf("--first-attr-combos" to "5+", "--first-combos" to "3+")))).panel!!.note)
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
