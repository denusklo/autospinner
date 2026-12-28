package dev.autospinner.client.session

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.FakeService
import dev.autospinner.client.net.Limits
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
 * Work order 153: the rules of a wave in the state machine. The key Rules, the phase RULES with its panel, the one call of `session/rules`, the lost answer, and what the question about the
 * enemy says. Through the real client and HTTP, as `TurnsTest`. Two tests play recorded conversations with the real list (`rules`, `rules_open`). In the others the answers about the rules are those of
 * [ByHand], and each other answer is a recorded one of a service from before the list with the field `rules_now` put in.
 *
 * The rig checks in each test: `session/rules` comes only in SENDING, with rules only as the set of the tap on Use that is being done and one time for it, without rules only after Rules,
 * Plan or Auto; no other call and no picture comes in RULES or SENDING; and a view has a panel exactly in RULES.
 */
class RulesTurnsTest {
    @get:Rule val hang: Timeout = Timeout(10, TimeUnit.MINUTES) // for a deadlock only: no test measures the time

    private val errors = java.util.Collections.synchronizedList(ArrayList<String>())
    private val fire = mapOf("--first-wave-no" to "f")

    private val start = { _: View -> Tap.Start(Settings()) }
    private val plan = { _: View -> Tap.Plan }
    private val auto = { _: View -> Tap.Auto }
    private val yes = { _: View -> Tap.Yes }
    private val back = { _: View -> Tap.Back }
    private val end = { _: View -> Tap.End }

    /** The key Rules: the view must say that it is alive. */
    private val rules = { v: View ->
        assertTrue("Rules in ${v.phase}: ${v.text}", v.takes(Button.RULES))
        Tap.Rules
    }

    /** A tap on a value of the panel that is on the screen. */
    private fun mark(id: String, value: String) = { v: View ->
        assertTrue("$id=$value in ${v.phase}", v.panel!!.takes(id, value))
        Tap.Mark(id, value)
    }

    /** The key Use of the bar: it names the set that the panel shows. */
    private val use = { v: View -> Tap.Use(v.panel!!.flags()) }

    private fun Rig.counts() = listOf(service.calls.size, captures, plays.size)
    private fun Rig.sets() = service.seen.filter { it.call == "session/rules" }.map { it.fields["flags"] }

    /** A service with the list [list] (null: none) that gives these answers in this order; no other call may come. "!" = it dies. "..." = it never answers. */
    private fun script(vararg answers: Pair<String, String>, list: String? = ByHand.LIST, limits: Limits = FakeService.SLOW, get: ((String) -> Act)? = null, body: Rig.() -> Unit): Rig {
        val rig = Rig(limits, get = get ?: if (list == null) FakeService.OLD else FakeService.listing(list)) { i, r ->
            val (call, body) = answers.getOrElse(i) { "nothing" to "!" }
            if (call != r.call) errors += "call $i: ${r.call}, not $call"
            when {
                body == "!" -> Act.Die
                body == "..." -> Act.Silence
                body.startsWith("400") -> Act.Answer(400, body.drop(3))
                else -> Act.Answer(200, body)
            }
        }
        return rig.use {
            it.body()
            assertEquals(emptyList<String>(), errors)
            assertEquals(answers.map { a -> a.first }, it.service.calls)
            it
        }
    }

    // ---- the real service, recorded

    private fun real(scene: String, vararg user: (View) -> Tap): Rig {
        val rows = recorded(scene)
        return Rig(get = ByHand.TODAY, act = Rig.follow(rows, errors)).use { rig ->
            rig.run(*user)
            assertEquals(emptyList<String>(), errors)
            assertEquals(rows.map { it.call }, rig.service.calls)
            rig
        }
    }

    /** The first value of the first row of the panel, as the scenes take it: no name of an option is here. */
    private val first = { v: View -> v.panel!!.options.wave.first().let { Tap.Mark(it.id, it.choices.first().value) } }

    @Test
    fun `the real service - a rule, a path with it, the same set again, and the plain wave`() {
        val rig = real("rules", start, rules, first, use, { v ->
            assertEquals(listOf(Phase.IDLE, Rules("first 4+", false)), listOf(v.phase, v.rules))
            Tap.Plan
        }, { v ->
            assertEquals(listOf(Phase.READY, Rules("first 4+", false)), listOf(v.phase, v.rules))
            Tap.Rules
        }, { v ->
            assertEquals("the panel has the rule that the service has", mapOf("--first-combos" to "4+"), v.panel!!.flags())
            Tap.Use(v.panel!!.flags())
        }, { v ->
            assertEquals("the same set makes the plan void", listOf(Phase.IDLE, null, Rules("first 4+", false)), listOf(v.phase, v.plan, v.rules))
            Tap.Rules
        }, { Tap.Clear }, use, { v ->
            assertEquals(listOf(Phase.IDLE, Rules("plain", false)), listOf(v.phase, v.rules))
            Tap.End
        })
        assertEquals(listOf(1, 0), listOf(rig.captures, rig.plays.size))
    }

    @Test
    fun `the real service - rules that are to check - the path has the short word, auto stops, Use says that they are still right, and auto plays`() {
        val rig = real("rules_open", { Tap.Start(Settings(enemyRead = false)) }, rules, first, use, plan, { v -> Tap.Go(v.plan!!.id) }, { v ->
            assertEquals("the enemy HP bar ended: the same enemy, or another one", listOf(Phase.UNSURE, Rules("first 4+", true)), listOf(v.phase, v.rules))
            Tap.Plan
        }, yes, { v ->
            // review 153 round 2, L13: the real warning is the sentence that the short word of the app stands for
            assertEquals(listOf(Phase.READY, Rules("first 4+", true), "${v.plan!!.brief}. Check it: tap Strategy"), listOf(v.phase, v.rules, v.text))
            assertEquals(1, v.plan!!.warnings.size)
            Tap.Auto
        }, { v ->
            assertEquals(listOf(Phase.IDLE, "rules_check", ByHand.CHECK, false), listOf(v.phase, v.code, v.said, v.auto))
            Tap.Rules
        }, use, { v ->
            assertEquals(listOf(Phase.IDLE, "Strategy set. Tap Plan or Auto", null, Rules("first 4+", false)), listOf(v.phase, v.text, v.code, v.rules))
            Tap.Auto
        })
        assertEquals(listOf(2, Phase.CHANGED), listOf(rig.plays.size, rig.last.phase))
    }

    // ---- the key and the phases

    @Test
    fun `Rules counts in each phase of a session at rest - and in no busy phase, in no question and not in the panel itself`() {
        val seen = HashSet<Phase>()
        fun Rig.watch() {
            onView = { v ->
                seen += v.phase
                assertTrue("the session has a list from its first view after the start on", v.listed || v.phase == Phase.OFF || v.phase == Phase.STARTING)
                // work order 157: also in UNSURE, CHANGED and OVER. The tap itself is in the list of the user below (and in `BattleOverTest`): it would count here
                if (v.phase in setOf(Phase.IDLE, Phase.READY, Phase.UNSURE, Phase.CHANGED, Phase.OVER)) assertTrue("${v.phase}", v.takes(Button.RULES))
                else {
                    assertFalse("the key in ${v.phase}", v.takes(Button.RULES))
                    assertFalse("the tap in ${v.phase}", turns.tap(Tap.Rules))
                }
            }
        }
        // preview: a path, a question, a move after which the wave has changed, the step to the next wave, and the panel itself
        val rig = script(
            "session/start" to START, "plan" to path(), "ticket" to TICKET, "confirm" to GO_ON, "result" to CHANGED, "session/wave" to step(wave = 2),
            "session/rules" to ByHand.ruled(emptyMap(), "plain", wave = 2), "session/stop" to "{}",
        ) {
            watch()
            run(start, plan, { Tap.Wave(WaveStep(next = true)) }, { Tap.No }, { v -> Tap.Go(v.plan!!.id) }, { Tap.Wave(WaveStep(next = true)) }, yes, rules, use)
        }
        assertEquals(1, rig.plays.size)
        // a move without a judgement: nobody knows the wave
        script("session/start" to START, "plan" to path(), "ticket" to TICKET, "confirm" to GO_ON, "result" to "!", "session/stop" to "{}") {
            watch()
            run(start, plan, { v -> Tap.Go(v.plan!!.id) })
            assertEquals(Phase.UNSURE, last.phase)
        }
        // the battle is over after the move
        script("session/start" to START, "plan" to path(), "ticket" to TICKET, "confirm" to GO_ON, "result" to same("plain").replace("\"battle_over\": false", "\"battle_over\": true"), "session/stop" to "{}") {
            watch()
            run(start, plan, { v -> Tap.Go(v.plan!!.id) })
            assertEquals(Phase.OVER, last.phase)
        }
        assertEquals("each phase was on the screen (but the pane `Board` of work order 162, which this service does not have)", Phase.entries.toSet() - Phase.BOARD, seen)
    }

