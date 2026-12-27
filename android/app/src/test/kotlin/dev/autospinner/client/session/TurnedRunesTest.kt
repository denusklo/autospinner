package dev.autospinner.client.session

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.Row
import dev.autospinner.client.net.Settings
import dev.autospinner.client.net.WaveStep
import dev.autospinner.client.net.recorded
import dev.autospinner.client.ui.Form
import dev.autospinner.client.ui.Presenter
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.concurrent.TimeUnit

/**
 * Work order 173 (issue #167): the row "First runes turn (\u8F49\u5316)" of the panel, with its number. The conversations are recorded with the real service (`turned_*` of ../../../../../../record/record_answers.py) and go
 * through the real client, the real state machine and the real bar. How long the rule counts is the way of 2\u6D88 ([TwosStayTest]); the keys of the row are in `NumberRowTest`, its marks in `OptionsTest`.
 */
class TurnedRunesTest {
    @get:Rule val hang: Timeout = Timeout(10, TimeUnit.MINUTES) // for a deadlock only: no test measures the time

    private val errors = java.util.Collections.synchronizedList(ArrayList<String>())
    private val two = "--2-match"
    private val convert = "--convert"
    private val total = "--total-combos" to "5+"
    private val sign = "\u8F49\u5316"

    private fun play(scene: String, change: (Int, Row) -> Act = { _, row -> Act.Answer(row.status, row.answer) }, vararg user: (View) -> Tap): Rig {
        val rows = recorded(scene)
        val asked = java.util.Collections.synchronizedList(ArrayList<String>())
        return Rig(get = { name -> asked += name; ByHand.TURNED(name) }, act = Rig.follow(rows, errors, change)).use { rig ->
            rig.run(*user)
            assertEquals(emptyList<String>(), errors)
            assertEquals(rows.map { it.call }, rig.service.calls)
            assertEquals("the app asks for the list with the row, and says in the same words that it has the room", listOf("health", "options?twos_stay&turned_runes"), asked)
            assertEquals(listOf<Any?>(true, true), listOf("twos_stay", "turned_runes").map { rig.service.seen[0].fields[it] })
            rig
        }
    }

    private val start = { _: View -> Tap.Start(Settings(enemyRead = false)) }
    private val rules = { v: View -> Tap.Rules.also { assertTrue("Strategy in ${v.phase}: ${v.text}", v.takes(Button.RULES)) } }
    private val plan = { _: View -> Tap.Plan }
    private val go = { v: View -> Tap.Go(v.plan!!.id) }
    private val use = { v: View -> Tap.Use(v.panel!!.flags()) }
    private val yes = { _: View -> Tap.Yes }
    private val next = { _: View -> Tap.Wave(WaveStep(next = true)) }
    private fun mark(id: String, value: String) = { v: View -> Tap.Mark(id, value).also { assertTrue("$id=$value", v.panel!!.takes(id, value)) } }

    /** The tap on the key for less (-1) or for more (+1). */
    private fun step(by: Int) = { v: View -> Tap.Count(convert, v.panel!!.numbers.getValue(convert) + by).also { assertTrue("${it.number}", v.panel!!.count(convert, it.number) != null) } }

    /** What the bar says, without the plan time. */
    private fun bar(v: View) = Presenter(object : Clock {
        override fun now() = 0L
        override fun sleep(ms: Long) = Unit
    }).bar(v, Form(noTouch = false))

    /** The panel is on the screen with this number in the row, and with exactly these marks. */
    private fun panel(v: View, number: Int, flags: Map<String, String>) {
        assertEquals(Phase.RULES, v.phase)
        assertEquals(listOf(number, flags), listOf(v.panel!!.numbers.getValue(convert), v.panel.flags()))
        assertTrue("nothing that the list cannot show", v.panel.unlisted.isEmpty())
    }

    @Test
    fun `for the whole battle - Next wave leaves it there with its mark, a tap on the number takes the mark away, and the number is still there for the next time`() {
        play("turned_battle", user = arrayOf(start, rules, { v ->
            panel(v, 5, emptyMap()) // off until he marks it
            step(+1)(v)
        }, { v ->
            panel(v, 6, mapOf(convert to "start:6"))
            mark(total.first, total.second)(v)
        }, use, { v ->
            assertEquals("W1 \u00B7 total 5+ \u00B7 $sign 6 | Strategy set. Tap Plan or Auto", bar(v).status)
            Tap.Plan
        }, { v ->
            val status = bar(v).status
            assertTrue("nobody has played it yet, and the bar says so in front of Go: $status", status.startsWith("W1 \u00B7 total 5+ \u00B7 $sign 6 | First live use (turned_runes + 1 more): look at the path before Go. ${v.plan!!.brief}. "))
            go(v)
        }, next, yes, { v ->
            assertEquals("W2 \u00B7 $sign 6 | New wave. Cleared: total 5+.", bar(v).status)
            Tap.Rules
        }, { v ->
            panel(v, 6, mapOf(convert to "start:6"))
            mark(convert, "start:6")(v)
        }, { v ->
            panel(v, 6, emptyMap())
            use(v)
        }, { v ->
            assertEquals("a number without a mark counts nothing", "W2 \u00B7 plain | Strategy set. Tap Plan or Auto", bar(v).status)
            Tap.Rules
        }, { v ->
            panel(v, 6, emptyMap())
            mark(convert, "start:6")(v)
        }, use, plan, { v ->
            assertEquals(listOf(Phase.READY, "$sign 6"), listOf(v.phase, v.rules!!.line))
            Tap.End
        }))
    }

