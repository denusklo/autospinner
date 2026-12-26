package dev.autospinner.client.ui

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.Draft
import dev.autospinner.client.net.FakeService
import dev.autospinner.client.net.Fields
import dev.autospinner.client.net.Json
import dev.autospinner.client.net.Options
import dev.autospinner.client.net.Plan
import dev.autospinner.client.net.Rules
import dev.autospinner.client.net.WaveStep
import dev.autospinner.client.net.recorded
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.Phase
import dev.autospinner.client.session.STRATEGY
import dev.autospinner.client.session.Tap
import dev.autospinner.client.session.View
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.io.File
import java.util.concurrent.TimeUnit

/**
 * Work order 157 (issue #142): what the bar says at the end of a battle, after a wave change and after a move that nobody judged; the name of the key that opens the panel; and the way from the end of
 * a battle to a new strategy through the whole app. `PresenterTest` has the other texts and keys of the bar, `BattleOverTest` the state machine.
 */
class StrategyBarTest {
    @get:Rule val hang: Timeout = Timeout(1, TimeUnit.MINUTES) // for a deadlock only: all tests of this class together took 4.5 s on a full PC

    /** The phases in which the app works and waits for nobody. */
    private val BUSY = setOf("STARTING", "PLANNING", "CHECKING", "MOVING", "WATCHING", "STEPPING", "SENDING", "CLOSED")

    private val presenter = Presenter(object : Clock {
        override fun now() = 5_000L
        override fun sleep(ms: Long) = Unit
    })
    private val wood = Rules("never: Wood \u00B7 shield: keep 1", true)
    private val route = listOf(Cell(0, 0), Cell(1, 0))
    private val plan = Plan("p1", 2, "f1", route, emptyList(), 5, 7, emptyList(), null, null, null)

    private fun view(
        phase: Phase, text: String = "x", code: String? = null, look: Boolean = false, said: String? = null, rules: Rules? = Rules("plain", false), listed: Boolean = true, dropped: Boolean = false,
        news: String? = null, ahead: Boolean = false, panel: Draft? = null, wave: Int = 1, read: WaveStep? = null, word: Boolean = false,
    ) = View(phase, text, code, emptyList(), look, wave, false, if (phase == Phase.READY) plan else null, read, dropped, said, word, false, listed, if (listed) rules else null, false, panel, ahead, news)

    private fun bar(v: View, noTouch: Boolean = false) = presenter.bar(v, Form(noTouch = noTouch))
    private fun line(v: View) = bar(v).status
    private fun options() = Options.of(Fields.of(Json.parse(ByHand.answer()), "answer"))

    // ---- the end of a battle

    @Test
    fun `the battle is over - the bar says it in plain words in each view of that phase, on a normal bar, and no key that plans or plays is alive`() {
        val said = "The battle is over. New battle: tap Strategy or Next wave."
        // after the last move in preview (no text of the service), in auto (its text for the stop), and after a refused plan
        val service = "The battle is over. On the board of the next battle: tap Next wave."
        for (v in listOf(view(Phase.OVER, "The battle is over", rules = null), view(Phase.OVER, "The battle is over", "battle_over", said = service, rules = null), view(Phase.OVER, "Stopped", rules = null), view(Phase.OVER, "Wave 1", rules = null))) {
            val bar = bar(v)
            assertEquals(v.text, listOf("W1 | $said", Tone.NORMAL), listOf(bar.status, bar.tone))
            assertEquals(v.text, listOf("Next wave", "Strategy"), bar.places.filter { it.tap != null }.map { it.label })
            assertEquals(v.text, Tap.Fold, bar.fold!!.tap)
        }
        assertEquals("a later reason stands behind it", "W1 | The battle is over. The PC is still busy.", line(view(Phase.OVER, "x", "busy", said = "The PC is still busy.", rules = null)))
        assertEquals("a service without the list: no word about a key that is not there", "W1 | The battle is over. New battle: tap Next wave.", line(view(Phase.OVER, "The battle is over", listed = false)))
        assertEquals("NO TOUCH | W1 | $said", bar(view(Phase.OVER, "The battle is over", rules = null), noTouch = true).status)
        assertFalse("rules of the old battle are never on that bar, also when a view had them", "Wood" in line(view(Phase.OVER, "The battle is over", rules = wood)))
    }