    @Test
    fun `a service without the list - no key Rules in any phase, no call for the rules, and each answer is read as before`() {
        // The recorded conversation of an auto wave, with the service of today: its `health` has no `features`
        val rows = recorded("auto")
        Rig(act = Rig.follow(rows, errors)).use { rig ->
            rig.onView = { v ->
                assertEquals("${v.phase}", listOf(false, null, false, null, false), listOf(v.listed, v.rules, v.unknown, v.panel, v.takes(Button.RULES)))
                for (tap in listOf(Tap.Rules, Tap.Mark("--first-wave-no", "f"), Tap.Use(emptyMap()), Tap.Clear, Tap.Back)) assertFalse("${tap.button} in ${v.phase}", rig.turns.tap(tap))
            }
            rig.run(start, plan, { v -> assertNotNull(v.read); Tap.Enemy }, yes, auto, { Tap.Wave(WaveStep(next = true)) }, yes, plan)
            assertEquals(emptyList<String>(), errors)
            assertEquals(rows.map { it.call }, rig.service.calls)
            assertEquals("one question at the start, and no call for a list", listOf("health"), rig.service.asked)
        }
    }

    @Test
    fun `the list is asked at each session start, before the session - and an answer that is not one of the bridge ends the start`() {
        val rig = script("session/start" to START, "session/start" to START, "session/stop" to "{}") { run(start, start) }
        assertEquals(listOf("health", "options", "health", "options"), rig.service.asked)
        assertEquals(listOf(Phase.IDLE, true, Rules("plain", false)), rig.last.let { listOf(it.phase, it.listed, it.rules) })
        // no answer of the bridge. No session is asked for, and the bar has its key Start again
        val bad = script(get = { Act.Answer(200, if (it == "health") """{"service": "bridge", "protocol": 1, "features": ["options"]}""" else """{"service": "other", "protocol": 1}""") }) { run(start) }
        assertEquals(listOf(Phase.OFF, "broken_answer", false), bad.last.let { listOf(it.phase, it.code, it.listed) })
        assertEquals(listOf("health", "options"), bad.service.asked)
        // no answer to the first question: no session either
        val silent = script(get = { Act.Die }) { run(start) }
        assertEquals(listOf(Phase.OFF, "no_connection", "No connection to the PC (health)"), silent.last.let { listOf(it.phase, it.code, it.text) })
        // a service with the list whose start does not say which rules count: no session
        val mute = script("session/start" to TURN[0].answer) { run(start) }
        assertEquals(listOf(Phase.OFF, "broken_answer"), mute.last.let { listOf(it.phase, it.code) })
    }

    @Test
    fun `a list that the app cannot show - the session starts without the key Strategy, and one brown line says why`() {
        // Issue #134 (review 153, M3): one more row, or a new kind of row, in the list of a later service ended each start of this app
        for (list in listOf(ByHand.made(2).replace("\"kind\": \"one\"", "\"kind\": \"stepper\""), ByHand.made(41))) for (enemyRead in listOf(true, false)) {
            val started = if (enemyRead) START else START.replaceFirst("{", "{\"enemy_read\": false, ")
            val rig = script("session/start" to started, "plan" to path("never: Fire"), "session/stop" to "{}", list = list) {
                run({ Tap.Start(Settings(enemyRead = enemyRead)) }, { v ->
                    assertEquals(listOf(Phase.IDLE, NO_LIST, true, false, null, null), listOf(v.phase, v.code, v.look, v.listed, v.rules, v.news))
                    val off = if (enemyRead) "" else "Enemy read is OFF: you set the rules. "
                    val bar = Presenter(clock).bar(v, Form(enemyRead = enemyRead))
                    assertEquals("NO TOUCH | ${if (enemyRead) "" else "no ER | "}Wave 1. ${off}The PC has a list of rules that this app cannot show: there is no key Strategy [list_unshown]", bar.status)
                    assertEquals(listOf(dev.autospinner.client.ui.Tone.LOOK, null), listOf(bar.tone, bar.rules))
                    assertFalse("no key, no tap", turns.tap(Tap.Rules))
                    Tap.Plan
                }, { v ->
                    assertEquals("a path as with a service without a list, and the line does not come again", listOf(Phase.READY, false, null, false), listOf(v.phase, v.look, v.rules, "cannot show" in v.text))
                    Tap.End
                })
            }
            assertEquals(listOf("health", "options"), rig.service.asked)
        }
        // the list changes in a session, and the new one cannot be shown: the key goes, and the line says why
        var now = ByHand.LIST
        script("session/start" to START, "session/rules" to ByHand.refused("options_changed", ByHand.CHANGED, line = "plain"), "session/stop" to "{}", get = { name -> FakeService.listing(now)(name) }) {
            run(start, rules, mark("--first-wave-no", "f"), use, { now = ByHand.made(41); Tap.Rules }, { v ->
                assertEquals(listOf(Phase.IDLE, NO_LIST, true, false, null, false), listOf(v.phase, v.code, v.look, v.listed, v.rules, v.unknown))
                Tap.End
            })
        }
    }

    // ---- the panel

    @Test
    fun `the panel - no picture, no call and no touch while it is open, each tap that is not in its table is dropped, and the marks are no rules`() {
        var before = emptyList<Int>()
        fun everyOther(v: View) = listOf(
            Tap.Start(Settings()), Tap.Plan, Tap.Go(v.plan?.id ?: ""), Tap.Replan(v.plan?.id ?: ""), Tap.Auto, Tap.Wave(WaveStep(true)), Tap.Wave(WaveStep(false)), Tap.Enemy, Tap.Yes, Tap.No, Tap.Stop, Tap.Fold,
            Tap.Unfold, Tap.Rules,
            Tap.Mark("--beam", "800"), Tap.Mark("--first-wave-no", "x"), Tap.Mark("", ""), // a row and a value that the list does not have
        )
        val rig = script("session/start" to START, "session/stop" to "{}") {
            run(start, { v ->
                before = counts()
                assertEquals(listOf(Phase.IDLE, "Wave 1", Rules("plain", false), null), listOf(v.phase, v.text, v.rules, v.panel))
                Tap.Rules
            }, { v ->
                assertEquals(listOf(Phase.RULES, "Strategy: tap the choices. Then Use", false, null), listOf(v.phase, v.text, v.look, v.path))
                assertTrue("the panel opens with the rules of the service: none", v.panel!!.empty)
                for (tap in everyOther(v) + Tap.Use(fire)) assertFalse("${tap.button} in RULES", turns.tap(tap))
                Tap.Mark("--first-wave-no", "f")
            }, { v ->
                assertEquals("the mark is on the panel", fire, v.panel!!.flags())
                assertEquals("and it is no rule: the view has the rules of the last answer of the service", Rules("plain", false), v.rules)
                assertFalse("a value that cannot go with the marked one", turns.tap(Tap.Mark("--first-wave-have", "f")))
                assertFalse("a Use for the set of an older view", turns.tap(Tap.Use(emptyMap())))
                for (tap in everyOther(v)) assertFalse("${tap.button} in RULES", turns.tap(tap))
                Tap.Mark("--first-wave-no", "w")
            }, { v ->
                assertEquals(mapOf("--first-wave-no" to "w,f"), v.panel!!.flags())
                Tap.Clear
            }, { v ->
                assertEquals(listOf(Phase.RULES, true), listOf(v.phase, v.panel!!.empty))
                Tap.Mark("--shield-rule", "keep_one")
            }, { v ->
                assertEquals(mapOf("--shield-rule" to "keep_one"), v.panel!!.flags())
                Tap.Back
            }, { v ->
                assertEquals("Back: the rest of before, and nothing was sent", listOf(Phase.IDLE, "Wave 1", Rules("plain", false), null, false), listOf(v.phase, v.text, v.rules, v.panel, v.unknown))
                assertEquals("no call to the PC, no picture, nothing for the finger", before, counts())
                for (tap in listOf(Tap.Mark("--shield-rule", "keep_one"), Tap.Use(mapOf("--shield-rule" to "keep_one")), Tap.Clear, Tap.Back)) assertFalse("${tap.button} without a panel", turns.tap(tap))
                Tap.Rules
            }, { v ->
                assertTrue("the panel begins again with the rules of the service, not with the marks that were left", v.panel!!.empty)
                Tap.End
            })
        }
        assertEquals(listOf(Phase.OFF, Phase.STARTING, Phase.IDLE, Phase.RULES, Phase.IDLE, Phase.RULES, Phase.CLOSED), rig.phases)
        assertEquals(emptyList<Any?>(), rig.sets())
        assertEquals(0, rig.captures + rig.plays.size)
    }

