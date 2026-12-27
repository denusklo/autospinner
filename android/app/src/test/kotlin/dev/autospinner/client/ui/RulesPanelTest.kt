package dev.autospinner.client.ui

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.Draft
import dev.autospinner.client.net.FakeService
import dev.autospinner.client.net.Fields
import dev.autospinner.client.net.Json
import dev.autospinner.client.net.Options
import dev.autospinner.client.net.Request
import dev.autospinner.client.net.recorded
import dev.autospinner.client.session.Tap
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.concurrent.TimeUnit

/**
 * Work order 153: the panel of the rules through the whole app, with the real rules of the windows ([PaneRig]): `Client`, the state machine, the HTTP client, `Moves`, `HiddenFrames`,
 * `Fingers`, `KeyRest` and `Panes`. The service has the list of [ByHand] (written from the design, not recorded). `PanesTest` has the rules of the window one by one, `RulesTurnsTest` the
 * state machine, `PresenterTest` what the panel and the bar show.
 */
class RulesPanelTest {
    @get:Rule val hang: Timeout = Timeout(5, TimeUnit.MINUTES) // for a deadlock only

    private val rows = recorded("not_sent") // start, plan, ticket, confirm (GO), result (not_sent)

    /** The bar after the start: the first view of a wave without a rule names the key one time (work order 157). */
    private val FIRST = "W1 \u00B7 plain | Tap Strategy to set your spin strategy"

    /** The service of the recorded conversation, with the list and with the line of the rules in its answers. It takes each set of rules; [line]: its line for the rules that it has. */
    @Suppress("UNCHECKED_CAST")
    private fun service(line: () -> String = { "plain" }): (Int, Request) -> Act = { _, r ->
        Act.Answer(
            200,
            when (r.call) {
                "session/start" -> ByHand.with(rows[0].answer)
                "plan" -> ByHand.with(rows[1].answer.replace(Regex("\"warnings\": \\[.*?]"), "\"warnings\": []"), line())
                "ticket" -> rows[2].answer
                "confirm" -> rows[3].answer
                "result" -> rows[4].answer
                "session/rules" -> ByHand.ruled(r.fields["flags"] as Map<String, String>, line())
                else -> "{}"
            },
        )
    }

