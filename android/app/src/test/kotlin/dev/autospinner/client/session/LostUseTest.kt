package dev.autospinner.client.session

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.FakeService
import dev.autospinner.client.net.HandBoard
import dev.autospinner.client.net.Json
import dev.autospinner.client.net.Settings
import dev.autospinner.client.net.WaveStep
import dev.autospinner.client.net.recorded
import dev.autospinner.client.ui.Form
import dev.autospinner.client.ui.Presenter
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.concurrent.TimeUnit

/**
 * Issue #138: a Use without an answer, with a service that numbers the Uses (`use_count`). The lost request can still come there, also after the app has read the rules. So nothing starts until the service has taken a later Use of
 * the owner, and the app never sends a set by itself: that would be his word about rules that he has perhaps to check.
 *
 * The conversations `use_*` are recorded with the real service (../../../../../../record/record_answers.py): each of them brings the lost request there late, and the recorder asserts what it does: after a later Use, and in another
 * wave, it changes no rule. They have the examples of the reviews of 2026-12-28 (M1, R2-M1, R2-M2, R2-M3, R2-L2, R3-M2). The rig checks in each test that no plan, no ticket and no step into auto leaves the app while a Use has no answer,
 * and that each Use has a new number.
 */
class LostUseTest {
    @get:Rule val hang: Timeout = Timeout(10, TimeUnit.MINUTES) // for a deadlock only: no test measures the time

    private val errors = java.util.Collections.synchronizedList(ArrayList<String>())
    private val never = "--keep"
    private val notFirst = "--first-wave-no"
    private val must = "--first-wave-have"
    private val fire = mapOf(notFirst to "f")
    private val words = "The PC did not answer to Use. Tap Strategy, then Use."

    /** The recorded conversation [scene]. [lost]: more calls whose answer does not come (a row with the status 0 never has one). */
    private fun play(scene: String, lost: Set<Int> = emptySet(), noGo: Boolean = false, vararg user: (View) -> Tap): Rig {
        val rows = recorded(scene)
        return Rig(get = ByHand.USES, noGo = NoGo(noGo, {}, { 0L }), act = Rig.follow(rows, errors) { i, row -> if (i in lost) Act.Die else Act.Answer(row.status, row.answer) }).use { rig ->
            rig.run(*user)
            assertEquals(emptyList<String>(), errors)
            assertEquals(rows.map { it.call }, rig.service.calls)
            rig
        }
    }