    @Test
    fun `Use sends the whole set one time, drops the plan first and starts nothing - and Back from a path gives the same plan`() {
        var first = ""
        var atUse = emptyList<Int>()
        val keep = mapOf("--shield-rule" to "keep_one")
        val rig = script(
            "session/start" to START, "plan" to path(), "session/rules" to ByHand.ruled(keep, "shield: keep 1"), "plan" to path("shield: keep 1").replace(ID, "second-plan"),
            "session/rules" to ByHand.ruled(keep, "shield: keep 1"), "session/stop" to "{}",
        ) {
            onView = { v -> if (v.phase == Phase.SENDING) assertNull("the plan is dropped BEFORE the call", v.plan) }
            run(start, plan, { v ->
                assertEquals(Phase.READY, v.phase)
                first = v.plan!!.id
                Tap.Rules
            }, { v ->
                assertEquals("the path leaves the screen, and the plan waits", listOf(Phase.RULES, null, first), listOf(v.phase, v.path, v.plan?.id))
                assertFalse("no Go while the panel is open", turns.tap(Tap.Go(first)))
                Tap.Back
            }, { v ->
                assertEquals("Back: the same plan, with its path and its Go", listOf(Phase.READY, first, true), listOf(v.phase, v.plan?.id, v.path != null && v.takes(Button.GO)))
                assertEquals("nothing was sent for it", listOf(2, 1, 0), counts())
                Tap.Rules
            }, mark("--shield-rule", "keep_one"), { v ->
                atUse = counts()
                Tap.Use(v.panel!!.flags())
            }, { v ->
                assertEquals("Use: a rest without a plan, with the rules as the service has them", listOf(Phase.IDLE, "Strategy set. Tap Plan or Auto", null, Rules("shield: keep 1", false), false, false), listOf(v.phase, v.text, v.plan, v.rules, v.auto, v.unknown))
                assertEquals("one call, no picture, no touch: no plan, no ticket and no GO follows Use by itself", listOf(atUse[0] + 1, atUse[1], atUse[2]), counts())
                assertFalse("the Go of the old path is dead", turns.tap(Tap.Go(first)))
                Tap.Plan
            }, { v ->
                assertEquals("the next plan is a new one, on a new picture", listOf(Phase.READY, "second-plan", 2), listOf(v.phase, v.plan?.id, captures))
                Tap.Rules
            }, { v ->
                assertEquals("the panel opens with the rules that count", keep, v.panel!!.flags())
                Tap.Use(v.panel!!.flags()) // no change: "they are still right"
            }, { v ->
                assertEquals("the same set makes the open plan void too", listOf(Phase.IDLE, null), listOf(v.phase, v.plan))
                assertFalse(turns.tap(Tap.Go("second-plan")))
                Tap.End
            })
        }
        val sent = rig.service.seen.filter { it.call == "session/rules" }
        assertEquals("the whole set, with the version of the list, and no picture", listOf(mapOf("session" to TURN[0].fields.text("session"), "options" to ByHand.VERSION, "flags" to keep), 0), listOf(sent[0].fields, sent[0].frames.size))
        assertEquals(listOf(keep, keep), rig.sets())
        assertEquals(0, rig.plays.size)
        assertEquals(listOf(Phase.OFF, Phase.STARTING, Phase.IDLE, Phase.PLANNING, Phase.READY, Phase.RULES, Phase.READY, Phase.RULES, Phase.SENDING, Phase.IDLE, Phase.PLANNING, Phase.READY, Phase.RULES, Phase.SENDING, Phase.IDLE, Phase.CLOSED), rig.phases)
    }

    @Test
    fun `an accepted set takes the word about the enemy away - and the question of Enemy read names the rules in the words of the service`() {
        val rig = script(
            "session/start" to START, "plan" to asks(), "session/wave" to step(), "session/rules" to ByHand.ruled(fire, "never: Fire"),
            "session/wave" to step(flags = "{\"--first-wave-no\": \"f\"}", line = "never: Fire"), "plan" to asks("never: Fire"), "session/wave" to step(flags = "{\"--first-wave-no\": \"f\"}", line = "never: Fire"),
            "session/stop" to "{}",
        ) {
            run(start, plan, { v ->
                assertEquals("unknown", v.read?.iconRead)
                Tap.Enemy
            }, { v ->
                assertEquals("a plain wave: the sentence names no rule", "Look at the game. No rule: I read the enemy text, and it has no rule for this wave (the PC cannot name the icon)", v.text)
                Tap.Yes
            }, { v ->
                assertEquals(listOf(Phase.IDLE, "Wave 1. Enemy read: no rule", true), listOf(v.phase, v.text, v.word))
                Tap.Rules
            }, mark("--first-wave-no", "f"), use, { v ->
                // the word was "no rule beside the rules of then". The service drops it with the set, and so does the app: the bar says it, and the question is asked again
                assertEquals(listOf(Phase.IDLE, "Strategy set. Tap Plan or Auto", true, false, null, Rules("never: Fire", false)), listOf(v.phase, v.text, v.dropped, v.word, v.read, v.rules))
                assertFalse("no answer about the enemy is open: the next plan asks again", turns.tap(Tap.Enemy))
                Tap.Plan
            }, { v ->
                assertEquals(listOf(Phase.READY, "unknown"), listOf(v.phase, v.read?.iconRead))
                Tap.Enemy
            }, { v ->
                assertEquals("Look at the game. No rule: I read the enemy text, and it has no rule for this wave beside never: Fire (the PC cannot name the icon)", v.text)
                assertFalse("no name of an option of the PC tools is in the question", "--" in v.text)
                Tap.Yes
            }, { v ->
                assertEquals(listOf(Phase.IDLE, "Wave 1. Enemy read: no rule", true, Rules("never: Fire", false)), listOf(v.phase, v.text, v.word, v.rules))
                Tap.End
            })
        }
        // the step of the tap on Plan says nothing about the icon: the word was dropped, and the service forgets it at this step too
        assertEquals(listOf("unknown", null, "unknown"), rig.service.seen.filter { it.call == "session/wave" }.map { it.fields["icon_read"] })
        assertEquals(listOf<Any?>(fire), rig.sets())
    }

    // ---- the lost answer, and the refusals

    @Test
    fun `a lost answer of Use - a rest that says not known, the set is not sent again, and Plan, Auto and Rules first ask the service and start nothing`() {
        val lost = arrayOf("session/start" to START, "plan" to path(), "session/rules" to "!")
        val toUse = arrayOf(start, plan, rules, mark("--first-wave-no", "f"), use)
        fun View.notKnown() {
            assertEquals(listOf(Phase.IDLE, "no_connection", "No connection to the PC (session/rules). Strategy: not known. Tap Strategy", true, true, null, null), listOf(phase, code, text, look, unknown, plan, read))
            assertTrue("Rules, Plan and Auto are alive", takes(Button.RULES) && takes(Button.PLAN) && takes(Button.AUTO))
        }
        // (1) nothing more is tapped: one call, with the set, and no second one
        var rig = script(*lost, "session/stop" to "{}") { run(*toUse, { v -> v.notKnown(); Tap.End }) }
        assertEquals(listOf<Any?>(fire), rig.sets())
        assertEquals("the picture of the plan before, and none after", 1, rig.captures)
        // (2) Plan: the app asks which rules count (the same call without rules), shows the answer, and stops. Here the service did not take the set
        rig = script(*lost, "session/rules" to ByHand.ruled(emptyMap(), "plain"), "session/stop" to "{}") {
            run(*toUse, { v -> v.notKnown(); Tap.Plan }, { v ->
                assertEquals("the rules of the service, and no plan", listOf(Phase.IDLE, "This is the strategy that the PC has. Tap again, or tap Strategy", Rules("plain", false), false, null), listOf(v.phase, v.text, v.rules, v.unknown, v.plan))
                Tap.End
            })
        }
        assertEquals("the second call has no rules: it changes nothing", listOf(fire, null), rig.sets())
        assertEquals(listOf(1, 0), listOf(rig.captures, rig.plays.size))
        // (3) Auto: the same, and auto does not start. Here the service had taken the set
        rig = script(*lost, "session/rules" to ByHand.ruled(fire, "never: Fire"), "session/stop" to "{}") {
            run(*toUse, { v -> v.notKnown(); Tap.Auto }, { v ->
                assertEquals(listOf(Phase.IDLE, Rules("never: Fire", false), false, false), listOf(v.phase, v.rules, v.unknown, v.auto))
                Tap.End
            })
        }
        assertEquals(listOf(fire, null), rig.sets())
        // (4) Rules: the app asks, and the panel opens with the rules that the service has
        rig = script(*lost, "session/rules" to ByHand.ruled(fire, "never: Fire"), "session/stop" to "{}") {
            run(*toUse, { v -> v.notKnown(); Tap.Rules }, { v ->
                assertEquals(listOf(Phase.RULES, fire, Rules("never: Fire", false), false), listOf(v.phase, v.panel!!.flags(), v.rules, v.unknown))
                Tap.End
            })
        }
        assertEquals(listOf(fire, null), rig.sets())
        // (5) the question is lost too: still not known, and still nothing but the question is sent
        rig = script(*lost, "session/rules" to "!", "session/rules" to "!", "session/stop" to "{}") {
            run(*toUse, { v -> v.notKnown(); Tap.Plan }, { v ->
                assertEquals(listOf(Phase.IDLE, true, "No connection to the PC (session/rules)"), listOf(v.phase, v.unknown, v.text))
                Tap.Rules
            }, { v ->
                assertEquals("no panel without the rules of the service", listOf(Phase.IDLE, true, null), listOf(v.phase, v.unknown, v.panel))
                Tap.End
            })
        }
        assertEquals(listOf(fire, null, null), rig.sets())
        assertEquals(1, rig.captures)
        // (6) no answer in time
        rig = script("session/start" to START, "session/rules" to "...", "session/stop" to "{}", limits = Limits(900, 100)) {
            run(start, rules, mark("--first-wave-no", "f"), use, { v ->
                assertEquals(listOf(Phase.IDLE, "timeout", "The PC does not answer (session/rules). Strategy: not known. Tap Strategy", true), listOf(v.phase, v.code, v.text, v.unknown))
                Tap.End
            })
        }
        assertEquals(listOf<Any?>(fire), rig.sets())
        // (8) review 153, L1: the plan before asked about the enemy icon. After the lost answer no answer about the enemy is open: its sentence would say "no rule beside" rules
        // that nobody knows. The key Enemy read is dead until a plan asks again
        rig = script("session/start" to START, "plan" to asks(), "session/rules" to "!", "session/stop" to "{}") {
            run(start, plan, { v ->
                assertEquals("the plan asks about the icon: Enemy read is alive", listOf(Phase.READY, "unknown", true), listOf(v.phase, v.read?.iconRead, v.takes(Button.ENEMY)))
                Tap.Rules
            }, mark("--first-wave-no", "f"), use, { v ->
                v.notKnown() // `read` is null there
                assertFalse("a tap on Enemy read is dropped", turns.tap(Tap.Enemy))
                Tap.End
            })
        }
        assertEquals(listOf("session/start", "plan", "session/rules", "session/stop"), rig.service.calls)
        // (7) the step to the next wave makes the rules known again: each wave starts with no rule, and the answer of the step says so
        rig = script(*lost, "session/wave" to step(wave = 2), "session/stop" to "{}") {
            run(*toUse, { v -> v.notKnown(); Tap.Wave(WaveStep(next = true)) }, yes, { v ->
                assertEquals(listOf(Phase.IDLE, 2, false, Rules("plain", false)), listOf(v.phase, v.wave, v.unknown, v.rules))
                Tap.End
            })
        }
        assertEquals(listOf<Any?>(fire), rig.sets())
    }