    @Test
    fun `the battle is over - the panel for the next battle still has the number of the rule that ended, without a mark`() {
        // review 173P, L4: the recorded conversation up to the judgement of the move, and that one says here that the battle is over
        val rows = recorded("turned_battle")
        val last = rows.indexOfLast { it.call == "result" }
        val over = rows.take(last) + rows[last].replace("\"battle_over\": false", "\"battle_over\": true") + rows.last()
        Rig(get = ByHand.TURNED, act = Rig.follow(over, errors)).use { rig ->
            rig.run(start, rules, step(+1), mark(total.first, total.second), use, plan, go, { v ->
                assertEquals(listOf(Phase.OVER, null), listOf(v.phase, v.rules))
                rules(v)
            }, { v ->
                assertTrue("the panel is for the next battle", v.ahead)
                panel(v, 6, emptyMap())
                Tap.End
            })
            assertEquals(listOf(emptyList<String>(), over.map { it.call }), listOf(errors, rig.service.calls))
        }
    }

    @Test
    fun `one turn above the number of the battle - a plan, Re-plan and a refused Go keep it, the played move uses it up, and the panel marks the older number again`() {
        val turn = "$sign 5 (1 turn)"
        val rig = play("turned_turn", user = arrayOf(start, rules, step(+1), step(+1), step(+1), use, { v ->
            assertEquals("W1 \u00B7 $sign 8 | Strategy set. Tap Plan or Auto", bar(v).status)
            Tap.Rules
        }, step(-1), step(-1), step(-1), { v ->
            panel(v, 5, mapOf(convert to "start:5"))
            mark(convert, "turn")(v)
        }, use, { v ->
            assertEquals("W1 \u00B7 $turn | Strategy set. Tap Plan or Auto", bar(v).status)
            Tap.Plan
        }, { v -> Tap.Replan(v.plan!!.id) }, go, { v ->
            assertEquals("the check refused the Go: nothing was played", listOf(Phase.IDLE, "board_changed", turn), listOf(v.phase, v.code, v.rules!!.line))
            Tap.Plan
        }, go, { v ->
            assertEquals(listOf(Phase.READY, "$sign 8"), listOf(v.phase, v.rules!!.line))
            val status = bar(v).status
            assertTrue(status, status.startsWith("W1 \u00B7 $sign 8 | First live use (turned_runes + 2 more): look at the path before Go. ${v.plan!!.brief}. $sign (1 turn) is over"))
            Tap.Rules
        }, { v ->
            panel(v, 8, mapOf(convert to "start:8")) // what counts now, not what he set last
            Tap.Back
        }))
        assertEquals(1, rig.plays.size)
    }

    @Test
    fun `both for one turn - one move uses the two up, one line says it, and Use for another rule after it brings none of them back`() {
        val rig = play("turned_both", user = arrayOf(start, rules, mark(two, "h"), mark(two, "turn"), mark(convert, "turn"), { v ->
            panel(v, 5, mapOf(two to "h,turn", convert to "start:5,turn")) // the key `1 turn` of the row marks its number too
            use(v)
        }, { v ->
            assertEquals("W1 \u00B7 2\u6D88: \u5FC3 (1 turn) \u00B7 $sign 5 (1 turn) | Strategy set. Tap Plan or Auto", bar(v).status)
            Tap.Plan
        }, go, { v ->
            assertEquals("W1 \u00B7 plain | ${v.plan!!.brief}. 2\u6D88 and $sign (1 turn) are over.", bar(v).status)
            Tap.Rules
        }, { v ->
            panel(v, 5, emptyMap())
            mark(total.first, total.second)(v)
        }, use, { v ->
            assertEquals("W1 \u00B7 total 5+ | Strategy set. Tap Plan or Auto", bar(v).status)
            Tap.End
        }))
        assertEquals(mapOf(total), rig.service.seen.last { it.call == "session/rules" }.fields["flags"])
    }

    @Test
    fun `a tap on less or more names its number - a late one, one for another row and one outside of the panel change nothing`() {
        val rows = recorded("turned_battle")
        lateinit var rig: Rig
        fun dropped(v: View, vararg numbers: Int) = numbers.forEach { assertFalse("$it in ${v.phase}", rig.turns.tap(Tap.Count(convert, it))) }
        rig = Rig(get = ByHand.TURNED, act = { i, _ -> Act.Answer(200, (if (i == 0) rows.first() else rows.last()).answer) })
        rig.use {
            it.run(start, { v ->
                dropped(v, 4, 6) // at rest
                Tap.Rules
            }, { v ->
                dropped(v, 3, 5, 7, 0, 31, -1)
                for (id in listOf(two, "--beam", "")) assertFalse(id, rig.turns.tap(Tap.Count(id, 6)))
                step(+1)(v)
            }, { v ->
                dropped(v, 6, 8, 4) // 6: the second tap of a double tap whose first one is done. It must not take the mark away
                assertFalse("the key of the number that was there before", rig.turns.tap(Tap.Mark(convert, "start:5")))
                panel(v, 6, mapOf(convert to "start:6"))
                Tap.Clear
            }, { v ->
                panel(v, 6, emptyMap())
                Tap.NoGo // the switch in the head shows the same panel again: a number without a mark stays there (review REL5, L7)
            }, { v ->
                assertTrue(v.go.on)
                panel(v, 6, emptyMap())
                step(-1)(v)
            }, { v ->
                panel(v, 5, mapOf(convert to "start:5"))
                Tap.Back
            }, { v ->
                dropped(v, 4, 6)
                Tap.Rules
            }, { v ->
                panel(v, 5, emptyMap()) // Back sent nothing
                Tap.Back
            })
        }
        assertEquals("nothing of it went to the PC", listOf("session/start", "session/stop"), rig.service.calls)
    }
}
