package dev.autospinner.client.session

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.FakeService
import dev.autospinner.client.net.Rules
import dev.autospinner.client.net.Settings
import dev.autospinner.client.net.WaveStep
import dev.autospinner.client.net.recorded
import dev.autospinner.client.ui.Form
import dev.autospinner.client.ui.Presenter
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
 * Work order 157 (issue #142): the end of a battle, the new battle that starts with no rule, and the way to the strategy in each phase of a session at rest. Through the real client and HTTP, as
 * `TurnsTest`. The rig checks in each test: a wave step only after a tap that is the word for it (Yes, Auto, Plan, or Use in a panel for the next wave); `session/rules` one time and only as the set
 * of the tap on Use; no picture in OVER, in the panel or in a question; and a view in OVER has no rules, no auto, no plan and no question about the enemy.
 */
class BattleOverTest {
    @get:Rule val hang: Timeout = Timeout(10, TimeUnit.MINUTES) // for a deadlock only: no test measures the time

    private val errors = java.util.Collections.synchronizedList(ArrayList<String>())
    private val fire = mapOf("--first-wave-no" to "f")
    private val keep = mapOf("--shield-rule" to "keep_one")

    private val start = { _: View -> Tap.Start(Settings()) }
    private val off = { _: View -> Tap.Start(Settings(enemyRead = false)) }

    /** The two positions of the switch Enemy read: the tap on Start and its answer (review 159, L1: the end of a battle is the same with OFF). */
    private val switches = mapOf("ON" to (start to START), "OFF" to (off to OFF))
    private val plan = { _: View -> Tap.Plan }
    private val go = { v: View -> Tap.Go(v.plan!!.id) }
    private val auto = { _: View -> Tap.Auto }
    private val yes = { _: View -> Tap.Yes }
    private val no = { _: View -> Tap.No }
    private val back = { _: View -> Tap.Back }
    private val end = { _: View -> Tap.End }
    private val next = { v: View ->
        assertTrue("Next wave in ${v.phase}", v.takes(Button.WAVE))
        Tap.Wave(WaveStep(next = true))
    }

    /** The key Strategy: the view must say that it is alive. */
    private val strategy = { v: View ->
        assertTrue("Strategy in ${v.phase}: ${v.text}", v.takes(Button.RULES))
        Tap.Rules
    }
    private fun mark(id: String, value: String) = { v: View ->
        assertTrue("$id=$value in ${v.phase}", v.panel!!.takes(id, value))
        Tap.Mark(id, value)
    }
    private val use = { v: View -> Tap.Use(v.panel!!.flags()) }

    /** The rule `never: Fire`, set with the keys, for a wave that begins with none. */
    private val setFire = arrayOf(strategy, mark("--first-wave-no", "f"), use)
    private fun ruledFire(wave: Int = 1) = "session/rules" to ByHand.ruled(fire, "never: Fire", wave = wave)

    /** Each tap that a key of the bar or of the panel can send, but the end of the overlay. */
    private fun everyTap(v: View) = listOf(
        Tap.Start(Settings()), Tap.Plan, Tap.Go(v.plan?.id ?: ""), Tap.Replan(v.plan?.id ?: ""), Tap.Auto, Tap.Wave(WaveStep(true)), Tap.Wave(WaveStep(false)), Tap.Enemy, Tap.Yes, Tap.No, Tap.Stop, Tap.Fold, Tap.Unfold,
        Tap.Rules, Tap.Mark("--first-wave-no", "f"), Tap.Use(emptyMap()), Tap.Use(fire), Tap.Clear, Tap.Back,
    )

    private fun Rig.counts() = listOf(service.calls.size, captures, plays.size)
    private fun Rig.sent(call: String) = service.seen.filter { it.call == call }.map { it.fields - "session" }
    private fun Rig.bar(v: View) = Presenter(clock).bar(v, Form(noTouch = false))

    /** A service with the list of options (null: none) that gives these answers in this order; no other call may come. "!" = it dies. "..." = it never answers, and the user taps Stop when the call has come. */
    private fun script(vararg answers: Pair<String, String>, list: String? = ByHand.LIST, body: Rig.() -> Unit): Rig {
        lateinit var made: Rig
        made = Rig(get = if (list == null) FakeService.OLD else FakeService.listing(list)) { i, r ->
            val (call, text) = answers.getOrElse(i) { "nothing" to "!" }
            if (call != r.call) errors += "call $i: ${r.call}, not $call"
            when {
                text == "!" -> Act.Die
                text == "..." -> Act.Silence.also { made.turns.tap(Tap.Stop) }
                else -> Act.Answer(200, text)
            }
        }
        return made.use {
            it.body()
            assertEquals(emptyList<String>(), errors)
            assertEquals(answers.map { a -> a.first }, it.service.calls)
            it
        }
    }

    // ---- 1. the battle is over

    @Test
    fun `the battle is over - one clear state in preview and in auto, in which no tap plans or plays, and only the next wave and the strategy lead on`() {
        for ((switch, session) in switches) for (preview in listOf(true, false)) {
            val (start, started) = session
            val mode = "${if (preview) "preview" else "auto"} with Enemy read $switch"
            val turn = if (preview) arrayOf("session/start" to started, "plan" to path(), "ticket" to TICKET, "confirm" to GO_ON, "result" to over("plain"))
            else arrayOf("session/start" to started, "session/wave" to step(mode = "auto-wave", auto = GOES), "plan" to path(auto = GOES), "ticket" to TICKET, "confirm" to GO_ON, "result" to over("plain", auto = OVER_STOP))
            val user = if (preview) arrayOf(start, plan, go) else arrayOf(start, auto)
            var before = emptyList<Int>()
            val rig = script(*turn, "session/stop" to "{}") {
                run(*user, { v ->
                    assertEquals(mode, listOf(Phase.OVER, "The battle is over", false, false, null, null, false), listOf(v.phase, v.text, v.look, v.auto, v.plan, v.read, v.dropped))
                    assertEquals("$mode: the taps that count", setOf(Button.START, Button.WAVE, Button.RULES, Button.FOLD, Button.END), Button.entries.filter { v.takes(it) }.toSet())
                    before = counts()
                    for (tap in everyTap(v)) if (tap != Tap.Rules && tap != Tap.Fold && tap !is Tap.Start && !(tap is Tap.Wave && tap.step.next)) assertFalse("$mode: ${tap.button} after the end of the battle", turns.tap(tap))
                    val bar = bar(v)
                    assertEquals("$mode: the bar", "W1 | The battle is over. New battle: tap Strategy or Next wave.", bar.status)
                    assertEquals("$mode: the keys that are alive", listOf("Next wave", "Strategy"), bar.places.filter { it.tap != null }.map { it.label })
                    Tap.Fold
                }, { v ->
                    assertEquals("the owner folds the bar and walks to the next battle", listOf(Phase.OVER, true), listOf(v.phase, v.folded))
                    Tap.Unfold
                }, { v ->
                    assertEquals("the same state after the unfold", listOf(Phase.OVER, "The battle is over", false), listOf(v.phase, v.text, v.folded))
                    assertEquals("nothing was sent, no picture and no touch", before, counts())
                    Tap.End
                })
            }
            assertEquals("$mode: one move", 1, rig.plays.size)
        }
    }

    @Test
    fun `the end of the battle comes before the wave - the picture that ends the watch can show the board of the next battle already`() {
        // The answer of the service at 12:35:20 of the session of 2026-12-26: `wave: changed` beside `battle_over: true`. Before, the bar said "The wave has changed" with a text of the tools, and only Next
        // wave was alive.
        val both = over("never: Fire", open = true).replace("\"wave\": \"same\"", "\"wave\": \"changed\"").also { check("\"changed\"" in it) }
        val rig = script("session/start" to START, ruledFire(), "plan" to path("never: Fire"), "ticket" to TICKET, "confirm" to GO_ON, "result" to both, "session/stop" to "{}") { run(start, *setFire, plan, go) }
        assertEquals(listOf(Phase.OVER, null, false, "The battle is over"), rig.last.let { listOf(it.phase, it.rules, it.look, it.text) })
        assertEquals("the bar", "W1 | The battle is over. New battle: tap Strategy or Next wave.", rig.bar(rig.last).status)
        // a Stop while the app watched, and a touch that is not sure, change nothing: the battle is over
        val stopped = script("session/start" to START, "plan" to path(), "ticket" to TICKET, "confirm" to GO_ON, "result" to over("plain"), "session/stop" to "{}") {
            onView = { if (it.phase == Phase.WATCHING) assertTrue(turns.tap(Tap.Stop)) }
            played = { Played.Uncertain("x") }
            run(start, plan, go)
        }
        assertEquals(Phase.OVER, stopped.last.phase)
    }

    @Test
    fun `a plan that the service refuses because the battle is over - the text of the last move was read beside it - ends in the same state`() {
        // review 138, R2-L4: the pictures after the move said `the same wave`, and the text reading that ran beside the next plan says that the battle is over
        for ((switch, session) in switches) for (preview in listOf(true, false)) {
            val (start, started) = session
            val mode = "${if (preview) "preview" else "auto"} with Enemy read $switch"
            val turn = if (preview) arrayOf("session/start" to started, ruledFire(), "plan" to ENDED) else arrayOf("session/start" to started, ruledFire(), "session/wave" to step(mode = "auto-wave", auto = GOES, line = "never: Fire", flags = FIRE), "plan" to ENDED)
            val rig = script(*turn, "session/stop" to "{}") { run(start, *setFire, if (preview) plan else auto) }
            assertEquals(mode, listOf(Phase.OVER, "battle_over", null, false, false), rig.last.let { listOf(it.phase, it.code, it.rules, it.auto, it.look) })
            assertEquals("$mode: the bar", "W1 | The battle is over. New battle: tap Strategy or Next wave.", rig.bar(rig.last).status)
            assertEquals(mode, 0, rig.plays.size)
        }
    }

    @Test
    fun `still this wave after the end of a battle - the service refuses that step, and the app ends in the same state, with no plan and no touch more`() {
        // Review 157, M1: the service knows the end, and the app does not, because an answer was lost. Before, the step was taken, and Auto played in the next battle.
        val over = "W1 | The battle is over. New battle: tap Strategy or Next wave."
        val gone = ByHand.refused("plan_gone", "This plan is not open any more. Plan again.", line = "never: Fire", open = true)
        // the judgement of the last move was lost, and the service has it no more: each of the three keys asks "Still wave 1?", and Yes is that step
        for ((start, started) in switches.values) for (tap in listOf(plan, auto, strategy)) {
            val rig = script("session/start" to started, ruledFire(), "plan" to path("never: Fire"), "ticket" to TICKET, "confirm" to GO_ON, "result" to "!", "result" to gone, "session/wave" to ENDED, "session/stop" to "{}") {
                run(start, *setFire, plan, go, tap, yes, tap, yes)
            }
            assertEquals(listOf(Phase.OVER, null, false, 1, over), rig.last.let { listOf(it.phase, it.rules, it.auto, rig.plays.size, rig.bar(it).status) })
            assertEquals("the word of the user, one time", listOf("same"), rig.sent("session/wave").map { it["step"] })
        }
        // the refusal of the plan was lost: the app knows the wave, so the tap on Auto is that step at once
        for ((start, started) in switches.values) {
            val rig = script("session/start" to started, ruledFire(), "plan" to "!", "session/wave" to ENDED, "session/stop" to "{}") { run(start, *setFire, plan, auto) }
            assertEquals(listOf(Phase.OVER, null, false, 0, over), rig.last.let { listOf(it.phase, it.rules, it.auto, rig.plays.size, rig.bar(it).status) })
        }
    }

    // ---- 2. a new battle starts with no rule

    @Test
    fun `a new battle starts with no rule - the wave is new, the line says plain, and the bar says one time that the old rules were cleared`() {
        val rig = script(
            "session/start" to START, ruledFire(), "plan" to path("never: Fire"), "ticket" to TICKET, "confirm" to GO_ON, "result" to over("never: Fire", open = true), "session/wave" to step(wave = 2), "plan" to path(wave = 2), "session/stop" to "{}",
        ) {
            run(start, *setFire, plan, go, { v ->
                assertEquals("no rule of the old battle is on the bar", "W1 | The battle is over. New battle: tap Strategy or Next wave.", bar(v).status)
                Tap.Wave(WaveStep(next = true))
            }, { v ->
                assertEquals("one question", listOf(Phase.ASKING, "New battle: wave 2?", null), listOf(v.phase, v.text, v.rules))
                assertEquals("W1 | New battle: wave 2?", bar(v).status)
                Tap.Yes
            }, { v ->
                assertEquals(listOf(Phase.IDLE, 2, Rules("plain", false), "Wave 2", "New battle. Cleared: never: Fire. Tap Strategy to set your spin strategy"), listOf(v.phase, v.wave, v.rules, v.text, v.news))
                assertEquals("W2 \u00B7 plain | New battle. Cleared: never: Fire. Tap Strategy to set your spin strategy", bar(v).status)
                Tap.Plan
            }, { v ->
                assertEquals("one time: the next views do not say it", listOf(Phase.READY, null), listOf(v.phase, v.news))
                Tap.Stop
            }, { v ->
                assertEquals(listOf(Phase.IDLE, null), listOf(v.phase, v.news))
                assertEquals("W2 \u00B7 plain | Stopped", bar(v).status)
                Tap.End
            })
        }
        assertEquals("the step has no flags: the new battle gets no rule of the old one", listOf(mapOf("step" to "next", "mode" to "preview")), rig.sent("session/wave"))
        assertEquals("the panel of the new wave would open without a mark", 1, rig.sent("session/rules").size)
        assertEquals(1, rig.views.count { it.news?.contains("Cleared") == true })
    }

    @Test
    fun `no rule goes away in silence - the step to the next wave of the same battle says what it cleared, and a wave without a rule says one time where the strategy is`() {
        val hint = "Tap Strategy to set your spin strategy"
        val rig = script("session/start" to START, "session/wave" to step(wave = 2), ruledFire(2), "session/wave" to step(wave = 3), "session/stop" to "{}") {
            run(start, { v ->
                assertEquals("the first view of the session", listOf(Phase.IDLE, "Wave 1", hint), listOf(v.phase, v.text, v.news))
                assertEquals("W1 \u00B7 plain | $hint", bar(v).status)
                Tap.Fold
            }, { Tap.Unfold }, { v ->
                assertEquals("the view of the unfold is the view that the bar had", hint, v.news)
                Tap.Wave(WaveStep(next = true))
            }, no, { v ->
                assertEquals("one time", listOf(Phase.IDLE, "Wave 1", null), listOf(v.phase, v.text, v.news))
                assertEquals("W1 \u00B7 plain", bar(v).status)
                Tap.Wave(WaveStep(next = true))
            }, yes, { v ->
                assertEquals("a wave that had no rule: only the hint", listOf(Phase.IDLE, 2, hint), listOf(v.phase, v.wave, v.news))
                Tap.Rules
            }, mark("--first-wave-no", "f"), use, { v ->
                assertEquals("the wave has a strategy: no hint", listOf("Strategy set. Tap Plan or Auto", null), listOf(v.text, v.news))
                Tap.Wave(WaveStep(next = true))
            }, yes, { v ->
                assertEquals(listOf(Phase.IDLE, 3, Rules("plain", false), "New wave. Cleared: never: Fire. $hint"), listOf(v.phase, v.wave, v.rules, v.news))
                Tap.End
            })
        }
        assertEquals(listOf(null, null), rig.sent("session/wave").map { it["flags"] })
        // a service without the list: no key Strategy, so no word about it. A session that starts with rules: no hint
        val old = script("session/start" to TURN[0].answer, "session/stop" to "{}", list = null) { run(start) }
        assertTrue(old.views.none { it.news != null })
        val had = script("session/start" to START.replace("plain", "first 3+"), "session/stop" to "{}") { run({ Tap.Start(Settings(flags = mapOf("--first-combos" to "3+"))) }) }
        assertTrue(had.views.none { it.news != null })
    }

    @Test
    fun `the end of a battle leaves nothing behind - the next battle without a rule names no old rules, and a new session knows no end`() {
        // issue #152, L6: the step to the next wave and the start of a session forget the end and the line of its rules
        val hint = "Tap Strategy to set your spin strategy"
        val plain = ByHand.refused("battle_over", "The battle is over. On the board of the next battle: tap Next wave.", line = "plain")
        val rig = script(
            "session/start" to START, ruledFire(), "plan" to ENDED, "session/wave" to step(wave = 2), "plan" to plain, "session/wave" to step(wave = 3), "plan" to plain, "session/start" to START, "session/stop" to "{}",
        ) {
            run(start, *setFire, plan, next, yes, { v ->
                assertEquals("the first battle had a rule", listOf(Phase.IDLE, 2, "New battle. Cleared: never: Fire. $hint"), listOf(v.phase, v.wave, v.news))
                Tap.Plan
            }, next, yes, { v ->
                assertEquals("the second one had none", listOf(Phase.IDLE, 3, hint), listOf(v.phase, v.wave, v.news))
                Tap.Plan
            }, { v ->
                assertEquals(Phase.OVER, v.phase)
                Tap.Start(Settings())
            }, { v ->
                assertEquals("a new session", listOf(Phase.IDLE, 1, Rules("plain", false), hint), listOf(v.phase, v.wave, v.rules, v.news))
                assertTrue("its keys are alive", v.takes(Button.PLAN) && v.takes(Button.AUTO))
                Tap.End
            })
        }
        assertEquals(0, rig.plays.size)
    }

    // ---- 3. the way to the strategy is always there

    @Test
    fun `Strategy after the end of a battle and after a wave change - the panel is for the next wave and has no mark, Back sends nothing, and Use makes the step and then sends the set`() {
        for ((phase, result) in listOf(Phase.OVER to over("never: Fire", open = true), Phase.CHANGED to changed("never: Fire"))) {
            var before = emptyList<Int>()
            val rig = script(
                "session/start" to START, ruledFire(), "plan" to path("never: Fire"), "ticket" to TICKET, "confirm" to GO_ON, "result" to result,
                "session/wave" to step(wave = 2), "session/rules" to ByHand.ruled(keep, "shield: keep 1", wave = 2), "session/stop" to "{}",
            ) {
                run(start, *setFire, plan, go, { v ->
                    assertEquals(phase, v.phase)
                    before = counts()
                    strategy(v)
                }, { v ->
                    assertEquals("$phase: the panel of the next wave: no rule of the old one is marked", listOf(Phase.RULES, true, true, null), listOf(v.phase, v.ahead, v.panel!!.empty, v.path))
                    val bar = bar(v)
                    assertEquals("$phase: ${bar.status}", "Strategy for the next wave (2): it starts with none | search: Fast", bar.panel!!.head)
                    assertEquals("$phase: the panel says what is gone", "Cleared: never: Fire.", bar.panel!!.note)
                    assertEquals("$phase: no line of the old rules", (if (phase == Phase.OVER) "W1 | New battle: " else "W1 | New wave: ") + "tap the choices. Then Use", bar.status)
                    Tap.Back
                }, { v ->
                    assertEquals("$phase: Back: the state of before, and nothing was sent", listOf(phase, before), listOf(v.phase, counts()))
                    Tap.Rules
                }, mark("--shield-rule", "keep_one"), use, { v ->
                    assertEquals("$phase: a rest in the next wave, with the rules of the service", listOf(Phase.IDLE, 2, Rules("shield: keep 1", false), "Strategy set. Tap Plan or Auto", null, false, null), listOf(v.phase, v.wave, v.rules, v.text, v.plan, v.auto, v.news))
                    assertEquals("$phase: two calls, no picture and no touch: nothing starts by itself", listOf(before[0] + 2, before[1], before[2]), counts())
                    Tap.End
                })
            }
            assertEquals("$phase: the step first, without flags and in preview", listOf(mapOf("step" to "next", "mode" to "preview")), rig.sent("session/wave"))
            assertEquals("$phase: then the whole set", listOf<Any?>(fire, keep), rig.sent("session/rules").map { it["flags"] })
            assertEquals("$phase", listOf(Phase.RULES, Phase.STEPPING, Phase.SENDING, Phase.IDLE, Phase.CLOSED), rig.phases.takeLast(5))
        }
    }

    @Test
    fun `Use in the panel for the next wave - a step that is refused, lost or stopped sends no set, and a set that is refused or lost leaves a plain wave`() {
        val first = arrayOf("session/start" to START, ruledFire(), "plan" to ByHand.refused("wave_step", "The wave changed. Read the enemy, then tap Next wave.", line = "never: Fire", open = true))
        val user = arrayOf(start, *setFire, plan, strategy, mark("--shield-rule", "keep_one"), use)
        // the step is refused: nothing was done, and the way on is the same
        var rig = script(*first, "session/wave" to ByHand.refused("busy", "The PC is still busy.", line = "never: Fire", open = true), "session/stop" to "{}") { run(*user) }
        assertEquals(listOf(Phase.CHANGED, "busy", 1, 1), listOf(rig.last.phase, rig.last.code, rig.last.wave, rig.sent("session/rules").size))
        // the answer of the step is lost: nobody knows the number of the wave
        rig = script(*first, "session/wave" to "!") { run(*user) }
        assertEquals(listOf(Phase.OFF, 1), listOf(rig.last.phase, rig.sent("session/rules").size))
        // Stop during the step, which it does not cut: the wave is the next one, plain, and the set is not sent
        rig = script(*first, "session/wave" to step(wave = 2), "session/stop" to "{}") {
            onView = { if (it.phase == Phase.STEPPING) assertTrue(turns.tap(Tap.Stop)) }
            run(*user)
        }
        assertEquals(listOf(Phase.IDLE, 2, Rules("plain", false), "Stopped", 1), listOf(rig.last.phase, rig.last.wave, rig.last.rules, rig.last.text, rig.sent("session/rules").size))
        assertEquals("and the bar says what was cleared", "New wave. Cleared: never: Fire. Tap Strategy to set your spin strategy", rig.last.news)
        // the service refuses the set: the wave is the next one, and it is plain
        rig = script(*first, "session/wave" to step(wave = 2), "session/rules" to ByHand.refused("rules_refused", ByHand.REFUSED), "session/stop" to "{}") { run(*user) }
        assertEquals(listOf(Phase.IDLE, 2, "rules_refused", Rules("plain", false), false), listOf(rig.last.phase, rig.last.wave, rig.last.code, rig.last.rules, rig.last.unknown))
        // the answer to the set is lost: not known, and it is not sent again
        rig = script(*first, "session/wave" to step(wave = 2), "session/rules" to "!", "session/stop" to "{}") { run(*user) }
        assertEquals(listOf(Phase.IDLE, 2, true, 2), listOf(rig.last.phase, rig.last.wave, rig.last.unknown, rig.sent("session/rules").size))
        assertEquals(0, rig.plays.size)
        // Use without a mark is the plain wave
        rig = script(*first, "session/wave" to step(wave = 2), "session/rules" to ByHand.ruled(emptyMap(), "plain", wave = 2), "session/stop" to "{}") { run(start, *setFire, plan, strategy, use) }
        assertEquals(listOf(Phase.IDLE, 2, Rules("plain", false), "Strategy set. Tap Plan or Auto"), listOf(rig.last.phase, rig.last.wave, rig.last.rules, rig.last.text))
    }

    @Test
    fun `Strategy while nobody knows the wave - the tap only asks, No sends nothing, and Yes makes the step and opens the panel with the rules of the wave`() {
        val unknown = over("never: Fire", open = true).replace("\"battle_over\": true", "\"battle_over\": false").replace("\"wave\": \"same\"", "\"wave\": \"unknown\"")
        val move = arrayOf("session/start" to START, ruledFire(), "plan" to path("never: Fire"), "ticket" to TICKET, "confirm" to GO_ON)
        val rig = script(*move, "result" to unknown, "session/wave" to step(line = "never: Fire", open = true, flags = FIRE), ruledFire(), "session/stop" to "{}") {
            var before = emptyList<Int>()
            run(start, *setFire, plan, go, { v ->
                assertEquals(listOf(Phase.UNSURE, true), listOf(v.phase, v.look))
                assertEquals("the bar names the keys", "W1 \u00B7 strategy? never: Fire | Look at the game. Same enemy: tap Plan or Strategy. New enemy: tap Next wave.", bar(v).status)
                before = counts()
                strategy(v)
            }, { v ->
                assertEquals("the tap only asks", listOf(Phase.ASKING, "Still wave 1? Yes opens the strategy", true, null), listOf(v.phase, v.text, v.look, v.panel))
                Tap.No
            }, { v ->
                assertEquals("No: the state of before, and nothing was sent", listOf(Phase.UNSURE, before), listOf(v.phase, counts()))
                Tap.Rules
            }, yes, { v ->
                assertEquals("the wave is known, and the panel has its rules", listOf(Phase.RULES, false, fire, Rules("never: Fire", true)), listOf(v.phase, v.ahead, v.panel!!.flags(), v.rules))
                assertEquals("one step, no picture, no touch", listOf(before[0] + 1, before[1], before[2]), counts())
                Tap.Use(v.panel!!.flags()) // "they are still right"
            }, { v ->
                assertEquals(listOf(Phase.IDLE, Rules("never: Fire", false), "Strategy set. Tap Plan or Auto"), listOf(v.phase, v.rules, v.text))
                Tap.End
            })
        }
        assertEquals(listOf(mapOf("step" to "same", "mode" to "preview")), rig.sent("session/wave"))
        // Back from that panel: the wave is known now. And a Stop during the step opens no panel
        val left = script(*move, "result" to unknown, "session/wave" to step(line = "never: Fire", open = true, flags = FIRE), "session/stop" to "{}") { run(start, *setFire, plan, go, strategy, yes, back) }
        assertEquals(Phase.IDLE, left.last.phase)
        val stopped = script(*move, "result" to unknown, "session/wave" to "...", "session/stop" to "{}") { run(start, *setFire, plan, go, strategy, yes) }
        assertEquals(listOf(Phase.UNSURE, "stopped", false), listOf(stopped.last.phase, stopped.last.code, Phase.RULES in stopped.phases.drop(stopped.phases.lastIndexOf(Phase.ASKING))))
    }

    @Test
    fun `Strategy while a result is still owed - the service judges the move first, and only the same wave opens the panel`() {
        val move = arrayOf("session/start" to START, "plan" to path(), "ticket" to TICKET, "confirm" to GO_ON, "result" to "!")
        val both = over("plain").replace("\"wave\": \"same\"", "\"wave\": \"changed\"").also { check("\"changed\"" in it) } // the late picture shows the board of the next battle
        for ((said, phase) in listOf(changed("plain") to Phase.CHANGED, over("plain") to Phase.OVER, both to Phase.OVER, same("plain").replace("\"wave\": \"same\"", "\"wave\": \"unknown\"") to Phase.UNSURE)) {
            val rig = script(*move, "result" to said, "session/stop" to "{}") { run(start, plan, go, strategy, yes) }
            assertEquals("no wave step against the judgement", listOf(phase, 1), listOf(rig.last.phase, rig.plays.size))
        }
        val rig = script(*move, "result" to same("plain"), "session/wave" to step(), "session/stop" to "{}") { run(start, plan, go, strategy, yes) }
        assertEquals(listOf(Phase.RULES, 1, null), listOf(rig.last.phase, rig.plays.size, rig.last.news))
    }

    @Test
    fun `after a wave change the bar names the two keys that lead on - in preview, in auto, and after a refusal of the plan`() {
        val way = "The wave has changed. New wave: tap Strategy or Next wave."
        val preview = script("session/start" to START, "plan" to path(), "ticket" to TICKET, "confirm" to GO_ON, "result" to changed("plain"), "session/stop" to "{}") { run(start, plan, go) }
        assertEquals("no text of the tools is on the bar", "W1 \u00B7 plain | $way", preview.bar(preview.last).status)
        val phone = "The wave changed. Read the enemy, then tap Next wave."
        val refused = script("session/start" to START, "plan" to ByHand.refused("wave_step", phone), "session/stop" to "{}") { run(start, plan) }
        assertEquals("W1 \u00B7 plain | Look at the game. The wave changed. Read the enemy, then tap Strategy or Next wave.", refused.bar(refused.last).status)
        assertEquals(listOf("Next wave", "Strategy"), refused.bar(refused.last).places.filter { it.tap != null }.map { it.label })
    }

    // ---- 5. another battle that the PC did not see begin, with Enemy read OFF (work order 162 round 2; review 159, M1). With the real service: `EnemyReadOffTest`

    private val most = mapOf("--total-combos" to "max")

    /** Enemy read OFF, the strategy `total most`, and the tap on Auto: the service asks "Another enemy?". [plan]: another answer to that first plan of auto. */
    private fun asked(plan: String = ANOTHER) = arrayOf("session/start" to OFF, "session/rules" to ByHand.ruled(most, "total most"), "session/wave" to GOES_ON, "plan" to plan)
    private val intoAuto = arrayOf(off, strategy, mark("--total-combos", "max"), use, auto)

    /** One move of auto, which ends the battle. */
    private val oneMove = arrayOf("plan" to path("total most", auto = GOES), "ticket" to TICKET, "confirm" to GO_ON, "result" to over("total most", auto = OVER_STOP))

    /** What each wave step named, but the mode. */
    private fun Rig.steps() = sent("session/wave").map { "${it["step"]} ${it["flags"] ?: "-"}" }

    @Test
    fun `another enemy - the bar has the question once, nothing moves, and each way on does what the question says`() {
        val question = { v: View ->
            assertEquals(listOf(Phase.IDLE, "another_enemy", false, null, Rules("total most", false)), listOf(v.phase, v.code, v.auto, v.plan, v.rules))
            Tap.Auto
        }
        // "The same enemy: tap Auto again." That step names the rules of the wave, and auto plays
        val same = script(*asked(), "session/wave" to GOES_ON, *oneMove, "session/stop" to "{}") {
            run(*intoAuto, { v ->
                val bar = Presenter(clock).bar(v, Form(noTouch = false, enemyRead = false))
                assertEquals("no ER | W1 \u00B7 total most | Look at the game. Another enemy? New battle or wave: tap Next wave. The same enemy: tap Auto again.", bar.status)
                assertEquals("the keys that the question names are alive", listOf("Plan", "Auto", "Next wave", "Strategy"), bar.places.filter { it.tap != null }.map { it.label })
                assertEquals("no move before the answer", 0, plays.size)
                question(v)
            })
        }
        assertEquals(listOf(listOf("same -", "same $most"), 1, Phase.OVER), listOf(same.steps(), same.plays.size, same.last.phase))
        assertEquals("one question", 1, same.views.count { it.code == "another_enemy" })
        // "New battle or wave: tap Next wave." The rules of the old battle go, with a word, and the next tap on Auto is an ordinary one
        val next = script(*asked(), "session/wave" to step(wave = 2), "session/wave" to step(wave = 2, mode = "auto-wave", auto = GOES), "plan" to "!", "session/stop" to "{}") {
            run(*intoAuto, next, yes, { v ->
                assertEquals(listOf(Phase.IDLE, 2, Rules("plain", false), "New wave. Cleared: total most. Tap Strategy to set your spin strategy"), listOf(v.phase, v.wave, v.rules, v.news))
                Tap.Auto
            })
        }
        assertEquals(listOf("same -", "next -", "same -"), next.steps())
        // Strategy and Use: a strategy for the enemy that stands there now. The answer still has the stop of before the set, and it is no text of the bar
        val stop = """{"may_continue": false, "reason": "plan was refused: another_enemy", "code": "another_enemy", "phone": "Another enemy? New battle or wave: tap Next wave. The same enemy: tap Auto again."}"""
        val other = script(*asked(), "session/rules" to ByHand.ruled(fire, "never: Fire", mode = "auto-wave", auto = stop), "session/wave" to step(mode = "auto-wave", auto = GOES, flags = FIRE, line = "never: Fire"), "plan" to "!", "session/stop" to "{}") {
            run(*intoAuto, strategy, mark("--total-combos", "max"), mark("--first-wave-no", "f"), use, { v ->
                assertEquals(listOf(Phase.IDLE, null, "Strategy set. Tap Plan or Auto"), listOf(v.phase, v.code, v.text))
                Tap.Auto
            })
        }
        assertEquals(listOf("same -", "same -"), other.steps())
        // Plan and a fold are no answer: a path in preview, and the question stays open until the tap on Auto
        val plan = script(*asked(), "session/wave" to step(flags = MOST, line = "total most"), "plan" to path("total most"), "session/wave" to GOES_ON, *oneMove, "session/stop" to "{}") {
            run(*intoAuto, { _ -> Tap.Fold }, { _ -> Tap.Unfold }, plan, { v ->
                assertEquals(Phase.READY, v.phase)
                Tap.Auto
            })
        }
        assertEquals(listOf(listOf("same -", "same -", "same $most"), 1), listOf(plan.steps(), plan.plays.size))
    }

    @Test
    fun `another enemy - a question that nobody has read is no question - after a lost answer the tap on Auto answers nothing, and the PC asks again`() {
        // the answer with the question is lost, or a Stop cuts the call: the bar never had it, so the next tap on Auto is an ordinary one. The question comes, and only then the tap on Auto is the answer
        for (gone in listOf("!", "...")) {
            val rig = script(*asked(gone), "session/wave" to GOES_ON, "plan" to ANOTHER, "session/wave" to GOES_ON, *oneMove, "session/stop" to "{}") {
                run(*intoAuto, { v ->
                    assertEquals(Phase.IDLE, v.phase)
                    assertFalse("another_enemy" == v.code)
                    Tap.Auto
                }, { v ->
                    assertEquals(listOf("another_enemy", 0), listOf(v.code, plays.size))
                    Tap.Auto
                })
            }
            assertEquals(gone, listOf(listOf("same -", "same -", "same $most"), 1), listOf(rig.steps(), rig.plays.size))
        }
        // the answer of the step with the user's word is lost: nobody knows if the service has it, so it is said again behind "Still wave 1?"
        val rig = script(*asked(), "session/wave" to "!", "session/wave" to GOES_ON, *oneMove, "session/stop" to "{}") {
            run(*intoAuto, auto, auto, { v ->
                assertEquals("Still wave 1? Yes starts auto", v.text)
                Tap.Yes
            })
        }
        assertEquals(listOf(listOf("same -", "same $most", "same $most"), 1), listOf(rig.steps(), rig.plays.size))
        // a new session knows no question of the old one
        val fresh = script(*asked(), "session/start" to OFF, "session/wave" to step(mode = "auto-wave", auto = GOES), "plan" to "!", "session/stop" to "{}") { run(*intoAuto, off, auto) }
        assertEquals(listOf("same -", "same -"), fresh.steps())
    }

    // ---- the real service

    @Test
    fun `the end of a battle with the real service - a black screen after the last move, then a new battle with no rule`() {
        // record_answers.py, `battle_over`: VICTORY, then two captures of a black screen (the way of both battles of 2026-12-26), then the step to the next wave and a plan
        val rows = recorded("battle_over")
        val rig = Rig(get = FakeService.listing(ByHand.LIST), act = Rig.follow(rows, errors)).use { rig ->
            rig.run({ Tap.Start(Settings(flags = mapOf("--first-combos" to "3+"))) }, plan, go, { v ->
                assertEquals(listOf(Phase.OVER, null, "W1 | The battle is over. New battle: tap Strategy or Next wave."), listOf(v.phase, v.rules, rig.bar(v).status))
                Tap.Wave(WaveStep(next = true))
            }, yes, { v ->
                assertEquals(listOf(Phase.IDLE, 2, Rules("plain", false), "New battle. Cleared: first 3+. Tap Strategy to set your spin strategy"), listOf(v.phase, v.wave, v.rules, v.news))
                Tap.Plan
            })
            assertEquals(emptyList<String>(), errors)
            assertEquals(rows.map { it.call }, rig.service.calls)
            rig
        }
        assertEquals(listOf(Phase.READY, 1), listOf(rig.last.phase, rig.plays.size))
        assertNotNull(rig.last.path)
        assertNull(rig.last.news)
        assertTrue("the app watched the black screen until the service had judged", rig.views.any { it.phase == Phase.WATCHING && it.said == "No board is on the screen. Is the battle over? Looking again." })
    }

    private companion object {
        val TURN = recorded("uncertain") // start, plan, ticket, confirm, result (not settled), result (settled), stop
        val START = ByHand.with(TURN[0].answer)
        val TICKET = TURN[2].answer
        val GO_ON = TURN[3].answer
        const val GOES = """{"may_continue": true, "reason": null}"""
        const val FIRE = """{"--first-wave-no": "f"}"""

        /** The refusal of a plan after the end of a battle, as bridge/core.py gives it (`_ended`). */
        val ENDED = ByHand.refused("battle_over", "The battle is over. On the board of the next battle: tap Next wave.", line = "never: Fire", open = true)

        /** The start of a session with Enemy read OFF, the one question of auto there (`_other_enemy` in bridge/core.py), and the step to auto with `total most`. */
        val OFF = ByHand.with(TURN[0].answer.replaceFirst("{", "{\"enemy_read\": false, "))
        val ANOTHER = ByHand.refused("another_enemy", "Another enemy? New battle or wave: tap Next wave. The same enemy: tap Auto again.", line = "total most")
        const val MOST = """{"--total-combos": "max"}"""
        val GOES_ON = step(mode = "auto-wave", auto = GOES, flags = MOST, line = "total most")
        const val OVER_STOP = """{"may_continue": false, "reason": "the battle is over", "code": "battle_over", "phone": "The battle is over. On the board of the next battle: tap Next wave."}"""

        /** The recorded plan without the question about the enemy. */
        fun path(line: String = "plain", wave: Int = 1, auto: String = "null") = ByHand.with(
            TURN[1].answer.replace(Regex("\"warnings\": \\[.*?]"), "\"warnings\": []").replace("\"wave\": 1", "\"wave\": $wave").replace("\"auto\": null", "\"auto\": $auto"), line,
        )

        fun same(line: String, open: Boolean = false) = ByHand.with(TURN[5].answer, line, open)
        fun changed(line: String) = same(line, open = line != "plain").replace("\"wave\": \"same\"", "\"wave\": \"changed\"").also { check("\"changed\"" in it) }

        /** The judgement of a move that ended the battle. */
        fun over(line: String, open: Boolean = false, auto: String = "null") = same(line, open).replace("\"battle_over\": false", "\"battle_over\": true").replace("\"auto\": null", "\"auto\": $auto").also { check("\"battle_over\": true" in it) }

        fun step(wave: Int = 1, mode: String = "preview", flags: String = "{}", line: String = "plain", open: Boolean = false, auto: String = "null") =
            """{"wave": $wave, "mode": "$mode", "flags": $flags, "auto": $auto, ${ByHand.now(line, open)}}"""
    }
}