    @Test
    fun `a Stop does not cut the call of Use - its answer counts, and the Stop takes the word about the enemy away as each Stop`() {
        lateinit var made: Rig
        made = Rig(get = FakeService.listing(ByHand.LIST)) { _, r ->
            when (r.call) {
                "session/start" -> Act.Answer(200, START)
                "session/rules" -> Act.Answer(200, ByHand.ruled(fire, "never: Fire")).also { assertTrue("Stop counts in SENDING", made.turns.tap(Tap.Stop)) }
                else -> Act.Answer(200, "{}")
            }
        }
        made.use { rig ->
            rig.run(start, rules, mark("--first-wave-no", "f"), use, { v ->
                assertEquals("the answer came and counts", listOf(Phase.IDLE, "Strategy set. Tap Plan or Auto", Rules("never: Fire", false), false), listOf(v.phase, v.text, v.rules, v.unknown))
                Tap.End
            })
            assertEquals(listOf("session/start", "session/rules", "session/stop"), rig.service.calls)
        }
    }

    @Test
    fun `a Stop in the call of Use counts also when the service refuses the set - without it a kept refusal keeps the word about the enemy, with it the word is gone`() {
        // Review 153, L3: `busy` says nothing about the enemy, so only the Stop can take the word away here
        for (stops in listOf(false, true)) {
            lateinit var made: Rig
            made = Rig(get = FakeService.listing(ByHand.LIST)) { _, r ->
                when (r.call) {
                    "session/start" -> Act.Answer(200, START)
                    "plan" -> Act.Answer(200, asks())
                    "session/wave" -> Act.Answer(200, step(mode = r.fields["mode"] as String, auto = if (r.fields["mode"] == "auto-wave") GOES else "null"))
                    "session/rules" -> Act.Answer(200, ByHand.refused("busy", "The PC is still busy.")).also { if (stops) assertTrue(made.turns.tap(Tap.Stop)) }
                    else -> Act.Answer(200, "{}")
                }
            }
            made.use { rig ->
                rig.run(start, plan, { Tap.Enemy }, yes, { v -> assertTrue(v.word); Tap.Rules }, mark("--first-wave-no", "f"), use, { v ->
                    assertEquals("Stop: $stops", listOf(Phase.IDLE, "busy", !stops, stops), listOf(v.phase, v.code, v.word, v.dropped))
                    Tap.End
                })
            }
        }
    }

    @Test
    fun `a refusal of Use changes nothing - the bar has the text of the service and the rules that still count, no draft stays, and a new list is asked for at the next Rules`() {
        // (1) the service does not take the set: all or nothing
        var rig = script("session/start" to START, "plan" to path(), "session/rules" to ByHand.refused("rules_refused", ByHand.REFUSED, line = "plain"), "session/stop" to "{}") {
            run(start, plan, rules, mark("--shield-rule", "keep_one"), use, { v ->
                assertEquals(listOf(Phase.IDLE, "rules_refused", ByHand.REFUSED, Rules("plain", false), false, null, null), listOf(v.phase, v.code, v.said, v.rules, v.unknown, v.panel, v.plan))
                Tap.Rules
            }, { v ->
                assertTrue("the panel has the rules of the service again, not the set that was refused", v.panel!!.empty)
                Tap.End
            })
        }
        assertEquals(1, rig.sets().size)
        // (2) the list of the service is another one now: the next tap on Rules asks for it first, and Use then names the new version
        var list = ByHand.LIST
        val get = { name: String -> FakeService.listing(list)(name) }
        rig = script(
            "session/start" to START, "session/rules" to ByHand.refused("options_changed", ByHand.CHANGED, line = "plain"), "session/rules" to ByHand.ruled(mapOf("id-1" to "v1.1"), "a line"), "session/stop" to "{}", get = get,
        ) {
            run(start, rules, mark("--first-wave-no", "f"), use, { v ->
                assertEquals(listOf(Phase.IDLE, "options_changed", ByHand.CHANGED, false), listOf(v.phase, v.code, v.said, v.unknown))
                assertEquals("the list is asked for at the tap, not before", listOf("health", "options"), service.asked.toList())
                list = ByHand.made(2)
                Tap.Rules
            }, { v ->
                assertEquals(listOf(Phase.RULES, "made-2", listOf("Title of row 1", "Title of row 2")), listOf(v.phase, v.panel!!.options.version, v.panel!!.options.wave.map { it.title }))
                assertEquals(listOf("health", "options", "health", "options"), service.asked.toList())
                Tap.Mark("id-1", "v1.1")
            }, use, end)
        }
        assertEquals(listOf(ByHand.VERSION, "made-2"), rig.service.seen.filter { it.call == "session/rules" }.map { it.fields["options"] })
        // (3) a request that the service did not take (400): nothing was done, so the rules are still known
        rig = script("session/start" to START, "session/rules" to "400{\"error\": \"flags: no object\"}", "session/stop" to "{}") {
            run(start, rules, use, { v ->
                assertEquals(listOf(Phase.IDLE, "status_400", false, Rules("plain", false)), listOf(v.phase, v.code, v.unknown, v.rules))
                Tap.End
            })
        }
        // (4) an answer for another wave, in another mode, or with another set than the one that was sent: the app and the service do not agree
        for (answer in listOf(ByHand.ruled(fire, "never: Fire", wave = 2), ByHand.ruled(fire, "never: Fire", mode = "auto-wave"), ByHand.ruled(emptyMap(), "plain"), ByHand.ruled(mapOf("--first-wave-no" to "w"), "never: Water"))) {
            rig = script("session/start" to START, "session/rules" to answer) { run(start, rules, mark("--first-wave-no", "f"), use) }
            assertEquals(answer, listOf(Phase.OFF, "other_session"), rig.last.let { listOf(it.phase, it.code) })
        }
    }