    @Test
    fun `the panel through the whole app - the key Strategy, a value, Use - its window comes with the view, takes no tap in its first half second, and has left the screen before the next picture`() {
        val seen = LinkedHashMap<String, Any?>()
        var step = 0
        var line = "plain"
        var panelBar: Bar? = null
        var planAt = -1L
        val rig = PaneRig(service { line }, get = FakeService.listing(ByHand.LIST))
        rig.user = { bar -> // no assertion here: the machine would go on after it
            when {
                rig.views > 40 -> rig.close().also { seen["too many views"] = rig.log.toList() }
                step == 0 && bar.status == FIRST -> {
                    step = 1
                    seen["at rest: the windows, and the eight places"] = listOf(rig.on.toSet(), bar.places.map { it.label })
                    seen["Strategy in its first half second"] = rig.press(bar, "Strategy")
                    rig.clock.pass(KeyRest.DEAD_MS)
                    seen["Strategy after it"] = rig.press(bar, "Strategy")
                }
                step == 1 && bar.panel != null -> {
                    step = 2
                    seen["the panel: the windows, the shields, the keys of the bar"] = listOf(rig.on.toSet(), rig.panes.shields, bar.places.filter { it.tap != null }.map { it.label })
                    seen["a value and Use in the first half second"] = listOf(rig.mark(bar, "Never in 1st batch", "Fire"), rig.press(bar, "Use"), rig.press(bar, "Back"))
                    seen["the keys of before the panel, by their old taps"] = listOf(Tap.Plan, Tap.Auto, Tap.Stop, Tap.Fold, Tap.Rules).map { rig.tap(it) }
                    rig.clock.pass(KeyRest.DEAD_MS)
                    rig.fingers.down(Pane.RULES) // a real finger on the panel: the tap on the value
                    rig.fingers.up(Pane.RULES)
                    seen["a value after the half second"] = rig.mark(bar, "Never in 1st batch", "Fire")
                }
                step == 2 && bar.panel != null -> {
                    step = 3
                    panelBar = bar
                    val never = bar.panel!!.rows.single { it.title == "Never in 1st batch" }.lines.single().keys
                    seen["the mark is on the panel, and the bar says what counts"] = listOf(never.filter { it.on }.map { it.label }, bar.status, bar.panel!!.head)
                    seen["the same value at once (a double tap): the mark stays"] = rig.mark(bar, "Never in 1st batch", "Fire")
                    seen["a second value at once: the keys of the panel did not come anew"] = rig.mark(bar, "Shorter path", "16")
                }
                step == 3 && bar.panel != null -> {
                    step = 4
                    line = "never: Fire \u00B7 path 16"
                    seen["Use"] = rig.press(bar, "Use")
                }
                step == 4 && bar.status.endsWith("Strategy: sending") -> seen["sending: the windows, the shields, what draws nothing"] = listOf(rig.on.toSet(), rig.panes.shields, rig.blank.toSet(), bar.panel)
                step == 4 && bar.status.startsWith("W1 \u00B7 never: Fire") && bar.keys[0].tap == Tap.Plan -> {
                    step = 5
                    seen["after Use: the bar, the calls, the pictures"] = listOf(bar.status, rig.service.calls, rig.log.count { it == "capture" }, rig.touches)
                    rig.clock.pass(200)
                    seen["200 ms: a second tap on the place of a value is for nobody"] = listOf(Pane.RULES in rig.on, rig.mark(panelBar!!, "Never in 1st batch", "Water"), rig.tap(Tap.Mark("--first-wave-no", "w")))
                    planAt = rig.clock.now()
                    seen["Plan, at once"] = rig.key(bar, "Plan") // 200 ms after Use: the shield of the panel is still on the screen
                }
                step == 5 && bar.keys[1].tap is Tap.Go -> {
                    step = 6
                    val log = rig.log.toList()
                    seen["the picture: the panel left before it, at the tap on Plan"] = listOf(log.indexOf("-RULES") in 0 until log.indexOf("capture"), rig.left.last { it.first == Pane.RULES }.second - planAt, Pane.RULES in rig.on, Pane.PATH in rig.on)
                    rig.clock.pass(KeyRest.DEAD_MS)
                    seen["Strategy with a path on the screen"] = rig.press(bar, "Strategy")
                }
                step == 6 && bar.panel != null -> {
                    step = 7
                    seen["the panel over the path: the windows, and the marks are the rules of the service"] = listOf(rig.on.toSet(), bar.panel!!.keys.filter { it.on }.map { it.label })
                    rig.clock.pass(KeyRest.DEAD_MS)
                    seen["Back"] = rig.press(bar, "Back")
                }
                step == 7 && bar.keys[1].tap is Tap.Go -> {
                    step = 8
                    seen["Back: the path again, and the panel as the shield of its place"] = listOf(rig.on.toSet(), rig.panes.shields, rig.blank.toSet())
                    seen["a double tap on Back: Stop is in its place, and the path stays"] = listOf(bar.places[5].label, rig.press(bar, "Stop"))
                    rig.clock.pass(KeyRest.DEAD_MS)
                    seen["half a second later"] = rig.on.toSet()
                    rig.close()
                }
            }
        }
        rig.run()
        val expected = linkedMapOf<String, Any?>(
            "at rest: the windows, and the eight places" to listOf(setOf(Pane.WATCHER, Pane.BAR), listOf("Plan", "Go", "Re-plan", "Auto", "Next wave", "Stop", "Strategy", "")),
            "Strategy in its first half second" to false,
            "Strategy after it" to true,
            "the panel: the windows, the shields, the keys of the bar" to listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.RULES), emptySet<Pane>(), listOf("Use", "Back")),
            "a value and Use in the first half second" to listOf(false, false, false),
            "the keys of before the panel, by their old taps" to List(5) { false },
            "a value after the half second" to true,
            "the mark is on the panel, and the bar says what counts" to listOf(listOf("Fire"), "W1 \u00B7 plain | Strategy: tap the choices. Then Use", "Strategy of wave 1 | counts now: plain | search: Fast"),
            "the same value at once (a double tap): the mark stays" to false,
            "a second value at once: the keys of the panel did not come anew" to true,
            "Use" to true,
            "sending: the windows, the shields, what draws nothing" to listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.RULES), setOf(Pane.RULES), setOf(Pane.RULES), null),
            "after Use: the bar, the calls, the pictures" to listOf("W1 \u00B7 never: Fire \u00B7 path 16 | Strategy set. Tap Plan or Auto", listOf("session/start", "session/rules"), 0, 0),
            "200 ms: a second tap on the place of a value is for nobody" to listOf(true, false, false),
            "Plan, at once" to true,
            "the picture: the panel left before it, at the tap on Plan" to listOf(true, 0L, false, true),
            "Strategy with a path on the screen" to true,
            "the panel over the path: the windows, and the marks are the rules of the service" to listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.RULES), listOf("Fire", "16")),
            "Back" to true,
            "Back: the path again, and the panel as the shield of its place" to listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.RULES, Pane.PATH), setOf(Pane.RULES), setOf(Pane.RULES)),
            "a double tap on Back: Stop is in its place, and the path stays" to listOf("Stop", false),
            "half a second later" to setOf(Pane.WATCHER, Pane.BAR, Pane.PATH),
        )
        assertEquals(expected, seen as Map<String, Any?>)
        val sets = rig.service.seen.filter { it.call == "session/rules" }.map { it.fields["flags"] }
        assertEquals("one set went to the PC: both marks, in the order of the list", listOf<Any?>(mapOf("--first-wave-no" to "f", "--max-moves" to "16")), sets)
        assertEquals("one picture, for the plan after Use, and no touch", listOf(1, 0), listOf(rig.log.count { it == "capture" }, rig.touches))
        assertTrue("the log of the phone has the phases and no rule: ${rig.lines}", rig.lines.any { it.startsWith("RULES wave 1") } && rig.lines.any { it.startsWith("SENDING wave 1") } && rig.lines.none { "Fire" in it || "--" in it })
    }

    @Test
    fun `a value waits half a second after each tap that changed its mark - each other value of the panel takes the next tap at once`() {
        // Issue #134 (review 153, L5)
        val list = Options.of(Fields.of(Json.parse(ByHand.answer()), "answer"))
        val clock = PaneRig.Ticks()
        val rest = KeyRest(clock)
        fun panel(draft: Draft) = Panel("", null, listOf(PanelRow("", listOf(PanelLine(null, list.wave.flatMap { e -> e.choices.map { PanelKey(it.label, Tap.Mark(e.id, it.value), draft.marked(e.id, it.value)) } })))))
        val ids = list.wave.flatMap { e -> e.choices.map { e.id to it.value } }
        val five = ids.indexOf("--first-combos" to "5+")
        val six = ids.indexOf("--first-combos" to "6+")
        var draft = Draft.of(list, mapOf("--first-combos" to "5+"))
        fun set() = rest.set(panel(draft).rests)
        set()
        clock.pass(KeyRest.DEAD_MS)
        assertTrue(ids.indices.all(rest::takes))
        draft = draft.tap("--first-combos", "6+")!! // a row of one value: the mark goes from 5 to 6, and both keys changed
        set()
        assertEquals(listOf(five, six), ids.indices.filterNot(rest::takes))
        clock.pass(KeyRest.DEAD_MS)
        assertTrue(ids.indices.all(rest::takes))
        assertTrue("the panel of the app asks this list", "rest.set(panel.rests)" in PaneRig.source("RulesView.kt"))
        // Review 178, L4: a key that was only grey is no new key when it comes alive with the same label and the same mark. One with another label or another mark at its place is, and each key is when the panel comes
        val value = Tap.Mark("a", "b")
        fun one(label: String, tap: Tap?, grey: Boolean = true) = rest.set(listOf(Key(label, tap, grey = grey)))
        for ((before, now, counts) in listOf(Triple("2 false", "2 false", true), Triple("2 false", "2 true", false), Triple("5 false", "6 false", false))) {
            rest.forget()
            one(before, null)
            clock.pass(KeyRest.DEAD_MS)
            assertEquals("a grey key takes no tap", false, rest.takes(0))
            one(now, value)
            assertEquals("$before, then $now", counts, rest.takes(0))
            clock.pass(KeyRest.DEAD_MS)
            assertTrue(rest.takes(0))
        }
        rest.forget()
        one("2 false", null)
        clock.pass(300)
        one("2 false", value)
        assertEquals("the panel came 300 ms ago", false, rest.takes(0))
        clock.pass(200)
        assertTrue(rest.takes(0))
        // the keys of the bar have no such word: Go that comes alive waits, also when it was there grey
        one("Go", null, grey = false)
        clock.pass(KeyRest.DEAD_MS)
        one("Go", value, grey = false)
        assertEquals("a key of the bar", false, rest.takes(0))
        assertTrue("each value of the panel has the word, and the switch in its head is never grey", panel(draft).rests.let { it.dropLast(1).all(Key::grey) && !it.last().grey })
    }

    @Test
    fun `a panel that cannot be removed stops the turn - no picture is taken with it, and no move begins`() {
        // (1) a picture: the shield of the panel is still on the screen when Plan is tapped, and the window manager cannot remove it
        val seen = LinkedHashMap<String, Any?>()
        var step = 0
        var rig = PaneRig(service(), get = FakeService.listing(ByHand.LIST))
        rig.user = { bar ->
            when {
                rig.views > 30 -> rig.close().also { seen["too many views"] = rig.log.toList() }
                step == 0 && bar.status == FIRST -> {
                    step = 1
                    seen["Rules"] = rig.tap(Tap.Rules)
                }
                step == 1 && bar.panel != null -> {
                    step = 2
                    seen["Back"] = rig.key(bar, "Back")
                }
                step == 2 && bar.status == "W1 \u00B7 plain" -> {
                    step = 3
                    rig.stuck += Pane.RULES
                    seen["Plan"] = rig.key(bar, "Plan")
                }
                step == 3 && rig.alive(bar).contains("Plan") -> {
                    step = 4
                    seen["the turn stopped: the bar, the calls, the pictures, the panel"] = listOf(bar.status, rig.service.calls, rig.log.count { it == "capture" }, Pane.RULES in rig.on)
                    rig.stuck.clear()
                    rig.close()
                }
            }
        }
        rig.run()
        assertEquals(
            linkedMapOf<String, Any?>(
                "Rules" to true, "Back" to true, "Plan" to true,
                "the turn stopped: the bar, the calls, the pictures, the panel" to listOf("W1 \u00B7 plain | No picture of the screen: RULES cannot be removed [no_capture]", listOf("session/start"), 0, true),
            ),
            seen as Map<String, Any?>,
        )
        // (2) a move: a panel is on the screen when the helper is to play (it came after the live picture, by a fault that this test makes), and it cannot be removed
        seen.clear()
        step = 0
        rig = PaneRig(service(), get = FakeService.listing(ByHand.LIST))
        rig.onCapture = { number ->
            if (number == 2) { // the live picture was taken: the GO will come for it
                rig.panes.rules(true)
                rig.stuck += Pane.RULES
            }
        }
        rig.user = { bar ->
            when {
                rig.views > 30 -> rig.close().also { seen["too many views"] = rig.log.toList() }
                step == 0 && bar.status == FIRST -> {
                    step = 1
                    seen["Plan"] = rig.key(bar, "Plan")
                }
                step == 1 && bar.keys[1].tap is Tap.Go -> {
                    step = 2
                    seen["Go"] = rig.key(bar, "Go")
                }
                step == 2 && rig.alive(bar).contains("Plan") -> {
                    step = 3
                    seen["no move: the touches, what the PC heard, the windows"] = listOf(rig.touches, rig.told(), rig.on.toSet())
                    rig.stuck.clear()
                    rig.close()
                }
            }
        }
        rig.run()
        assertEquals(linkedMapOf<String, Any?>("Plan" to true, "Go" to true, "no move: the touches, what the PC heard, the windows" to listOf(0, listOf("not_sent"), setOf(Pane.WATCHER, Pane.BAR, Pane.RULES))), seen as Map<String, Any?>)
        assertTrue("the log of the phone names the reason: ${rig.lines}", rig.lines.any { "The windows of the app did not go away" in it })
    }
}
