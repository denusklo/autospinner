package dev.autospinner.client.session

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.Row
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
 * Work order 171 (issue #164): 2消 for the whole battle or for one turn. The service changes the rules by itself then, so the app takes the SET from each answer (`rules_now.flags`): the panel marks what counts
 * now, Use and "Use rule" bring no old mark back, and the panel for the next wave begins with what stays. The conversations are recorded with the real service (`twos_*` of
 * ../../../../../../record/record_answers.py) and go through the real client, the real state machine and the real bar.
 */
class TwosStayTest {
    @get:Rule val hang: Timeout = Timeout(10, TimeUnit.MINUTES) // for a deadlock only: no test measures the time

    private val errors = java.util.Collections.synchronizedList(ArrayList<String>())
    private val two = "--2-match"
    private val total = "--total-combos" to "5+"
    private val heart = "2\u6D88: \u5FC3"

    /** The calls without a body of this service: the word in `features`, and the list with the key `1 turn`. The list of before (`options`) must not be asked for. */
    private val get = { name: String ->
        when (name) {
            "health" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": ["options", "twos_stay"]}""")
            "options?twos_stay" -> Act.Answer(200, TwosStayTest::class.java.getResourceAsStream("/bridge/options_twos.json")!!.reader().readText())
            else -> Act.Answer(500, "{}").also { errors += "GET $name" }
        }
    }

    private fun play(scene: String, change: (Int, Row) -> Act = { _, row -> Act.Answer(row.status, row.answer) }, vararg user: (View) -> Tap): Rig {
        val rows = recorded(scene)
        return Rig(get = get, act = Rig.follow(rows, errors, change)).use { rig ->
            rig.run(*user)
            assertEquals(emptyList<String>(), errors)
            assertEquals(rows.map { it.call }, rig.service.calls)
            assertEquals("the app says that it knows the two", true, rig.service.seen[0].fields["twos_stay"])
            rig
        }
    }

    private val start = { _: View -> Tap.Start(Settings(enemyRead = false)) }
    private val rules = { v: View -> Tap.Rules.also { assertTrue("Strategy in ${v.phase}: ${v.text}", v.takes(Button.RULES)) } }
    private val go = { v: View -> Tap.Go(v.plan!!.id) }
    private val use = { v: View -> Tap.Use(v.panel!!.flags()) }
    private val yes = { _: View -> Tap.Yes }
    private val next = { _: View -> Tap.Wave(WaveStep(next = true)) }
    private fun mark(id: String, value: String) = { v: View -> Tap.Mark(id, value).also { assertTrue("$id=$value", v.panel!!.takes(id, value)) } }

    /** What the bar says, without the plan time. */
    private fun bar(v: View, form: Form = Form(noTouch = false)) = Presenter(object : Clock {
        override fun now() = 0L
        override fun sleep(ms: Long) = Unit
    }).bar(v, form)

    /** The panel is on the screen with exactly these marks. */
    private fun marks(v: View, flags: Map<String, String>) {
        assertEquals(Phase.RULES, v.phase)
        assertEquals(flags, v.panel!!.flags())
        assertTrue("nothing that the list cannot show", v.panel!!.unlisted.isEmpty())
    }

    @Test
    fun `the whole battle over three waves - Next wave takes the other rule away and says so, 2-match stays and has its mark, and the end of the battle takes it away`() {
        play("twos_battle", user = arrayOf(start, rules, mark(total.first, total.second), mark(two, "h"), use, { v ->
            assertEquals("W1 \u00B7 total 5+ \u00B7 $heart | Strategy set. Tap Plan or Auto", bar(v).status)
            Tap.Plan
        }, go, { v ->
            assertEquals(Phase.CHANGED, v.phase)
            assertEquals("total 5+ \u00B7 $heart", v.rules!!.line)
            next(v)
        }, yes, { v ->
            assertEquals("a rule never goes in silence, also when another one stays", "W2 \u00B7 $heart | New wave. Cleared: total 5+.", bar(v).status)
            Tap.Plan
        }, go, rules, { v ->
            marks(v, mapOf(two to "h")) // the panel for the next wave: what stays has its mark
            assertTrue(v.ahead)
            val panel = bar(v).panel!!
            assertTrue(panel.head, panel.head.startsWith("Strategy for the next wave (3): what stays is marked"))
            assertNull("nothing goes: this wave had only 2-match", panel.note)
            mark(total.first, total.second)(v)
        }, use, { v ->
            assertEquals("W3 \u00B7 total 5+ \u00B7 $heart | Strategy set. Tap Plan or Auto", bar(v).status)
            Tap.Plan
        }, go, { v ->
            assertEquals(listOf(Phase.OVER, null), listOf(v.phase, v.rules)) // nothing counts any more
            next(v)
        }, yes, { v ->
            assertEquals("W4 \u00B7 plain | New battle. Cleared: total 5+ \u00B7 $heart. Tap Strategy to set your spin strategy", bar(v).status)
            Tap.End
        }))
    }

    @Test
    fun `the panel for the next wave - the mark of 2-match is taken away, and the rule goes with it`() {
        val rig = play("twos_off", user = arrayOf(start, rules, mark(two, "h"), use, { Tap.Plan }, go, rules, { v ->
            marks(v, mapOf(two to "h"))
            mark(two, "h")(v)
        }, { v ->
            marks(v, emptyMap()) // the step to the next wave leaves the rule there, so this empty set must be sent too
            use(v)
        }, { v ->
            assertEquals("W2 \u00B7 plain | Strategy set. Tap Plan or Auto", bar(v).status)
            Tap.Plan
        }))
        assertEquals("plain", rig.last.rules!!.line)
    }

    @Test
    fun `Use rule after the turn was used up - the rule of the icon goes beside the one of the battle, and the turn does not come back`() {
        val rig = play("twos_rule", user = arrayOf({ Tap.Start(Settings()) }, rules, mark(two, "w"), use, rules, mark(two, "w"), mark(two, "h"), mark(two, "turn"), use, { Tap.Plan }, go, { v ->
            assertEquals("the whole set of now, with the rule of the icon", listOf(Phase.READY, "2\u6D88: \u6C34", mapOf(two to "w", total)), listOf(v.phase, v.rules!!.line, v.read?.flags))
            Tap.Enemy
        }, yes, { v ->
            assertEquals("total 5+ \u00B7 2\u6D88: \u6C34", v.rules!!.line)
            Tap.Plan
        }))
        assertEquals(mapOf(two to "w", total), rig.service.seen.last { it.call == "session/wave" }.fields["flags"])
    }

    @Test
    fun `one turn above one for the battle - a plan, Re-plan and a refused Go keep it, the played move uses it up, and the panel marks the older one again`() {
        val turn = "2\u6D88: \u6C34\u5FC3 (1 turn)"
        val rig = play("twos_turn", user = arrayOf(start, rules, mark(two, "w"), use, rules, { v ->
            marks(v, mapOf(two to "w"))
            mark(two, "h")(v)
        }, mark(two, "turn"), use, { v ->
            assertEquals("W1 \u00B7 $turn | Strategy set. Tap Plan or Auto", bar(v).status)
            Tap.Plan
        }, { v -> Tap.Replan(v.plan!!.id) }, go, { v ->
            assertEquals("the check refused the Go: nothing was played", listOf(Phase.IDLE, "board_changed", turn), listOf(v.phase, v.code, v.rules!!.line))
            Tap.Plan
        }, go, { v ->
            assertEquals(listOf(Phase.READY, "2\u6D88: \u6C34"), listOf(v.phase, v.rules!!.line)) // after the move: the next path is made without the turn
            val status = bar(v).status
            assertTrue("nothing goes and nothing comes back without a word: $status", status.startsWith("W1 \u00B7 2\u6D88: \u6C34 | First live use (two_match): look at the path before Go. ${v.plan!!.brief}. 2\u6D88 (1 turn) is over: the 2\u6D88 of the battle counts again."))
            Tap.Rules
        }, { v ->
            marks(v, mapOf(two to "w")) // the trap of the app of before: it had the marks of the last Use here, and Use for another rule set the turn again
            Tap.Back
        }))
        assertEquals(1, rig.plays.size)
    }

    @Test
    fun `the last move of the battle uses the turn up - nothing is left to clear, and the next battle names nothing`() {
        play("twos_end", user = arrayOf(start, rules, mark(two, "h"), mark(two, "turn"), use, { Tap.Plan }, go, { v ->
            assertEquals(listOf(Phase.OVER, null), listOf(v.phase, v.rules))
            next(v)
        }, yes, { v ->
            assertEquals("W2 \u00B7 plain | Tap Strategy to set your spin strategy", bar(v).status)
            Tap.End
        }))
    }

    @Test
    fun `a lost answer after the move - the refusal of the second question has the set, so the panel has no old mark`() {
        val rows = recorded("twos_lost")
        val lost = rows.indexOfFirst { it.call == "result" } + 1 // the answer that judged the move
        play("twos_lost", { i, row -> if (i == lost) Act.Die else Act.Answer(row.status, row.answer) }, start, rules, mark(two, "h"), mark(two, "turn"), use, { Tap.Plan }, go, { v ->
            assertEquals("nobody knows yet: the bar has the rules of before", listOf(Phase.UNSURE, "$heart (1 turn)"), listOf(v.phase, v.rules!!.line))
            Tap.Plan
        }, yes, { v ->
            assertEquals(listOf(Phase.UNSURE, "plan_gone", "plain"), listOf(v.phase, v.code, v.rules!!.line))
            Tap.Plan
        }, yes, { v ->
            assertEquals(listOf(Phase.READY, "plain"), listOf(v.phase, v.rules!!.line))
            assertEquals("W1 \u00B7 plain | ${v.plan!!.brief}. 2\u6D88 (1 turn) is over.", bar(v).status)
            Tap.Rules
        }, { v ->
            marks(v, emptyMap())
            Tap.Back
        })
    }

    @Test
    fun `the answer about the last move is lost, and then only refusals come - they bring the set too, so nothing is cleared that was gone already`() {
        val rows = recorded("twos_end_lost")
        val lost = rows.indexOfFirst { it.call == "result" } + 1
        play("twos_end_lost", { i, row -> if (i == lost) Act.Die else Act.Answer(row.status, row.answer) }, start, rules, mark(two, "h"), mark(two, "turn"), use, { Tap.Plan }, go, { Tap.Plan }, yes, { v ->
            assertEquals(listOf(Phase.UNSURE, "plan_gone", "plain"), listOf(v.phase, v.code, v.rules!!.line))
            Tap.Plan
        }, yes, { v ->
            assertEquals(Phase.OVER, v.phase)
            next(v)
        }, yes, { v ->
            assertEquals("W2 \u00B7 plain | Tap Strategy to set your spin strategy", bar(v).status)
            Tap.End
        })
    }

    @Test
    fun `a Go whose refusal is lost - the refusal after it says that the rules are to check, and the bar shows it at once`() {
        play("twos_go_lost", { _, row -> if (row.call == "confirm") Act.Die else Act.Answer(row.status, row.answer) }, start, rules, mark(total.first, total.second), mark(two, "h"), use, { Tap.Plan }, go, { v ->
            assertEquals(Phase.IDLE, v.phase)
            assertTrue(bar(v).status, bar(v).status.startsWith("W1 \u00B7 strategy? total 5+ \u00B7 $heart | "))
            Tap.End
        })
    }

    @Test
    fun `nobody saw if the move was played - the turn stays, and the bar asks directly behind the combos, in front of the word about the rules`() {
        play("twos_unseen", user = arrayOf(start, rules, mark(total.first, total.second), mark(two, "h"), mark(two, "turn"), use, { Tap.Plan }, go, { v ->
            assertEquals(listOf(Phase.UNSURE, "total 5+ \u00B7 $heart (1 turn)"), listOf(v.phase, v.rules!!.line))
            Tap.Plan
        }, yes, { v ->
            assertEquals(Phase.READY, v.phase)
            val text = "First live use (two_match): look at the path before Go. ${v.plan!!.brief}. Was the last move played? 2\u6D88 (1 turn) still counts. Check it: tap Strategy. first live use"
            assertTrue("one full stop between two sentences: ${v.text}", v.text.startsWith(text))
            val status = bar(v, Form(noTouch = false, enemyRead = false)).status
            // review 173P, L2: with these words in front the name of the kind goes, so that the question is whole. Before, the bar cut it behind "played?"
            val whole = text.replace("First live use (two_match): look at the path before Go", "First live use: look before Go").substringBefore(" Check it")
            assertTrue(status, status.startsWith("no ER | W1 \u00B7 strategy? total 5+ \u00B7 $heart (1 turn) | $whole"))
            Tap.Rules
        }, { v ->
            marks(v, mapOf(total, two to "h,turn"))
            Tap.Back
        }))
    }

    @Test
    fun `another battle that the PC did not see begin - the path and the stop of auto name it, and Use with the same marks closes it`() {
        play("twos_other", user = arrayOf(start, rules, mark(two, "h"), use, { Tap.Plan }, { Tap.Stop }, { Tap.Plan }, { v ->
            val status = bar(v).status
            assertTrue(status, status.startsWith("W1 \u00B7 strategy? $heart | Another battle. First live use (two_match): look at the path before Go. ${v.plan!!.brief}. Check 2\u6D88. "))
            Tap.Auto
        }, { v ->
            assertEquals("W1 \u00B7 strategy? $heart | Look at the game. Another battle has begun. Check 2\u6D88 (tap Strategy, then Use), then tap Auto.", bar(v).status)
            Tap.Rules
        }, { v ->
            marks(v, mapOf(two to "h"))
            use(v)
        }, { v ->
            assertEquals("W1 \u00B7 $heart | Strategy set. Tap Plan or Auto", bar(v).status)
            Tap.End
        }))
    }

    @Test
    fun `an answer without the set is no answer of such a service - and a service without the word is asked and told as before`() {
        val rows = recorded("twos_lost")
        val rig = Rig(get = get, act = { i, _ -> Act.Answer(200, rows[i].answer.replace("\"flags\": {}, \"stays\"", "\"stays\"")) }).use { it.run(start) }
        assertEquals(listOf(Phase.OFF, "broken_answer"), listOf(rig.last.phase, rig.last.code))
        assertTrue(rig.last.text, "the whole set of the rules" in rig.last.text)
        val asked = java.util.Collections.synchronizedList(ArrayList<String>())
        val old = Rig(get = { name -> asked += name; dev.autospinner.client.net.ByHand.TODAY(name) }, act = Rig.follow(recorded("rules"), errors)).use { it.run({ Tap.Start(Settings()) }) }
        assertEquals(listOf("health", "options"), asked)
        assertFalse("twos_stay" in old.service.seen[0].fields)
    }
}