    @Test
    fun `the refusal wave_step of Use does not say that the wave changed - nobody knows the wave, so Plan, Auto and Rules ask, and Next wave is open`() {
        // PROTOCOL-NOTES-154, point 4: the service refuses with this code in each state that needs a wave step, also after an ended HP bar of the SAME wave. Only its text says which state
        // it is, and the app reads no text. CHANGED (only Next wave) would make the user say "the next wave" about the same enemy.
        val bar = "The enemy HP bar ended. Read the enemy, then tap Auto or Plan."
        val rig = script(
            "session/start" to START, "plan" to path(), "session/rules" to ByHand.refused("wave_step", bar, line = "never: Fire", open = true), "session/wave" to step(flags = "{\"--first-wave-no\": \"f\"}", line = "never: Fire"),
            "plan" to path("never: Fire"), "session/stop" to "{}",
        ) {
            run(start, plan, rules, mark("--first-wave-no", "f"), use, { v ->
                assertEquals("the text of the service, on a brown bar", listOf(Phase.UNSURE, "wave_step", bar, true, null, false), listOf(v.phase, v.code, v.said, v.look, v.plan, v.unknown))
                assertEquals("the line of the refusal", Rules("never: Fire", true), v.rules)
                assertEquals("Plan, Auto, Next wave and Rules are alive; Plan, Auto and Rules ask first", listOf(true, true, true, true), listOf(Button.PLAN, Button.AUTO, Button.WAVE, Button.RULES).map { v.takes(it) })
                Tap.Plan
            }, { v ->
                assertEquals("the tap only asks: the user looks at the game and says which wave it is", listOf(Phase.ASKING, "Still wave 1? Yes makes a plan", true), listOf(v.phase, v.text, v.look))
                assertEquals("nothing was sent for the question", listOf("session/start", "plan", "session/rules"), service.calls)
                Tap.Yes
            }, { v ->
                assertEquals("after the wave step of the user: a plan, and Rules opens the panel at once", listOf(Phase.READY, true), listOf(v.phase, v.takes(Button.RULES)))
                Tap.End
            })
        }
        assertEquals(listOf<Any?>(fire), rig.sets())
        // the same refusal for the question after a lost answer (the service of the notes never refuses that call: if it ever does, the app does the same)
        val asked = script("session/start" to START, "session/rules" to "!", "session/rules" to ByHand.refused("wave_step", bar, line = null), "session/stop" to "{}") {
            run(start, rules, use, { Tap.Plan }, { v ->
                assertEquals(listOf(Phase.UNSURE, "wave_step", true), listOf(v.phase, v.code, v.unknown))
                Tap.End
            })
        }
        assertEquals(listOf<Any?>(emptyMap<String, String>(), null), asked.sets())
    }

    // ---- auto

    private fun Rig.bar(v: View, noTouch: Boolean = false) = Presenter(clock).bar(v, Form(noTouch = noTouch)).status

    @Test
    fun `rules_check - auto stops at rest with the key Rules alive, Use starts nothing, and only the tap on Auto goes on`() {
        // The REAL answers of the service of order 154 (ByHand.real): the refusal of the plan, and the accepted set. In auto-wave the service keeps the stop that was there, so the
        // answer of the set carries the OLDER stop `rules_check` again (review 153, M2; round 1 of this order had a hand-written `rules_changed` there)
        val had = "{\"--first-wave-no\": \"f\"}" // the wave has a rule, and the HP bar of the enemy ended: the rule is to check
        val rig = script(
            "session/start" to START, "session/wave" to step(mode = "auto-wave", auto = GOES, flags = had, line = "never: Fire"), "plan" to ByHand.real("plan refused rules_check"),
            "session/rules" to ByHand.real("set after rules_check"), "session/wave" to step(mode = "auto-wave", auto = GOES, flags = had, line = "never: Fire"), "plan" to "!", "session/stop" to "{}",
        ) {
            run(start, auto, { v ->
                assertEquals(listOf(Phase.IDLE, "rules_check", ByHand.CHECK, false, Rules("never: Fire", true)), listOf(v.phase, v.code, v.said, v.auto, v.rules))
                assertEquals("the text of the app: it names the key (work order 157)", "W1 \u00B7 strategy? never: Fire | Look at the game. The enemy may have changed. Tap Strategy, then Use, then Auto.", bar(v))
                assertTrue("the key Rules is alive", v.takes(Button.RULES))
                Tap.Rules
            }, { v ->
                assertEquals("the panel has the rule that is to check", fire, v.panel!!.flags())
                for (tap in listOf(Tap.Auto, Tap.Plan, Tap.Yes)) assertFalse("auto never starts from the panel: ${tap.button}", turns.tap(tap))
                Tap.Use(v.panel!!.flags()) // no change: "it is still right"
            }, { v ->
                // The app rests: no step, no plan, no picture follows by itself. The bar has the text of the APP: the older stop of the answer ("Check the rules ... then tap Auto")
                // is not the result of Use, and neither its code nor its text is in the view
                assertEquals(listOf(Phase.IDLE, null, null, "Strategy set. Tap Plan or Auto", false, false, Rules("never: Fire", false)), listOf(v.phase, v.code, v.said, v.text, v.auto, v.look, v.rules))
                assertEquals("W1 \u00B7 never: Fire | Strategy set. Tap Plan or Auto", bar(v))
                assertEquals(listOf(4, 1, 0), counts())
                Tap.Auto
            })
        }
        assertEquals("the tap on Auto makes its own wave step, and the turns follow it", listOf("session/wave", "plan"), rig.service.calls.drop(4).take(2))
        assertEquals(0, rig.plays.size)
        // a refusal `rules_check` that names no line: the rules that the app knows are to check all the same
        val bare = script("session/start" to START, "session/wave" to step(mode = "auto-wave", auto = GOES), "plan" to ByHand.refused("rules_check", ByHand.CHECK, line = null), "session/stop" to "{}") { run(start, auto) }
        assertEquals(listOf(Phase.IDLE, Rules("plain", true)), bare.last.let { listOf(it.phase, it.rules) })
    }

    @Test
    fun `after an accepted set in auto-wave the bar has a text of the app - the older stop of the service is not the result of Use, and only the stop of the set itself is shown`() {
        // Review 153, M2, with the REAL answers of the service of order 154 after three stops of auto-wave. Before, the bar showed the older stop as the result of Use:
        // "No answer of the app fits: play this wave by hand" (false: Enemy read comes back at the next Auto), and "choose the shield rule" after the owner chose it.
        val keep = mapOf("--shield-rule" to "keep_one")
        // (b) the PC cannot name the icon: the usual stop on a stage
        var rig = script(
            "session/start" to START, "session/wave" to step(mode = "auto-wave", auto = GOES), "plan" to ByHand.real("plan refused enemy_rule"), "session/rules" to ByHand.real("set after enemy_rule"), "session/stop" to "{}",
        ) {
            run(start, auto, { v ->
                assertEquals(listOf(Phase.IDLE, "enemy_rule", "unknown"), listOf(v.phase, v.code, v.read?.iconRead))
                assertEquals("W1 \u00B7 plain | Look at the game. The PC cannot name the enemy icon. Read the enemy text. Then tap Enemy read.", bar(v))
                Tap.Rules
            }, mark("--first-wave-no", "f"), use, { v ->
                assertEquals(listOf(Phase.IDLE, null, null, "Strategy set. Tap Plan or Auto", null, false, Rules("never: Fire", false)), listOf(v.phase, v.code, v.said, v.text, v.read, v.look, v.rules))
                for (noTouch in listOf(false, true)) {
                    val bar = bar(v, noTouch)
                    assertEquals((if (noTouch) "NO TOUCH | " else "") + "W1 \u00B7 never: Fire | Strategy set. Tap Plan or Auto", bar)
                    assertFalse("the bar says nothing about the icon and nothing about a wave for the hand: $bar", "by hand" in bar || "icon" in bar || "Enemy read" in bar)
                }
                assertTrue("Plan, Auto, Next wave and Rules are alive", listOf(Button.PLAN, Button.AUTO, Button.WAVE, Button.RULES).all { v.takes(it) })
                Tap.End
            })
        }
        assertEquals(listOf<Any?>(fire), rig.sets())
        // (c) shielded runes and no shield rule; the owner chooses one
        rig = script(
            "session/start" to START, "session/wave" to step(mode = "auto-wave", auto = GOES), "plan" to ByHand.real("plan refused shield_decision"), "session/rules" to ByHand.real("set after shield_decision"), "session/stop" to "{}",
        ) {
            run(start, auto, { v ->
                assertEquals(listOf(Phase.IDLE, "shield_decision", "Shielded runes: choose the shield rule of this wave.", 2), listOf(v.phase, v.code, v.said, v.cells.size))
                Tap.Rules
            }, mark("--shield-rule", "keep_one"), use, { v ->
                assertEquals(listOf(Phase.IDLE, null, null, 0, Rules("shield: keep 1", false)), listOf(v.phase, v.code, v.said, v.cells.size, v.rules))
                assertEquals("W1 \u00B7 shield: keep 1 | Strategy set. Tap Plan or Auto", bar(v))
                Tap.End
            })
        }
        assertEquals(listOf<Any?>(keep), rig.sets())
        // (d) no stop was there (the plan before got no answer): the stop is the one of the set itself, and the bar has the text of the service for it
        rig = script("session/start" to START, "session/wave" to step(mode = "auto-wave", auto = GOES), "plan" to "!", "session/rules" to ByHand.real("set with no stop before"), "session/stop" to "{}") {
            run(start, auto, rules, mark("--first-wave-no", "f"), use, { v ->
                assertEquals(listOf(Phase.IDLE, "rules_changed", "The rules of this wave were set. Tap Auto to go on.", false), listOf(v.phase, v.code, v.said, v.auto))
                assertEquals("W1 \u00B7 never: Fire | The rules of this wave were set. Tap Auto to go on.", bar(v))
                Tap.End
            })
        }
        // preview: no stop in the answer at all
        rig = script("session/start" to START, "session/rules" to ByHand.ruled(fire, "never: Fire"), "session/stop" to "{}") {
            run(start, rules, mark("--first-wave-no", "f"), use, { v ->
                assertEquals("W1 \u00B7 never: Fire | Strategy set. Tap Plan or Auto", bar(v))
                Tap.End
            })
        }
    }