    /** A service that numbers the Uses, with answers that are written by hand, in this order. No other call may come. "!" = it dies. */
    private fun script(vararg answers: Pair<String, String>, features: String = "\"options\", \"board\", \"use_count\"", body: Rig.() -> Unit): Rig {
        val get = { name: String -> if (name == "health") Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": [$features]}""") else Act.Answer(200, ByHand.answer()) }
        return Rig(get = get) { i, r ->
            val (call, text) = answers.getOrElse(i) { "nothing" to "!" }
            if (call != r.call) errors += "call $i: ${r.call}, not $call"
            if (text == "!") Act.Die else if (text.startsWith("400")) Act.Answer(400, text.drop(3)) else Act.Answer(200, text)
        }.use {
            it.body()
            assertEquals(emptyList<String>(), errors)
            assertEquals(answers.map { a -> a.first }, it.service.calls)
            it
        }
    }

    private val start = { _: View -> Tap.Start(Settings(enemyRead = false)) }
    private val withRead = { _: View -> Tap.Start(Settings()) }
    private val plan = { _: View -> Tap.Plan }
    private val yes = { _: View -> Tap.Yes }
    private val go = { v: View -> Tap.Go(v.plan!!.id) }
    private val strategy = { v: View -> Tap.Rules.also { assertTrue("Strategy in ${v.phase}: ${v.text}", v.takes(Button.RULES)) } }
    private val use = { v: View -> Tap.Use(v.panel!!.flags()) }
    private fun mark(id: String, value: String) = { v: View -> Tap.Mark(id, value).also { assertTrue("$id=$value in ${v.phase}", v.panel!!.takes(id, value)) } }

    private fun bar(v: View) = Presenter(object : Clock {
        override fun now() = 0L
        override fun sleep(ms: Long) = Unit
    }).bar(v, Form(noTouch = false))

    /** The view directly after a Use without an answer: nobody knows which rules count, and no plan is left. */
    private fun lost(v: View) {
        assertEquals(listOf(Phase.IDLE, "no_connection", words, true, true, null, null), listOf(v.phase, v.code, v.said, v.unknown, v.unanswered, v.plan, v.read))
        assertTrue("the reason stays in the text for the log: ${v.text}", v.text.startsWith("No connection to the PC (session/rules). "))
        assertTrue("Strategy, Plan, Auto and Next wave are alive", listOf(Button.RULES, Button.PLAN, Button.AUTO, Button.WAVE).all { v.takes(it) })
        assertEquals("W${v.wave} \u00B7 not known: tap Strategy | Look at the game. $words", bar(v).status)
    }

    /** After a tap on Plan or Auto: the rules that the PC has are on the bar, they are to check, and nothing was started. */
    private fun asked(v: View, line: String, open: Boolean) {
        assertEquals(listOf(Phase.IDLE, null, words, false, true, null, false), listOf(v.phase, v.code, v.text, v.unknown, v.unanswered, v.plan, v.auto))
        assertEquals(listOf(line, open), listOf(v.rules!!.line, v.rules!!.open))
        assertEquals("W${v.wave} \u00B7 strategy? $line | $words", bar(v).status)
    }

    /** The panel is on the screen with exactly these marks, and it can be sent: nothing stands in it that the list does not have. */
    private fun marks(v: View, flags: Map<String, String>) {
        assertEquals(Phase.RULES, v.phase)
        assertEquals(flags, v.panel!!.flags())
        assertTrue("nothing that the list cannot show", v.panel!!.unlisted.isEmpty())
        assertEquals("Use is alive", Tap.Use::class, bar(v).keys[1].tap!!::class)
    }

    private fun Rig.uses() = service.seen.filter { it.call == "session/rules" }.map { Triple(it.fields["wave"], it.fields["use"], it.fields["flags"]) }
    private val read = Triple(null, null, null) // the question: no set, and so no number

    // ---- the real service: the examples of the review

    @Test
    fun `the real service - a Use without an answer while a rule is to check - Auto and Plan only ask, the rule stays one to check, and only his own next Use opens the way`() {
        // R2-M1: the app wrote the rules back after it had read them. For the service that was the word of the owner: the rule was not to check any more, and the next tap on Auto played with it
        val rig = play("use_lost", user = arrayOf(start, strategy, mark(notFirst, "f"), use, plan, go, { v ->
            assertEquals(listOf(Phase.IDLE, "board_changed", true), listOf(v.phase, v.code, v.rules!!.open))
            Tap.Rules
        }, mark(notFirst, "f"), use, { v ->
            lost(v)
            Tap.Auto
        }, { v ->
            asked(v, "never 1st: \u706B", open = true)
            Tap.Plan
        }, { v ->
            asked(v, "never 1st: \u706B", open = true)
            Tap.Rules
        }, { v ->
            marks(v, fire)
            val bar = bar(v)
            assertEquals("W1 \u00B7 strategy? never 1st: \u706B | Strategy: tap the choices. Then Use", bar.status)
            assertTrue(bar.panel!!.head, bar.panel!!.head.startsWith("Strategy of wave 1 | counts now: strategy? never 1st: \u706B | "))
            use(v) // "they are still right": now it is his word
        }, { v ->
            assertEquals(listOf(Phase.IDLE, false, false, false), listOf(v.phase, v.unknown, v.unanswered, v.rules!!.open))
            assertEquals("W1 \u00B7 never 1st: \u706B | Strategy set. Tap Plan or Auto", bar(v).status)
            Tap.Auto // the lost Use came to the service before this tap, and it was refused: the rule is there
        }))
        assertEquals(listOf(Phase.CHANGED, 1), listOf(rig.last.phase, rig.plays.size))
        assertEquals("three reads, no set but those of his three taps on Use", listOf(Triple(1L, 1L, fire), Triple(1L, 2L, emptyMap<String, String>()), read, read, read, Triple(1L, 3L, fire)), rig.uses())
    }

    @Test
    fun `the real service - the lost Use comes after the app has asked - so the answer was not the last word, nothing has started, and the next question shows the rules of now`() {
        // M1 of the first review: the bar said `never 1st`, and the next tap on Auto played without that rule
        val rig = play("use_late", user = arrayOf(start, strategy, mark(notFirst, "f"), use, strategy, mark(notFirst, "f"), use, { v ->
            lost(v)
            Tap.Auto
        }, { v ->
            asked(v, "never 1st: \u706B", open = false)
            Tap.Auto // the late request has cleared the rule in the meantime
        }, { v ->
            asked(v, "plain", open = false)
            Tap.Rules
        }, { v ->
            marks(v, emptyMap())
            mark(notFirst, "f")(v)
        }, use, { v ->
            assertEquals(listOf(Phase.IDLE, false, "never 1st: \u706B"), listOf(v.phase, v.unanswered, v.rules!!.line))
            Tap.Plan
        }))
        assertEquals(listOf(Phase.READY, "never 1st: \u706B", 1), listOf(rig.last.phase, rig.last.rules!!.line, rig.captures))
    }

    @Test
    fun `the real service - the shield of Dark and Light - Strategy opens with the rules as the PC has them, and Use says them in the order of the list`() {
        // R2-M2: a wave step takes `d,l`, and `session/rules` refuses it: another order than the list has. The app wrote it back as it was read, was refused, and the panel never opened again
        val rig = play("use_shield", user = arrayOf(withRead, plan, { v ->
            assertEquals(mapOf(must to "d,l"), v.read!!.flags)
            Tap.Enemy
        }, yes, strategy, { v ->
            marks(v, mapOf(must to "l,d"))
            Tap.Clear
        }, use, { v ->
            lost(v)
            Tap.Rules
        }, { v ->
            marks(v, mapOf(must to "l,d")) // one tap, and the panel is open
            use(v)
        }, { v ->
            assertEquals(listOf(Phase.IDLE, false, "must: \u5149\u6697"), listOf(v.phase, v.unanswered, v.rules!!.line))
            Tap.Plan
        }))
        assertEquals("the path has the rule of the shield, and nothing asks about the icon", listOf(Phase.READY, null), listOf(rig.last.phase, rig.last.read))
        assertEquals(listOf(Triple(1L, 1L, emptyMap<String, String>()), read, Triple(1L, 2L, mapOf(must to "l,d"))), rig.uses())
    }

    @Test
    fun `the real service - a wave step is asked - Plan, then Yes opens the strategy as the bar says, and with no Go nothing plays before his Use`() {
        // R2-M3: "The same enemy: tap Plan, then Yes." But Plan only read the rules again, and the bar said the same words after each tap
        val rig = play("use_step", noGo = true, user = arrayOf(start, strategy, mark(notFirst, "f"), use, strategy, mark(notFirst, "f"), use, { v ->
            assertTrue(v.unanswered)
            Tap.Plan
        }, { v ->
            assertEquals("no Go | W1 \u00B7 strategy? never 1st: \u706B | $words", bar(v).status)
            Tap.Plan
        }, { v ->
            assertEquals("no Go | W1 \u00B7 strategy? never 1st: \u706B | $words", bar(v).status)
            Tap.Rules
        }, { v ->
            marks(v, fire)
            Tap.Clear
        }, use, { v ->
            assertEquals(listOf(Phase.UNSURE, "wave_step", true), listOf(v.phase, v.code, v.unanswered))
            assertEquals("no Go | W1 \u00B7 strategy? never 1st: \u706B | Look at the game. The HP bar ended. The same enemy: tap Plan, then Yes. A new enemy: tap Next wave.", bar(v).status)
            Tap.Plan
        }, { v ->
            assertEquals(listOf(Phase.ASKING, "Still wave 1? Yes opens the strategy", true), listOf(v.phase, v.text, v.look))
            Tap.Yes
        }, { v ->
            marks(v, fire) // the answer of the step says them: nothing more is asked
            Tap.Clear
        }, use, { v ->
            assertEquals("no Go | W1 \u00B7 plain | Strategy set. Tap Plan or Auto", bar(v).status)
            Tap.Plan
        }))
        assertEquals("one tap on Plan after his Use is one move, and the next path waits", listOf(1, Phase.READY), listOf(rig.plays.size, rig.last.phase))
        assertEquals(listOf(1L, 2L, null, null, null, 3L, 4L), rig.uses().map { it.second })
        assertEquals("one wave step, after his Yes", 1, rig.service.calls.count { it == "session/wave" })
    }

    @Test
    fun `the real service - the battle is over and that answer was lost too - each tap that the bar names leads on, to the strategy of the next battle`() {
        val rows = recorded("use_over")
        val rig = play("use_over", lost = setOf(rows.indexOfLast { it.call == "plan" && it.status == 200 && "battle_over" in it.answer }), user = arrayOf(start, strategy, mark("--total-combos", "5+"), use, plan, go, { v ->
            assertEquals("the answer of the next plan did not come", listOf(Phase.IDLE, "no_connection", false), listOf(v.phase, v.code, v.unanswered))
            Tap.Rules
        }, { Tap.Clear }, use, { v ->
            lost(v)
            Tap.Rules
        }, { v ->
            marks(v, mapOf("--total-combos" to "5+"))
            Tap.Clear
        }, use, { v ->
            assertEquals(listOf(Phase.UNSURE, "wave_step"), listOf(v.phase, v.code))
            assertEquals("W1 \u00B7 strategy? total 5+ | Look at the game. The battle is over. On the board of the next battle: tap Next wave.", bar(v).status)
            Tap.Rules
        }, yes, { v ->
            assertEquals("the service says the end to the step", listOf(Phase.OVER, null), listOf(v.phase, v.rules))
            assertEquals("The battle is over. New battle: tap Strategy or Next wave.", bar(v).status.substringAfter("| "))
            Tap.Rules
        }, { v ->
            assertTrue(v.ahead)
            mark(notFirst, "f")(v)
        }, use, { v ->
            assertEquals(listOf(Phase.IDLE, 2, false, "never 1st: \u706B"), listOf(v.phase, v.wave, v.unanswered, v.rules!!.line))
            Tap.Plan
        }))
        assertEquals(Phase.READY, rig.last.phase)
        assertEquals(listOf(1L to 1L, 1L to 2L, null to null, 1L to 3L, 2L to 4L), rig.uses().map { it.first to it.second })
    }

    @Test
    fun `the real service - the connection broke at a Go - the app says first that nothing was played, else the PC would refuse each Use`() {
        val rows = recorded("use_owed")
        val rig = play("use_owed", lost = setOf(rows.indexOfFirst { it.call == "confirm" }), user = arrayOf(start, strategy, mark(notFirst, "f"), use, plan, go, { v ->
            assertEquals(listOf(Phase.IDLE, "No connection to the PC (confirm)"), listOf(v.phase, v.text))
            Tap.Rules
        }, { Tap.Clear }, use, { v ->
            lost(v)
            Tap.Rules
        }, { v ->
            marks(v, fire)
            Tap.Clear
        }, use, plan))
        assertEquals(listOf(Phase.READY, 0), listOf(rig.last.phase, rig.plays.size))
        assertEquals("the word is said again before the question", listOf("result", "session/rules", "session/rules", "plan"), rig.service.calls.dropLast(1).takeLast(4))
    }

    @Test
    fun `the real service - Next wave after a Use without an answer - the rules of the answer are to check, and only his next Use on the new wave opens the way`() {
        // R3-M2: 2\u6D88 and \u8F49\u5316 of the battle stay after the step, so a lost Use with one of them can count in the next wave. Each of the two comes after the step (the PC refuses it) and before it (it counts there)
        val turned = "--convert" to "start:5"
        val two = "--2-match" to "h"
        fun wave(rule: Pair<String, String>, line: String, stays: Boolean, keep: Boolean = false) = arrayOf<(View) -> Tap>(strategy, mark(rule.first, rule.second), use, { v ->
            lost(v)
            Tap.Wave(WaveStep(next = true))
        }, yes, { v ->
            assertEquals("the step is made, and nobody has said yes to these rules", listOf(Phase.IDLE, false, true, line), listOf(v.phase, v.unknown, v.unanswered, v.rules!!.line))
            assertTrue(bar(v).status, bar(v).status.startsWith("W${v.wave} \u00B7 strategy? $line | $words"))
            Tap.Plan
        }, { v ->
            asked(v, line, open = false)
            Tap.Auto
        }, { v ->
            asked(v, line, open = false)
            Tap.Rules
        }, { v ->
            marks(v, if (stays) mapOf(rule) else emptyMap())
            if (keep) use(v) else Tap.Clear
        }, *(if (keep) emptyArray() else arrayOf(use)))
        val rig = play("use_next", user = arrayOf(start, *wave(two, "plain", false), *wave(two, "2\u6D88: \u5FC3", true), *wave(turned, "plain", false), *wave(turned, "\u8F49\u5316 5", true, keep = true), { v ->
            assertEquals(listOf(Phase.IDLE, 5, false, "\u8F49\u5316 5"), listOf(v.phase, v.wave, v.unanswered, v.rules!!.line))
            Tap.Plan
        }))
        assertEquals(listOf(Phase.READY, 1), listOf(rig.last.phase, rig.captures))
        assertEquals("a new number on the new wave each time", listOf(1L to 1L, 2L to 2L, 2L to 3L, 3L to 4L, 3L to 5L, 4L to 6L, 4L to 7L, 5L to 8L), rig.uses().filter { it.second != null }.map { it.first to it.second })
    }

    @Test
    fun `Next wave keeps the state from each phase - after a refusal that asks for the step, and after the end of the battle`() {
        val set = ByHand.ruled(fire, "never: Fire")
        val asks = ByHand.refused("wave_step", "The enemy is not clear. The same enemy: tap Plan, then Yes. A new enemy: tap Next wave.", line = "never: Fire", open = true)
        val next = ByHand.with("""{"wave": 2, "mode": "preview", "flags": {}, "auto": null}""")
        val plain = ByHand.ruled(emptyMap(), "plain", wave = 2)
        val over = ByHand.refused("battle_over", "The battle is over. On the board of the next battle: tap Next wave.", line = "never: Fire", open = true)
        val first = arrayOf("session/start" to START, "session/rules" to "!", "session/rules" to set, "session/rules" to asks)
        val step = { _: View -> Tap.Wave(WaveStep(next = true)) }
        for ((phase, more, to) in listOf(Triple(Phase.UNSURE, emptyArray<Pair<String, String>>(), emptyArray<(View) -> Tap>()), Triple(Phase.OVER, arrayOf("session/wave" to over), arrayOf<(View) -> Tap>(plan, yes)))) {
            script(*first, *more, "session/wave" to next, "session/rules" to plain, "session/rules" to plain, "session/rules" to plain, "session/stop" to "{}") {
                run(start, strategy, mark(notFirst, "f"), use, strategy, use, *to, { v ->
                    assertEquals(phase, v.phase)
                    step(v)
                }, yes, { v ->
                    assertEquals("$phase", listOf(Phase.IDLE, 2, true), listOf(v.phase, v.wave, v.unanswered))
                    Tap.Plan
                }, { v ->
                    asked(v, "plain", open = false)
                    Tap.Rules
                }, use, { v ->
                    assertEquals("$phase", listOf(Phase.IDLE, false), listOf(v.phase, v.unanswered))
                    Tap.End
                })
            }
        }
    }

    @Test
    fun `the list of rules goes away while a Use has no answer - the session ends and says so, because no key leads to a Use any more`() {
        // R3-M1: the panel cannot open, and the app went on without the rules on the bar: the next tap on Plan played with rules that nobody had said yes to
        val gone = "The PC did not answer to Use, and this app has no list of rules any more. Tap Start."
        val none = FakeService.HEALTH to ByHand.answer()
        val unshown = """{"service": "bridge", "protocol": 1, "features": ["options", "use_count"]}""" to ByHand.answer(ByHand.made(41))
        for ((case, now) in listOf("no list" to none, "a list that this app cannot show" to unshown)) for (lost in listOf(true, false)) {
            var said = unshown.first to ByHand.answer()
            val first = if (lost) arrayOf("!", ByHand.ruled(emptyMap(), "plain")) else emptyArray()
            val rules = ArrayDeque(first.toList() + ByHand.refused("options_changed", ByHand.CHANGED, line = "plain"))
            val rig = Rig(get = { name -> Act.Answer(200, if (name == "health") said.first else said.second) }) { _, r ->
                if (r.call == "session/start") Act.Answer(200, START) else if (r.call == "session/rules") rules.removeFirst().let { if (it == "!") Act.Die else Act.Answer(200, it) } else if (r.call == "plan") Act.Answer(200, PLAN) else Act.Answer(200, "{}")
            }
            rig.use {
                it.run(start, strategy, *(if (lost) arrayOf(mark(notFirst, "f"), use, strategy) else emptyArray()), use, { v ->
                    assertEquals(case, listOf(Phase.IDLE, "options_changed", lost), listOf(v.phase, v.code, v.unanswered))
                    said = now
                    Tap.Rules
                }, { v ->
                    if (!lost) return@run Tap.Plan.also { assertEquals("$case: as before", listOf(Phase.IDLE, false), listOf(v.phase, v.listed)) }
                    assertEquals(case, listOf(Phase.OFF, false, null), listOf(v.phase, v.listed, v.rules))
                    assertEquals(gone, bar(v).status)
                    assertEquals("only Start leads on", listOf("Start"), bar(v).places.filter { key -> key.tap != null }.map { key -> key.label })
                    assertFalse(it.turns.tap(Tap.Plan) || it.turns.tap(Tap.Auto))
                    Tap.Start(Settings(enemyRead = false))
                }, { v ->
                    assertEquals("$case, $lost", listOf(if (lost) Phase.IDLE else Phase.READY, false), listOf(v.phase, v.unanswered))
                    Tap.End
                })
                assertEquals("$case: a plan only where no Use was lost", if (lost) 0 else 1, it.captures)
            }
        }
    }

    @Test
    fun `the real service - two rules that are one row of the panel - after a Use without an answer the panel and the next Use have the set of the panel, not the raw one`() {
        // R2-L2: `flags` says `--first-wave-no=w` and `--keep=g,first`, `rules_now.flags` says `--first-wave-no=w,g`. The list has no key `first` in `Never clear`: with the raw set Wood would stand nowhere, and Use would take it away
        val both = mapOf(notFirst to "w,g")
        val rig = play("use_raw", user = arrayOf(withRead, strategy, mark(notFirst, "w"), use, plan, { v ->
            assertEquals(mapOf(notFirst to "w", never to "g,first"), v.read!!.flags)
            Tap.Enemy
        }, { v ->
            assertTrue("issue #187: the row by its title, and no name of an option: ${v.text}", "its rule is Not in 1st batch: \u6728 (" in v.text && "--" !in v.text)
            Tap.Yes
        }, strategy, { v ->
            marks(v, both)
            Tap.Clear
        }, use, { v ->
            lost(v)
            Tap.Rules
        }, { v ->
            marks(v, both)
            assertTrue(v.panel!!.marked(notFirst, "w") && v.panel!!.marked(notFirst, "g") && !v.panel!!.marked(never, "g"))
            use(v)
        }, { v ->
            assertEquals(listOf(Phase.IDLE, false, "never 1st: \u6C34\u6728"), listOf(v.phase, v.unanswered, v.rules!!.line))
            Tap.Plan
        }))
        assertEquals(listOf(Phase.READY, null), listOf(rig.last.phase, rig.last.read))
        assertEquals(listOf(Triple(1L, 1L, mapOf(notFirst to "w")), Triple(1L, 2L, emptyMap<String, String>()), read, Triple(1L, 3L, both)), rig.uses())
    }

    // ---- what ends the state, and what does not

    @Test
    fun `only a Use that the PC has taken ends it - not a read, a refusal, a busy PC, a request that it did not take, or one more lost answer`() {
        val set = ByHand.ruled(fire, "never: Fire")
        val rig = script(
            "session/start" to START, "session/rules" to "!", // Use 1
            "session/rules" to "!", // Plan: the question is lost too
            "session/rules" to set, "session/rules" to ByHand.refused("busy", "The PC is still busy.", line = null), // Use 2
            "session/rules" to set, // Auto
            "session/rules" to set, "session/rules" to ByHand.refused("rules_refused", ByHand.REFUSED, line = "never: Fire"), // Use 3
            "session/rules" to set, "session/rules" to "400{\"error\": \"flags: no object\"}", // Use 4
            "session/rules" to set, "session/rules" to ByHand.refused("options_changed", ByHand.CHANGED, line = "never: Fire"), // Use 5
            "session/rules" to set, "session/rules" to "!", // Use 6
            "session/rules" to set, "session/rules" to set, // Use 7
            "plan" to PLAN, "session/stop" to "{}",
        ) {
            fun held(v: View, status: String) {
                assertEquals(listOf(Phase.IDLE, true, null, false), listOf(v.phase, v.unanswered, v.plan, v.auto))
                assertEquals(status, bar(v).status)
            }
            run(start, strategy, mark(notFirst, "f"), use, { v ->
                lost(v)
                Tap.Plan
            }, { v ->
                held(v, "W1 \u00B7 not known: tap Strategy | Look at the game. No connection to the PC (session/rules) [no_connection]. Tap Strategy, then Use.")
                strategy(v)
            }, use, { v ->
                held(v, "W1 \u00B7 strategy? never: Fire | Look at the game. The PC is still busy. Tap Strategy, then Use.")
                Tap.Auto
            }, { v ->
                asked(v, "never: Fire", open = false)
                strategy(v)
            }, use, { v ->
                held(v, "W1 \u00B7 strategy? never: Fire | Look at the game. ${ByHand.REFUSED} Tap Strategy, then Use.")
                strategy(v)
            }, use, { v ->
                held(v, "W1 \u00B7 strategy? never: Fire | flags: no object [status_400]. Tap Strategy, then Use.")
                strategy(v)
            }, use, { v ->
                held(v, "W1 \u00B7 strategy? never: Fire | Look at the game. The list of rules on the PC is new. Tap Strategy again.")
                strategy(v)
            }, use, { v ->
                lost(v)
                strategy(v)
            }, use, { v ->
                assertEquals("W1 \u00B7 never: Fire | Strategy set. Tap Plan or Auto", bar(v).status)
                assertFalse(v.unanswered)
                Tap.Plan
            }, { v ->
                assertEquals(Phase.READY, v.phase)
                Tap.End
            })
        }
        assertEquals("each Use has a new number, and no other request has one", (1L..7L).toList(), rig.uses().mapNotNull { it.second })
        assertEquals("one picture, and that is the one of the plan", 1, rig.captures)
    }

    @Test
    fun `while a wave step is asked too, Plan, Auto and Strategy ask the same question - and Yes is a word about the wave, never about the rules`() {
        val set = ByHand.ruled(fire, "never: Fire")
        val rig = script(
            "session/start" to START, "session/rules" to "!", "session/rules" to set, "session/rules" to ByHand.refused("wave_step", "The enemy is not clear. The same enemy: tap Plan, then Yes. A new enemy: tap Next wave.", line = "never: Fire", open = true),
            "session/wave" to ByHand.with("""{"wave": 1, "mode": "preview", "flags": {"$notFirst": "f"}, "auto": null}""", "never: Fire", open = true), "session/rules" to set, "session/rules" to set, "session/stop" to "{}",
        ) {
            run(start, strategy, mark(notFirst, "f"), use, strategy, use, *listOf<Tap>(Tap.Plan, Tap.Auto, Tap.Rules).flatMap { key ->
                listOf<(View) -> Tap>({ v ->
                    assertEquals("$key", listOf(Phase.UNSURE, true), listOf(v.phase, v.unanswered))
                    key
                }, { v ->
                    assertEquals("$key", listOf(Phase.ASKING, "Still wave 1? Yes opens the strategy"), listOf(v.phase, v.text))
                    Tap.No
                })
            }.toTypedArray(), { v ->
                assertEquals("W1 \u00B7 strategy? never: Fire | Look at the game: is it still wave 1? Same enemy: tap Plan or Strategy. New enemy: tap Next wave.", bar(v).status)
                Tap.Plan
            }, yes, { v ->
                marks(v, fire)
                Tap.Back
            }, { v ->
                assertEquals("the wave is known, and the rules are not", listOf(Phase.IDLE, true), listOf(v.phase, v.unanswered))
                assertEquals("W1 \u00B7 strategy? never: Fire | $words", bar(v).status)
                Tap.Plan
            }, { v ->
                asked(v, "never: Fire", open = false)
                Tap.Auto
            }, { v ->
                asked(v, "never: Fire", open = false)
                Tap.End
            })
        }
        assertEquals("one step, for the one Yes", listOf(mapOf("step" to "same", "mode" to "preview")), rig.service.seen.filter { it.call == "session/wave" }.map { it.fields - "session" })
    }

    @Test
    fun `a new session knows nothing of the lost Use, and its first Use has the number 1`() {
        val set = ByHand.ruled(fire, "never: Fire")
        val rig = script("session/start" to START, "session/rules" to "!", "session/start" to START, "session/rules" to set, "plan" to PLAN, "session/stop" to "{}") {
            run(start, strategy, mark(notFirst, "f"), use, { v ->
                lost(v)
                Tap.Start(Settings(enemyRead = false))
            }, { v ->
                assertEquals(listOf(Phase.IDLE, false, false, "plain"), listOf(v.phase, v.unknown, v.unanswered, v.rules!!.line))
                Tap.Rules
            }, mark(notFirst, "f"), use, plan)
        }
        assertEquals(Phase.READY, rig.last.phase)
        assertEquals(listOf(1L, 1L), rig.uses().map { it.second })
    }

    @Test
    fun `each rest says the one way on - after Back, No, Stop and a fold, and after a Stop that came during the question`() {
        val set = ByHand.ruled(fire, "never: Fire")
        val line = "W1 \u00B7 strategy? never: Fire | $words"
        lateinit var made: Rig
        var reads = 0
        made = Rig(get = { name -> if (name == "health") Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": ["options", "use_count"]}""") else Act.Answer(200, ByHand.answer()) }) { _, r ->
            when {
                r.call == "session/start" -> Act.Answer(200, START)
                r.call == "session/rules" && "flags" in r.fields -> Act.Die
                r.call == "session/rules" -> Act.Answer(200, set).also { if (++reads == 2) assertTrue(made.turns.tap(Tap.Stop)) }
                else -> Act.Answer(200, "{}")
            }
        }
        made.use { rig ->
            rig.run(start, strategy, mark(notFirst, "f"), use, strategy, { Tap.Back }, { v ->
                assertEquals("Back", line, bar(v).status)
                Tap.Wave(WaveStep(next = true))
            }, { Tap.No }, { v ->
                assertEquals("No", line, bar(v).status)
                Tap.Wave(WaveStep(next = true))
            }, { v ->
                assertEquals(Phase.ASKING, v.phase)
                Tap.Stop
            }, { v ->
                assertEquals("Stop", "W1 \u00B7 strategy? never: Fire | Stopped. $words", bar(v).status)
                Tap.Fold
            }, { v ->
                assertTrue(v.folded)
                Tap.Unfold
            }, { v ->
                assertEquals("the fold keeps it", listOf(true, "W1 \u00B7 strategy? never: Fire | Stopped. $words"), listOf(v.unanswered, bar(v).status))
                Tap.Plan // the Stop comes while the app asks
            }, { v ->
                assertEquals(listOf(Phase.IDLE, words, true), listOf(v.phase, v.text, v.unanswered))
                Tap.End
            })
            assertEquals("nothing but the questions", listOf("session/start", "session/rules", "session/rules", "session/rules", "session/stop"), rig.service.calls)
            assertEquals(0, rig.captures)
        }
    }

    @Test
    fun `the word about the enemy goes with the lost Use, and the bar has room for both`() {
        script("session/start" to READ_ON, "plan" to ASKS, "session/wave" to STEP, "session/rules" to "!", "session/stop" to "{}") {
            run(withRead, plan, { Tap.Enemy }, yes, { v ->
                assertTrue(v.word)
                Tap.Rules
            }, mark(notFirst, "f"), use, { v ->
                assertEquals(listOf(Phase.IDLE, true, false, true, null), listOf(v.phase, v.unanswered, v.word, v.dropped, v.read))
                assertEquals("W1 \u00B7 not known: tap Strategy | Look at the game. Enemy read is gone: read the enemy again. $words", bar(v).status)
                assertFalse("nobody answers about the enemy beside rules that nobody knows", turns.tap(Tap.Enemy))
                Tap.End
            })
        }
    }

    @Test
    fun `Use of the pane Board asks for the rules and stops, and his runes are kept`() {
        val refused = HandBoard.refused("unknown_rune", HandBoard.UNKNOWN, listOf("3,1"))
        script("session/start" to START, "plan" to refused, "session/rules" to "!", "session/rules" to ByHand.ruled(emptyMap(), "plain"), "session/rules" to ByHand.ruled(emptyMap(), "plain"), "session/stop" to "{}") {
            run(start, plan, strategy, use, { BoardTap.Open }, { v -> BoardTap.Type('h').also { assertTrue(v.pane!!.takes(it)) } }, { v -> BoardTap.Use(v.pane!!.cells) }, { v ->
                asked(v, "plain", open = false)
                BoardTap.Open
            }, { v ->
                assertEquals("the rune of the owner is still there", listOf('h'), v.pane!!.cells.map { it.base })
                BoardTap.Use(v.pane!!.cells)
            }, { v ->
                asked(v, "plain", open = false)
                Tap.End
            })
            assertEquals("one plan, and none with his runes", 1, service.calls.count { it == "plan" })
        }
    }

    @Test
    fun `a service without the word - each request to the letter as before, and the read opens the way`() {
        val rig = script(
            "session/start" to START, "session/rules" to ByHand.ruled(fire, "never: Fire"), "session/rules" to "!", "session/rules" to ByHand.ruled(fire, "never: Fire"), "plan" to PLAN,
            "session/rules" to "!", "session/rules" to ByHand.ruled(emptyMap(), "plain"), "session/rules" to ByHand.ruled(emptyMap(), "plain"), "session/stop" to "{}", features = "\"options\"",
        ) {
            run(start, strategy, mark(notFirst, "f"), use, strategy, mark(notFirst, "f"), use, { v ->
                assertEquals(listOf(Phase.IDLE, true, false, null), listOf(v.phase, v.unknown, v.unanswered, v.said))
                assertEquals("No connection to the PC (session/rules). Strategy: not known. Tap Strategy", v.text)
                Tap.Plan
            }, { v ->
                assertEquals(listOf(Phase.IDLE, "This is the strategy that the PC has. Tap again, or tap Strategy", false, false), listOf(v.phase, v.text, v.unknown, v.unanswered))
                Tap.Plan
            }, { v ->
                assertEquals(Phase.READY, v.phase)
                Tap.Rules
            }, { Tap.Clear }, use, strategy, use)
        }
        val session = TURN[0].fields.text("session")
        val head = """{"session":"$session","options":"${ByHand.VERSION}""""
        assertEquals(
            listOf(
                """{"mode":"preview","stage":"","flags":{},"arena":false,"use_team_ignores":false,"enemy_read":false}""", """$head,"flags":{"--first-wave-no":"f"}}""", """$head,"flags":{}}""", "$head}",
                """{"session":"$session","device":{"awake":true,"game_foreground":true,"display":"1080x2340"}}""", """$head,"flags":{}}""", "$head}", """$head,"flags":{}}""", """{"session":"$session"}""",
            ),
            rig.service.seen.map { Json.write(it.fields) },
        )
    }

    private companion object {
        val TURN = recorded("uncertain") // start, plan, ...: a recorded conversation of a service from before the list, with the line of the rules put in
        val READ_ON = ByHand.with(TURN[0].answer)
        val START = READ_ON.replaceFirst("{", "{\"enemy_read\": false, ")

        /** The recorded plan: it asks about the enemy icon, which the PC cannot name. */
        val ASKS = ByHand.with(TURN[1].answer)

        /** The same plan without that question. */
        val PLAN = ByHand.with(TURN[1].answer.replace(Regex("\"warnings\": \\[.*?]"), "\"warnings\": []").also { check(it != TURN[1].answer) }, "never: Fire")
        val STEP = ByHand.with("""{"wave": 1, "mode": "preview", "flags": {}, "auto": null}""")
    }
}