    @Test
    fun `the views of the session of 2026-12-26 - what the bar said then is not what it says now`() {
        // (1) After the move that won the battle the bar was brown and said: "W1 · never: Wood · shield: keep 1 | Look at the game. The picture could not be read." with Plan, Auto and Next wave alive.
        // The service judges that black picture now, and the view is the one of the test above. If a picture is refused all the same, the bar names the keys that lead on:
        val refused = view(Phase.UNSURE, "x", "bad_frame", look = true, said = "The picture could not be read. Capturing again.", rules = wood)
        assertEquals("W1 \u00B7 strategy? ${wood.line} | Look at the game. The picture could not be read. Same enemy: tap Plan or Strategy. New enemy: tap Next wave.", line(refused))
        // (2) In the other stage: "W1 · rules? never: Wood · shield: keep 1 | The wave has changed. wave changed: a bar at 100..441 has no bar before it and ev…", and the key Rules was dead.
        val changed = bar(view(Phase.CHANGED, "The wave has changed.", rules = wood))
        assertEquals("W1 \u00B7 strategy? ${wood.line} | The wave has changed. New wave: tap Strategy or Next wave.", changed.status)
        assertEquals(listOf("Next wave", "Strategy"), changed.places.filter { it.tap != null }.map { it.label })
        // (3) Three taps on Auto got three times: "The enemy may have changed. Check the rules of this wave, then tap Auto."
        assertEquals(
            "W2 \u00B7 strategy? total most | Look at the game. The enemy may have changed. Tap Strategy, then Use, then Auto.",
            line(view(Phase.IDLE, "x", "rules_check", look = true, said = ByHand.CHECK, rules = Rules("total most", true), wave = 2)),
        )
    }

    // ---- the keys that lead on

    @Test
    fun `after a wave change and after a move that nobody judged - the bar names the keys that lead on, and a text that names a tap is not made longer`() {
        val fire = Rules("never: Fire", true)
        fun head(text: String) = "W1 \u00B7 strategy? never: Fire | $text"
        assertEquals(head("Look at the game. Same enemy: tap Plan or Strategy. New enemy: tap Next wave."), line(view(Phase.UNSURE, "Look at the game", look = true, rules = fire)))
        assertEquals(head("Look at the game: is it still wave 1? Same enemy: tap Plan or Strategy. New enemy: tap Next wave."), line(view(Phase.UNSURE, "Look at the game: is it still wave 1?", look = true, rules = fire)))
        val ended = "The HP bar ended. The same enemy: tap Plan, then Yes. A new enemy: tap Next wave."
        assertEquals(head("Look at the game. $ended"), line(view(Phase.UNSURE, "x", "hp_bar_ended", look = true, said = ended, rules = fire)))
        assertEquals(head("The wave has changed. New wave: tap Strategy or Next wave."), line(view(Phase.CHANGED, "The wave has changed.", rules = fire)))
        assertEquals(head("The wave changed. Read the enemy, then tap Strategy or Next wave."), line(view(Phase.CHANGED, "x", "wave_changed", said = "The wave changed. Read the enemy, then tap Next wave.", rules = fire)))
        assertEquals(head("The wave has changed. The PC is still busy. New wave: tap Strategy or Next wave."), line(view(Phase.CHANGED, "x", "busy", said = "The PC is still busy.", rules = fire)))
        // a service without the list has no key Strategy: its texts are those of before
        assertEquals("W1 | Look at the game. x", line(view(Phase.UNSURE, "x", look = true, listed = false)))
        assertEquals("W1 | The wave changed. Read the enemy, then tap Next wave.", line(view(Phase.CHANGED, "x", "wave_changed", said = "The wave changed. Read the enemy, then tap Next wave.", listed = false)))
    }