    @Test
    fun `a team label that the settings screen could not show does not end the start - the session part of the list is not used here, and the key Rules is there`() {
        // Review 153, M3 (1): the label of a team is its ID, and the service takes an ID of 48 characters. Before, one such profile file on the PC ended each Start
        val long = ByHand.LIST.replace("{\"value\": \"1-28\", \"label\": \"1-28\"}", "{\"value\": \"${"t".repeat(48)}\", \"label\": \"${"t".repeat(48)}\"}").also { check(it != ByHand.LIST) }
        val rig = script("session/start" to START, "session/stop" to "{}", list = long) {
            run(start, { v ->
                assertEquals("the session started, with the list of the rules", listOf(Phase.IDLE, true, true, Rules("plain", false)), listOf(v.phase, v.listed, v.takes(Button.RULES), v.rules))
                Tap.Rules
            }, { v ->
                assertEquals("the rules of a wave are all there, and the list has no session part", listOf(7, null), listOf(v.panel!!.options.wave.size, v.panel!!.options.session))
                Tap.End
            })
        }
        assertEquals(listOf("health", "options"), rig.service.asked)
    }

    @Test
    fun `the line of the rules follows the last answer of the service - a plan, a result, a wave step and a refusal`() {
        val lines = ArrayList<Pair<Phase, Rules?>>()
        val rig = script(
            "session/start" to START, "plan" to path("a", open = true), "ticket" to TICKET, "confirm" to GO_ON, "result" to WAIT, "result" to same("b"), "plan" to ByHand.refused("no_plan", "No path meets the rules of this wave.", line = "c"),
            "session/wave" to step(wave = 2, line = "plain"), "session/stop" to "{}",
        ) {
            onView = { v -> if (lines.lastOrNull() != v.phase to v.rules) lines += v.phase to v.rules }
            run(start, plan, { v -> Tap.Go(v.plan!!.id) }, { Tap.Wave(WaveStep(next = true)) }, yes)
        }
        assertEquals(
            listOf(
                Phase.OFF to null, Phase.STARTING to null, Phase.IDLE to Rules("plain", false), Phase.PLANNING to Rules("plain", false), Phase.READY to Rules("a", true), Phase.CHECKING to Rules("a", true), Phase.MOVING to Rules("a", true),
                Phase.WATCHING to Rules("a", true), Phase.PLANNING to Rules("b", false), Phase.IDLE to Rules("c", false), Phase.ASKING to Rules("c", false), Phase.STEPPING to Rules("c", false), Phase.IDLE to Rules("plain", false),
                Phase.CLOSED to Rules("plain", false),
            ),
            lines,
        )
        assertEquals(1, rig.plays.size)
    }

    @Test
    fun `a preview plan with rules that are to check - the caution and the combos stay on the bar, and a short text of the app stands for the long sentence of the service`() {
        // Review 153, M1. The REAL first warning of the service of order 154 (`_rules_warning`, fc1bbb7) has 110 characters and the line of the rules: with the longest line, 150.
        // Before, it stood in front of the plan and filled the whole bar: "First live use", the combos and the icon warning were cut away while Go was alive.
        val line = "first 8+ \u00B7 never: 5 colours \u00B7 path 48 +1" // 40 characters, the longest line of the service
        val real = ByHand.longWarning(line) // (since issue #138 it is shorter)
        assertEquals(listOf(40, 150), listOf(line.length, real.length))
        fun warned(open: Boolean) = ByHand.with(TURN[1].answer.replace("\"warnings\": [\"", "\"warnings\": [${if (open) "\"$real\", " else ""}\"first live use (no_entry_sign): a mark of an enemy skill\", \"").also { check(it != TURN[1].answer) }, line, open)
            .replaceFirst("{", "{\"first_live_kind\": \"no_entry_sign\", ")
        val caution = "First live use (no_entry_sign): look at the path before Go"
        val rig = script("session/start" to START, "plan" to warned(open = true), "plan" to warned(open = false), "session/stop" to "{}") {
            run(start, plan, { v ->
                val brief = v.plan!!.brief
                assertEquals(listOf(Phase.READY, Rules(line, true), true, "unknown"), listOf(v.phase, v.rules, v.takes(Button.GO), v.read?.iconRead))
                assertTrue("the caution, the combos, then the short word about the rules: ${v.text}", v.text.startsWith("$caution. $brief. Check it: tap Strategy. "))
                assertFalse("the long sentence of the service is not in the view", "since they were set" in v.text || "the enemy may be another one" in v.text)
                assertTrue("each other warning stays", "first live use (no_entry_sign): a mark of an enemy skill" in v.text && v.text.endsWith("Auto needs Enemy read first"))
                // the bar, as the overlay makes it: one presenter for the views of this plan, so the line has its plan time too
                var now = 0L
                val presenter = Presenter(object : Clock {
                    override fun now() = now
                    override fun sleep(ms: Long) = Unit
                })
                presenter.bar(views.last { it.phase == Phase.PLANNING }, Form(noTouch = false))
                now = 12_340
                for (noTouch in listOf(false, true)) for (enemyRead in listOf(true, false)) { // work order 159: with `no ER` in front too (the service sends no icon warning then: this line has more text than a real one)
                    val bar = presenter.bar(v, Form(noTouch = noTouch, enemyRead = enemyRead)).status
                    assertTrue("$noTouch: ${bar.length} characters: $bar", bar.length <= 170)
                    assertTrue("$noTouch: the head, the caution and the combos: $bar", bar.startsWith((if (noTouch) "NO TOUCH | " else "") + (if (enemyRead) "" else "no ER | ") + "W1 \u00B7 strategy? $line | $caution. $brief. "))
                    assertTrue("$noTouch: the plan time: $bar", bar.endsWith(" | 12.3 s"))
                    // with the longest line the word about the rules is whole; with one of the two switches in front too, its first words are there; with both only its beginning (the head says `strategy?` in each case)
                    assertTrue("$noTouch $enemyRead: the word about the rules: $bar", (if (noTouch && !enemyRead) "$brief. Ch" else if (noTouch || !enemyRead) "Check it: ta" else "Check it: tap Strategy") in bar)
                }
                Tap.Replan(v.plan!!.id)
            }, { v ->
                assertEquals("rules that are not to check: no word about them", listOf(Rules(line, false), false), listOf(v.rules, "Check it" in v.text))
                assertTrue(v.text.startsWith("$caution. ${v.plan!!.brief}. first live use"))
                Tap.End
            })
        }
        assertEquals(0, rig.plays.size)
    }

    @Test
    fun `rules that are to check - only the sentence about them is not shown, and each other warning stays, also the first one`() {
        // Review 153 round 2, L13: the app dropped the FIRST warning and trusted that it is the sentence about the rules
        fun warned(vararg said: String) = path("never: Fire", open = true).replace("\"warnings\": []", "\"warnings\": [${said.joinToString { "\"$it\"" }}]")
        fun text(vararg said: String) = script("session/start" to START, "plan" to warned(*said), "session/stop" to "{}") { run(start, plan) }.last.text.substringAfter("Check it: tap Strategy")
        val low = "after the last move: the team HP is below 35 percent"
        assertEquals("", text(ByHand.warning("never: Fire")))
        assertEquals("a service of before, with longer words", "", text(ByHand.longWarning("never: Fire")))
        assertEquals(". $low", text(ByHand.warning("never: Fire"), low))
        assertEquals(". $low", text(low))
        assertEquals(". $low", text(low, ByHand.warning("never: Fire")))
    }

    @Test
    fun `Use rule - the question has the rule of the icon in the words of the list, and after a lost answer nobody knows which rules count`() {
        val offer = asks().replace("the enemy icon reads `unknown` and", "the enemy icon reads `combo_floor:5` (its rule: --total-combos=5+) and").also { check(it != asks()) }
        val five = "{\"--total-combos\": \"5+\"}"
        val said = "its rule is Combos, whole move: at least 5"
        // the answer comes
        script("session/start" to START, "plan" to offer, "session/wave" to step(flags = five, line = "total 5+"), "session/stop" to "{}") {
            run(start, plan, { Tap.Enemy }, { v ->
                assertEquals("Look at the game. Use rule: I read the enemy text, and $said (the PC reads combo_floor:5)", v.text)
                Tap.Yes
            }, { v ->
                assertEquals(listOf(Phase.IDLE, "Wave 1. Enemy read: $said", Rules("total 5+", false), false), listOf(v.phase, v.text, v.rules, v.unknown))
                Tap.End
            })
        }
        // Review 153, L7: no answer. The service has the rules of before, or this one too: the bar says it, and the next tap on Strategy asks first
        val rig = script("session/start" to START, "plan" to offer, "session/wave" to "!", "session/rules" to ByHand.ruled(mapOf("--total-combos" to "5+"), "total 5+"), "session/stop" to "{}") {
            run(start, plan, { Tap.Enemy }, yes, { v ->
                assertEquals(listOf(Phase.IDLE, "no_connection", true), listOf(v.phase, v.code, v.unknown))
                Tap.Rules
            }, { v ->
                assertEquals("the panel has the rules of the service", listOf(Phase.RULES, mapOf("--total-combos" to "5+"), false), listOf(v.phase, v.panel!!.flags(), v.unknown))
                Tap.End
            })
        }
        assertEquals(listOf<Any?>(null), rig.sets())
        // a lost step that says no other rules changes nothing about them, and a service that refused the step did nothing
        for ((plan2, answer) in listOf(asks() to "!", offer to ByHand.refused("busy", "The PC is still busy."))) script("session/start" to START, "plan" to plan2, "session/wave" to answer, "session/stop" to "{}") {
            run(start, plan, { Tap.Enemy }, yes, { v ->
                assertEquals(answer, listOf(Phase.IDLE, false), listOf(v.phase, v.unknown))
                Tap.End
            })
        }
    }

    @Test
    fun `a plan that is refused with a code that the app does not know - a stop that asks the owner - a rest with the text of the service, nothing is played, and no wave is closed`() {
        // The service gets codes that this app has no word for (`hp_bar_ended` of a later order of the service is one). Such a code is a stop: auto is off, the word about the enemy is
        // gone, the bar has the text of the answer, and the wave is not closed: Plan, Auto, Next wave and Rules wait for the owner.
        // Review 153, L9 (work order 157): two codes say that only a wave step opens the way, and nobody knows which one. Their text says "tap Plan, then Yes": that is true in UNSURE only, where Plan asks.
        // Before, the app rested in IDLE, and each tap on Plan sent the same plan again and got the same refusal.
        val ended = "The HP bar ended. The same enemy: tap Plan, then Yes. A new enemy: tap Next wave."
        for ((code, phase) in mapOf("hp_bar_ended" to Phase.UNSURE, "wave_unsure" to Phase.UNSURE, "a_code_of_next_year" to Phase.IDLE)) {
            val rig = script("session/start" to START, "session/wave" to step(mode = "auto-wave", auto = GOES), "plan" to ByHand.refused(code, ended, line = "plain"), "session/stop" to "{}") {
                if (phase == Phase.UNSURE) {
                    run(start, auto, { v ->
                        assertEquals(code, listOf(phase, code, ended, false, true, null), listOf(v.phase, v.code, v.said, v.auto, v.look, v.plan))
                        assertEquals(code, listOf(true, true, true, true), listOf(Button.PLAN, Button.AUTO, Button.WAVE, Button.RULES).map { v.takes(it) })
                        Tap.Plan
                    }, { v ->
                        assertEquals(code, Phase.ASKING, v.phase)
                        assertEquals(code, "Still wave 1? Yes makes a plan", v.text)
                        Tap.End
                    })
                } else {
                    run(start, auto, { v ->
                        assertEquals(code, listOf(phase, code, ended, false, true, null), listOf(v.phase, v.code, v.said, v.auto, v.look, v.plan))
                        assertEquals(code, listOf(true, true, true, true), listOf(Button.PLAN, Button.AUTO, Button.WAVE, Button.RULES).map { v.takes(it) })
                        Tap.End
                    })
                }
            }
            assertEquals(code, listOf(1, 0), listOf(rig.captures, rig.plays.size))
        }
    }

    @Test
    fun `use count grows with each Use and a late Use refusal shows the service text and the real rules in the panel`() {
        val late = "That Use came late or was for another wave: it changed no rule. Check the rules."
        val withUse: (String) -> Act = { name ->
            when (name) {
                "health" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": ["options", "use_count"]}""")
                "options" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "options": ${ByHand.LIST}}""")
                else -> Act.Answer(404, """{"error": "no such call"}""")
            }
        }
        val rig = script(
            "session/start" to START,
            "session/rules" to ByHand.ruled(fire, "never: Fire"),
            "session/rules" to ByHand.refused("rules_refused", late, line = "never: Fire"),
            "session/wave" to step(wave = 2, mode = "preview", flags = """{"--first-wave-no": "w"}""", line = "never: Water"),
            "session/rules" to ByHand.ruled(mapOf("--first-wave-no" to "w", "--shield-rule" to "keep_one"), "never: Water \u00B7 shield: keep 1", wave = 2),
            "session/stop" to "{}",
            get = withUse,
        ) {
            run(
                start, rules, mark("--first-wave-no", "f"), use,
                rules, mark("--shield-rule", "keep_one"), use,
                { v ->
                    assertEquals(Phase.IDLE, v.phase)
                    assertEquals("rules_refused", v.code)
                    assertEquals(late, v.said)
                    assertEquals("W1 \u00B7 never: Fire | Look at the game. $late", bar(v))
                    Tap.Rules
                },
                { v ->
                    assertEquals("panel shows the real rules after refusal", fire, v.panel!!.flags())
                    Tap.Back
                },
                { _ -> Tap.Wave(WaveStep(next = true)) }, yes,
                rules, mark("--shield-rule", "keep_one"), use,
                end,
            )
        }
        val sent = rig.service.seen.filter { it.call == "session/rules" }.map { it.fields["wave"] to it.fields["use"] }
        assertEquals(listOf(1L to 1L, 1L to 2L, 2L to 3L), sent)
    }

    @Test
    fun `issue 187 - both Never clear and Not in 1st batch marked tells user to tap Strategy, and only Not in 1st batch names the row title`() {
        val base = dev.autospinner.client.net.LongList.of(14)
        val firstChoice = """,{"value":"first","label":"1st only"}"""
        val list = base.replaceFirst(firstChoice, "").also { check(it != base && """"id":"--keep"""" in it) }
        val uncovered = "The enemy icon has a rule that the settings do not have. Read it and set the rule."
        val stops = "Auto does not play an enemy with this icon. Plan each turn, or play by hand."
        val notFirst = dev.autospinner.client.net.LongList.NOT_FIRST
        val bothFlags = mapOf("--keep" to "f", notFirst to "w")
        val bothRefusal = """{"refused": {"code": "enemy_rule", "text": "the enemy icon reads `wood_crest` (its rule: $notFirst=g) and the flags of this wave do not cover it", "cells": [], "again": "look", "phone": "$uncovered"}, ${ByHand.now("keep: 火 · never 1st: 水", open = true)}, "auto": null}"""
        script(
            "session/start" to START,
            "session/rules" to ByHand.ruled(bothFlags, "keep: 火 · never 1st: 水"),
            "session/wave" to step(mode = "auto-wave", flags = """{"--keep": "f", "$notFirst": "w"}""", line = "keep: 火 · never 1st: 水", auto = GOES),
            "plan" to bothRefusal,
            "session/stop" to "{}",
            list = list,
        ) {
            run(
                start, rules, mark("--keep", "f"), mark(notFirst, "w"), use, auto,
                { v ->
                    assertNull(v.read)
                    assertTrue(v.typeConflict)
                    val shown = bar(v)
                    assertFalse(shown, "play this wave by hand" in shown)
                    assertTrue(shown, shown.endsWith(Presenter.MARK_IN))
                    Tap.End
                },
            )
        }

        val onlyFirst = mapOf(notFirst to "w")
        val keepFirstRefusal = """{"refused": {"code": "enemy_rule", "text": "the enemy icon reads `wood_crest` (its rule: --keep=g,first) and the flags of this wave do not cover it", "cells": [], "again": "look", "phone": "$uncovered"}, ${ByHand.now("never 1st: 水", open = true)}, "auto": null}"""
        script(
            "session/start" to START,
            "session/rules" to ByHand.ruled(onlyFirst, "never 1st: 水"),
            "session/wave" to step(mode = "auto-wave", flags = """{"$notFirst": "w"}""", line = "never 1st: 水", auto = GOES),
            "plan" to keepFirstRefusal,
            "session/stop" to "{}",
            list = list,
        ) {
            run(
                start, rules, mark(notFirst, "w"), use, auto,
                { v ->
                    assertNotNull(v.read)
                    Tap.Enemy
                },
                { v ->
                    assertEquals(Phase.ASKING, v.phase)
                    assertTrue(v.text, "Not in 1st batch: \u6728" in v.text)
                    assertFalse(v.text, "--keep=g,first" in v.text)
                    Tap.No
                },
                end,
            )
        }

        // M2: sticky (icon_stops, no rule) keeps the service text with NO Strategy hint
        val stickyRefusal = """{"refused": {"code": "enemy_rule", "text": "the enemy icon reads `sticky` and the flags of this wave do not cover it", "cells": [], "again": "look", "phone": "$stops"}, ${ByHand.now("plain", open = true)}, "auto": null}"""
        script(
            "session/start" to START,
            "session/wave" to step(mode = "auto-wave", line = "plain", auto = GOES),
            "plan" to stickyRefusal,
            "session/stop" to "{}",
            list = list,
        ) {
            run(
                start, auto,
                { v ->
                    assertNull(v.read)
                    assertFalse(v.typeConflict)
                    val shown = bar(v)
                    assertTrue(shown, stops in shown)
                    assertFalse(shown, Presenter.MARK_IN in shown)
                    Tap.End
                },
            )
        }

        // M2: 7+ combos against 5+ (a `one` row, not a rune type) keeps the service text with NO Strategy hint
        val comboFlags = mapOf("--first-combos" to "5+")
        val comboRefusal = """{"refused": {"code": "enemy_rule", "text": "the enemy icon reads `combo_7` (its rule: --first-combos=7+) and the flags of this wave do not cover it", "cells": [], "again": "look", "phone": "$uncovered"}, ${ByHand.now("first 5+", open = true)}, "auto": null}"""
        script(
            "session/start" to START,
            "session/rules" to ByHand.ruled(comboFlags, "first 5+"),
            "session/wave" to step(mode = "auto-wave", flags = """{"--first-combos": "5+"}""", line = "first 5+", auto = GOES),
            "plan" to comboRefusal,
            "session/stop" to "{}",
            list = list,
        ) {
            run(
                start, rules, mark("--first-combos", "5+"), use, auto,
                { v ->
                    assertNull(v.read)
                    assertFalse(v.typeConflict)
                    val shown = bar(v)
                    assertTrue(shown, uncovered in shown)
                    assertFalse(shown, Presenter.MARK_IN in shown)
                    Tap.End
                },
            )
        }
    }

    @Test
    fun `M1 - after a lost Use with use_count, recovery reads then writes back the read set with the next use number`() {
        val withUse: (String) -> Act = { name ->
            when (name) {
                "health" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": ["options", "use_count"]}""")
                "options" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "options": ${ByHand.LIST}}""")
                else -> Act.Answer(404, """{"error": "no such call"}""")
            }
        }
        // Use 1 (fire, use=1), lost Use 2 (plain, use=2), recovery read (returns fire), recovery write (fire, use=3)
        val rig = script(
            "session/start" to START,
            "session/rules" to ByHand.ruled(fire, "never: Fire"),
            "session/rules" to "!",
            "session/rules" to ByHand.ruled(fire, "never: Fire"),
            "session/rules" to ByHand.ruled(fire, "never: Fire"),
            "session/wave" to step(mode = "auto-wave", flags = """{"--first-wave-no": "f"}""", line = "never: Fire", auto = GOES),
            "plan" to asks("never: Fire"),
            "session/stop" to "{}",
            get = withUse,
        ) {
            run(
                start, rules, mark("--first-wave-no", "f"), use,
                rules, mark("--first-wave-no", "f"), use, // clears Fire (lost Use 2)
                { v ->
                    assertEquals(Phase.IDLE, v.phase)
                    assertTrue(v.text, "not known" in v.text)
                    Tap.Auto // recovery: read + write, no wave step or plan yet
                },
                { v ->
                    assertEquals(Phase.IDLE, v.phase)
                    assertEquals("never: Fire", v.rules!!.line)
                    Tap.Auto
                },
                end,
            )
        }
        val calls = rig.service.seen.filter { it.call == "session/rules" }.map { Triple(it.fields["flags"], it.fields["wave"], it.fields["use"]) }
        assertEquals(listOf(
            Triple(fire, 1L, 1L),
            Triple(emptyMap<String, String>(), 1L, 2L),
            Triple(null, null, null),
            Triple(fire, 1L, 3L),
        ), calls)

        // With "no Go" on and a lost recovery write: rules stay NOT known and Plan plays nothing
        val lostWrite = script(
            "session/start" to START,
            "session/rules" to ByHand.ruled(fire, "never: Fire"),
            "session/rules" to "!",
            "session/rules" to ByHand.ruled(fire, "never: Fire"),
            "session/rules" to "!",
            "session/stop" to "{}",
            get = withUse,
        ) {
            run(
                start, rules, { _ -> Tap.NoGo }, mark("--first-wave-no", "f"), use,
                rules, mark("--first-wave-no", "f"), use,
                { v ->
                    assertEquals(Phase.IDLE, v.phase)
                    Tap.Plan // triggers read + lost write
                },
                { v ->
                    assertEquals(Phase.IDLE, v.phase)
                    assertTrue(v.text, "not known" in v.text)
                    Tap.End
                },
            )
        }
        assertEquals(0, lostWrite.plays.size)
        assertEquals(0, lostWrite.captures)

        // Without use_count: recovery is ONLY the read (no follow-up write)
        val old = script(
            "session/start" to START,
            "session/rules" to ByHand.ruled(fire, "never: Fire"),
            "session/rules" to "!",
            "session/rules" to ByHand.ruled(fire, "never: Fire"),
            "session/stop" to "{}",
        ) {
            run(
                start, rules, mark("--first-wave-no", "f"), use,
                rules, mark("--first-wave-no", "f"), use,
                auto,
                { v ->
                    assertEquals(Phase.IDLE, v.phase)
                    assertEquals("never: Fire", v.rules!!.line)
                    Tap.End
                },
            )
        }
        assertEquals(listOf(fire, emptyMap(), null), old.sets())
        assertTrue(old.service.seen.filter { it.call == "session/rules" }.all { "use" !in it.fields && "wave" !in it.fields })
    }

    @Test
    fun `L2 - Stop during the wave step of Use reserves its number so the next Use never reuses it`() {
        val withUse: (String) -> Act = { name ->
            when (name) {
                "health" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": ["options", "use_count"]}""")
                "options" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "options": ${ByHand.LIST}}""")
                else -> Act.Answer(404, """{"error": "no such call"}""")
            }
        }
        lateinit var made: Rig
        made = Rig(get = withUse) { i, r ->
            when {
                r.call == "session/start" -> Act.Answer(200, START)
                r.call == "session/rules" && i == 1 -> Act.Answer(200, ByHand.ruled(fire, "never: Fire")) // Use 1 (wave 1, use=1)
                r.call == "plan" -> Act.Answer(200, ByHand.refused("wave_step", "The wave changed.", line = "never: Fire")) // enters CHANGED (ahead == true)
                r.call == "session/wave" -> Act.Answer(200, step(wave = 2, mode = "preview", line = "plain")).also { assertTrue("Stop counts in STEPPING", made.turns.tap(Tap.Stop)) }
                r.call == "session/rules" -> Act.Answer(200, ByHand.ruled(fire, "never: Fire", wave = 2)) // next Use must be use=3 (use=2 was reserved before Stop)
                else -> Act.Answer(200, "{}")
            }
        }
        made.use { rig ->
            rig.run(
                start,
                rules, mark("--first-wave-no", "f"), use, // use=1
                plan, // wave_step -> CHANGED
                rules, mark("--first-wave-no", "f"), use, // reserves use=2, Stop arrives during wave step, set is NOT sent
                { v ->
                    assertEquals(Phase.IDLE, v.phase)
                    assertEquals(2, v.wave)
                    assertEquals("Stopped", v.text)
                    Tap.Rules
                },
                mark("--first-wave-no", "f"), use, // sends use=3 on wave 2
                end,
            )
            val sent = rig.service.seen.filter { it.call == "session/rules" }.map { it.fields["wave"] to it.fields["use"] }
            assertEquals(listOf(1L to 1L, 2L to 3L), sent)
        }
    }

    private companion object {
        val TURN = recorded("uncertain") // start, plan, ticket, confirm, result (not settled), result (settled), stop
        val START = ByHand.with(TURN[0].answer)
        val TICKET = TURN[2].answer
        val GO_ON = TURN[3].answer
        val WAIT = TURN[4].answer
        val CHANGED = ByHand.with(TURN[5].replace("\"wave\": \"same\"", "\"wave\": \"changed\"").answer)
        val ID = TURN[1].fields.text("plan")
        const val GOES = """{"may_continue": true, "reason": null}"""

        /** The recorded plan: it asks about the enemy icon, which the PC cannot name. */
        fun asks(line: String = "plain") = ByHand.with(TURN[1].answer, line)

        /** The same plan without the question about the enemy. */
        fun path(line: String = "plain", open: Boolean = false) = ByHand.with(TURN[1].answer.replace(Regex("\"warnings\": \\[.*?]"), "\"warnings\": []").also { check(it != TURN[1].answer) }, line, open)

        fun same(line: String) = ByHand.with(TURN[5].answer, line)

        /** The answer of a wave step, in the form of the recorded ones, with the line of the rules. */
        fun step(wave: Int = 1, mode: String = "preview", flags: String = "{}", line: String = "plain", auto: String = "null") =
            """{"wave": $wave, "mode": "$mode", "flags": $flags, "auto": $auto, ${ByHand.now(line)}}"""
    }
}