    @Test
    fun `a refusal that sends the owner to the strategy names the key by the name that it has - only where the bar has that key`() {
        val texts = mapOf(
            "rules_check" to ("The enemy may have changed. Check the rules of this wave, then tap Auto." to "The enemy may have changed. Tap Strategy, then Use, then Auto."),
            "options_changed" to ("The list of rules on the PC is new. Tap Rules again." to "The list of rules on the PC is new. Tap Strategy again."),
            "shield_decision" to ("Shielded runes: choose the shield rule of this wave." to "Shielded runes: tap Strategy and choose the shield rule."),
        )
        for ((code, text) in texts) {
            assertEquals(code, "W1 \u00B7 plain | ${text.second}", line(view(Phase.IDLE, "x", code, said = text.first)))
            assertEquals("$code: without the list the text of the answer", "W1 | ${text.first}", line(view(Phase.IDLE, "x", code, said = text.first, listed = false)))
            assertTrue(code, text.second.length <= 90)
        }
    }

    @Test
    fun `the service names the key by its name of before - the bar has the name of today in each such text of the service`() {
        val table = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "bridge/phone_texts.py") }.first { it.isFile }.readText()
        val texts = Regex("'([^'\\n]*[Tt]ap Rules[^'\\n]*)'").findAll(table).map { it.groupValues[1] }.toList()
        assertTrue("the texts of the service with that name: $texts", "Tap Rules." in texts && texts.size >= 3)
        // `Tap Rules.` is the end of each text about a rule that the board cannot meet (work order 158); two of them, as bridge/test_phone_texts.py has them
        for (text in texts + listOf("Clear ALL Dark is not possible: the board has 1 Dark rune. Tap Rules.", "Keep 4 shielded runes is not possible: the board has 2. Tap Rules.")) {
            val said = line(view(Phase.IDLE, "x", "no_plan", said = text))
            assertEquals("W1 \u00B7 plain | " + text.replace("Tap Rules", "Tap Strategy"), said)
            assertFalse(said, "Rules" in said)
            assertEquals("without the list there is no such key: the text of the answer", "W1 | $text", line(view(Phase.IDLE, "x", "no_plan", said = text, listed = false)))
        }
    }

    @Test
    fun `a wave without a rule begins with one line about the strategy - behind the text of the rest, and only in the view that has it`() {
        assertEquals("W1 \u00B7 plain | Tap Strategy to set your spin strategy", line(view(Phase.IDLE, "Wave 1", news = "Tap Strategy to set your spin strategy")))
        assertEquals("W1 \u00B7 plain", line(view(Phase.IDLE, "Wave 1")))
        assertEquals("W1 \u00B7 plain | Stopped. New wave. Cleared: never: Fire. Tap Strategy to set your spin strategy", line(view(Phase.IDLE, "Stopped", news = "New wave. Cleared: never: Fire. Tap Strategy to set your spin strategy")))
        // the longest line of the rules (40 characters) and NO TOUCH: the whole text is on the bar
        val longest = "New battle. Cleared: ${"x".repeat(40)}. Tap Strategy to set your spin strategy"
        assertEquals("NO TOUCH | W12 \u00B7 plain | $longest", bar(view(Phase.IDLE, "Wave 12", news = longest, wave = 12), noTouch = true).status)
    }

    // ---- the panel for the next wave

    @Test
    fun `the panel for the next wave - its head and the bar say so, no line of the old rules is there, and the keys are those of each panel`() {
        val draft = Draft.of(options(), emptyMap()).tap("--shield-rule", "keep_one")!!
        val ahead = presenter.bar(view(Phase.RULES, "New battle: tap the choices. Then Use", rules = wood, ahead = true, panel = draft, news = "Cleared: ${wood.line}."), Form(noTouch = false, team = "1-28"))
        assertEquals("Strategy for the next wave (2): it starts with none | search: Fast, team 1-28", ahead.panel!!.head)
        assertEquals("what is gone: it can be marked again", "Cleared: never: Wood \u00B7 shield: keep 1.", ahead.panel!!.note)
        assertEquals(listOf("W1 | New battle: tap the choices. Then Use", Tone.NORMAL), listOf(ahead.status, ahead.tone))
        assertEquals(listOf("Use", "Clear", "Back"), ahead.places.filter { it.tap != null }.map { it.label })
        val now = bar(view(Phase.RULES, "Strategy: tap the choices. Then Use", rules = wood, panel = draft))
        assertEquals(listOf("Strategy of wave 1 | counts now: strategy? ${wood.line} | search: Fast", null), listOf(now.panel!!.head, now.panel!!.note))
        assertEquals(listOf("W1 \u00B7 strategy? ${wood.line} | Strategy: tap the choices. Then Use", Tone.LOOK), listOf(now.status, now.tone))
    }

    // ---- the name of the key

    /** An upper bound of the width of a character in parts of the height of the font (Roboto), as in `PresenterTest`. */
    private fun em(c: Char) = when {
        c in "ijlI.,:;'|! " -> 0.30
        c in "frt()[]-\"`\u00B7" -> 0.40
        c in "mwMW%@\u2026" -> 0.90
        c.isUpperCase() -> 0.72
        else -> 0.58
    }

    @Test
    fun `the name Strategy fits its key at the largest size of the font - and each other label of the eight places at a size that can be read`() {
        assertEquals("Strategy", STRATEGY)
        val room = Place.WIDTH / 8 - 6 // 135 pixels less the two margins of 3 (`BarView`)
        val view = PaneRig.source("BarView.kt")
        assertTrue("the sizes of the font of a key", "setAutoSizeTextTypeUniformWithConfiguration(20, 28, 1" in view && "setMargins(3, 2, 3, 4)" in view && "const val PLACES = 8" in view)
        val labels = HashSet<String>()
        for (phase in Phase.entries) for (read in listOf(null, WaveStep(next = false, iconRead = "unknown"), WaveStep(next = false, flags = mapOf("--total-combos" to "5+")))) {
            val panel = if (phase == Phase.RULES) Draft.of(options(), emptyMap()) else null
            labels += bar(view(phase, read = read, panel = panel)).places.map { it.label }
        }
        assertTrue("$labels", labels.containsAll(listOf("Plan", "Start", "Re-plan", "Next wave", STRATEGY, "Enemy read", "Use rule", "Back")))
        // Measured with the font Roboto: 103 pixels at 28. On the phone of the owner "Next wave" has 122 pixels at 28 (a capture of 2026-12-26), and this model gives 146: it is an upper bound.
        assertTrue("$STRATEGY: ${STRATEGY.sumOf(::em) * 28} of $room pixels at the largest size", STRATEGY.sumOf(::em) * 28 <= room)
        for (label in labels) assertTrue("$label: ${label.sumOf(::em) * 20} of $room pixels at the smallest size", label.sumOf(::em) * 20 <= room)
    }

    @Test
    fun `one name for one key - no text of the app calls it Rules any more`() {
        val main = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "android/app/src/main/kotlin/dev/autospinner/client") }.first { it.isDirectory }
        val sources = main.walkTopDown().filter { it.extension == "kt" }.toList()
        assertTrue(sources.size > 30)
        val quoted = Regex("\"(?:[^\"\\\\]|\\\\.)*\"")
        for (file in sources) for (line in file.readLines()) if (listOf("*", "//", "/*", "private const val OLD_NAME").none { line.trim().startsWith(it) }) for (text in quoted.findAll(line.substringBefore(" // "))) {
            assertFalse("${file.name}: ${text.value}", text.value == "\"Rules\"" || "ap Rules" in text.value || "rules?" in text.value)
        }
    }

    // ---- the whole app

    @Test
    fun `from the end of a battle to the strategy of the next one through the whole app - four taps, one wave step, one set, and nothing is planned or played before the tap on Plan`() {
        val rows = recorded("uncertain") // start, plan, ticket, confirm (GO), result (not settled), result (settled), stop
        var wave = 1
        var line = "plain"
        val calm = Regex("\"warnings\": \\[.*?]")
        val rig = PaneRig({ _, r ->
            Act.Answer(
                200,
                when (r.call) {
                    "session/start" -> ByHand.with(rows[0].answer)
                    "plan" -> ByHand.with(rows[1].answer.replace(calm, "\"warnings\": []").replace("\"wave\": 1", "\"wave\": $wave"), line)
                    "ticket" -> rows[2].answer
                    "confirm" -> rows[3].answer
                    "result" -> ByHand.with(rows[5].answer.replace("\"battle_over\": false", "\"battle_over\": true"), line, open = false)
                    "session/wave" -> """{"wave": ${++wave}, "mode": "preview", "flags": {}, "auto": null, ${ByHand.now("plain")}}"""
                    "session/rules" -> ByHand.ruled(mapOf("--first-wave-no" to "f"), "never: Fire", wave = wave).also { line = "never: Fire" }
                    else -> "{}"
                },
            )
        }, get = FakeService.listing(ByHand.LIST))
        val seen = LinkedHashMap<String, Any?>()
        var step = 0
        rig.user = { bar -> // no assertion here: the machine would go on after it
            rig.clock.pass(KeyRest.DEAD_MS)
            when {
                rig.views > 40 -> rig.close().also { seen["too many views"] = rig.log.toList() }
                step == 0 && rig.phase == "IDLE" -> {
                    step = 1
                    seen["Plan"] = rig.press(bar, "Plan")
                }
                step == 1 && rig.phase == "READY" -> {
                    step = 2
                    seen["Go"] = rig.press(bar, "Go")
                }
                step == 2 && rig.phase == "OVER" -> {
                    step = 3
                    seen["the end of the battle"] = listOf(bar.status, bar.places.filter { it.tap != null }.map { it.label }, rig.touches, rig.log.count { it == "capture" })
                    seen["Plan, Go and Auto, by their taps"] = listOf(Tap.Plan, Tap.Go("p1"), Tap.Auto).map { rig.tap(it) }
                    seen["Strategy"] = rig.press(bar, "Strategy")
                }
                step == 3 && bar.panel != null -> {
                    step = 4
                    seen["the panel for the next wave"] = listOf(bar.panel!!.head, bar.panel!!.keys.count { it.on }, Pane.RULES in rig.on)
                    seen["a value"] = rig.mark(bar, "Never in 1st batch", "Fire")
                }
                step == 4 && bar.panel != null -> {
                    step = 5
                    seen["Use"] = rig.press(bar, "Use")
                }
                step == 5 && rig.phase == "IDLE" -> {
                    step = 6
                    seen["the new battle"] = listOf(bar.status, rig.touches, rig.log.count { it == "capture" })
                    seen["Plan in the new battle"] = rig.press(bar, "Plan")
                }
                step == 6 && rig.phase == "READY" -> {
                    step = 7
                    seen["its path"] = bar.status.substringBefore(" | ")
                    rig.close()
                }
                // The app waits for a tap in a state that this user does not know (OFF too, but for the one before the start). Without this line nobody taps, and a mistake in the app would hang the
                // run and not fail the test.
                rig.phase !in BUSY && (step > 0 || rig.phase != "OFF") -> rig.close().also { seen["not expected at step $step"] = "${rig.phase}: ${bar.status}" }
            }
        }
        rig.run()
        assertEquals(
            linkedMapOf<String, Any?>(
                "Plan" to true, "Go" to true,
                "the end of the battle" to listOf("W1 | The battle is over. New battle: tap Strategy or Next wave.", listOf("Next wave", "Strategy"), 1, 3),
                "Plan, Go and Auto, by their taps" to listOf(false, false, false),
                "Strategy" to true,
                "the panel for the next wave" to listOf("Strategy for the next wave (2): it starts with none | search: Fast", 0, true),
                "a value" to true, "Use" to true,
                "the new battle" to listOf("W2 \u00B7 never: Fire | Strategy set. Tap Plan or Auto", 1, 3),
                "Plan in the new battle" to true, "its path" to "W2 \u00B7 never: Fire",
            ),
            seen as Map<String, Any?>,
        )
        assertEquals(listOf("session/start", "plan", "ticket", "confirm", "result", "session/wave", "session/rules", "plan", "session/stop"), rig.service.calls)
        assertNull(rig.service.seen.single { it.call == "session/wave" }.fields["flags"])
        assertEquals(mapOf("--first-wave-no" to "f"), rig.service.seen.single { it.call == "session/rules" }.fields["flags"])
        assertTrue("the log of the phone names the phase: ${rig.lines}", rig.lines.any { it.startsWith("OVER wave 1") })
    }
}
