package dev.autospinner.client.session

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.Row
import dev.autospinner.client.net.Settings
import dev.autospinner.client.net.WaveStep
import dev.autospinner.client.net.recorded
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
 * Work order 159 (issue #141): the switch Enemy read is OFF. The service asks nothing about the enemy icon, and the app does not judge it either: no question, no key and no word on a stage, and auto
 * plays an icon that the PC can name. The read of the arena and each stop that is not about the icon are as with ON.
 * Through the real client and HTTP with the recorded answers of the real service, as `TurnsTest`: `follow` compares each request with the recorded one. The rig fails a wave step that says a word
 * about the icon which no tap of the user said.
 */
class EnemyReadOffTest {
    @get:Rule val hang: Timeout = Timeout(10, TimeUnit.MINUTES) // for a deadlock only: no test measures the time

    private val errors = java.util.Collections.synchronizedList(ArrayList<String>())
    private val said = "Enemy read is OFF: you set the rules"
    private val start = { _: View -> Tap.Start(Settings(enemyRead = false)) }
    private val plan = { _: View -> Tap.Plan }
    private val go = { v: View -> Tap.Go(v.plan!!.id) }
    private val auto = { _: View -> Tap.Auto }
    private val yes = { _: View -> Tap.Yes }
    private val next = { _: View -> Tap.Wave(WaveStep(next = true)) }

    /** The key Enemy read: the view must have the answer that it asks for. */
    private val enemy = { v: View ->
        assertNotNull("${v.phase} ${v.text}", v.read)
        Tap.Enemy
    }

    /** The recorded conversation [rows] with the taps [user]: every request must be the recorded one, to the last. */
    private fun play(rows: List<Row>, vararg user: (View) -> Tap): Rig = Rig(act = Rig.follow(rows, errors)).use { rig ->
        rig.run(*user)
        assertEquals(emptyList<String>(), errors)
        assertEquals(rows.map { it.call }, rig.service.calls)
        rig
    }

    private fun Rig.steps() = service.seen.filter { it.call == "session/wave" }

    @Test
    fun `OFF on a stage - the first line says it in full one time, and auto plays an icon with a rule and one that the PC cannot name, with no question and no word`() {
        val rig = play(recorded("enemy_off"), start, { v ->
            assertEquals(listOf(Phase.IDLE, "Wave 1. $said", null, false), listOf(v.phase, v.text, v.code, v.look))
            Tap.Plan
        }, { v ->
            assertEquals("the PC reads the icon and its rule, and the bar says only what the plan has", listOf(Phase.READY, "combo_floor:5", v.plan!!.brief), listOf(v.phase, v.plan!!.enemyIcon, v.text))
            Tap.Auto
        }, { v ->
            assertEquals("two turns, then another wave: as with ON", listOf(Phase.CHANGED, 1), listOf(v.phase, v.wave))
            Tap.Wave(WaveStep(next = true))
        }, yes, { v ->
            assertEquals(listOf(Phase.IDLE, "Wave 2"), listOf(v.phase, v.text))
            Tap.Auto
        }, { v ->
            assertEquals("the HP bar ended: nobody knows if it is the same enemy, as with ON", listOf(Phase.UNSURE, "bar_ended", true, false), listOf(v.phase, v.code, v.look, v.auto))
            Tap.Auto
        }, { v ->
            assertEquals(listOf(Phase.ASKING, "Still wave 2? Yes starts auto", null), listOf(v.phase, v.text, v.read))
            Tap.Yes
        }, { v ->
            assertEquals(Phase.CHANGED, v.phase)
            Tap.End
        })
        assertEquals(5, rig.plays.size)
        assertEquals("one time", 1, rig.views.count { said in it.text })
        assertTrue("no key Enemy read, no word that counts and none that is gone", rig.views.all { it.read == null && !it.word && !it.dropped })
        assertEquals("the steps say the mode and nothing about the enemy", List(4) { setOf("session", "step", "mode") }, rig.steps().map { it.fields.keys })
        assertEquals(false, rig.service.seen.first().fields["enemy_read"])
    }

    @Test
    fun `OFF in the arena - the read of the defender is asked as with ON, and after it auto plays an icon that the PC reads as a rule`() {
        val rig = play(recorded("enemy_off_arena"), start, plan, { v ->
            assertEquals(listOf(Phase.IDLE, "read_defender", true, "unlisted"), listOf(v.phase, v.code, v.look, v.read?.defender))
            Tap.Enemy
        }, { v ->
            assertEquals("Look at the game. No rule: I read the enemy text, it has no rule for this wave, and its dialog is closed", v.text)
            Tap.Yes
        }, plan, { v ->
            assertEquals("with ON the bar asks here if the path obeys the rule of the icon", listOf(Phase.READY, "combo_floor:5", v.plan!!.brief, null), listOf(v.phase, v.plan!!.enemyIcon, v.text, v.read))
            Tap.Auto
        }, { v ->
            assertEquals("with ON auto stops before the ticket (`icon_rule`)", Phase.CHANGED, v.phase)
            Tap.Wave(WaveStep(next = true))
        }, yes, plan, { v ->
            assertEquals("the next wave needs its own read", listOf(Phase.IDLE, "read_defender", 2, "unlisted"), listOf(v.phase, v.code, v.wave, v.read?.defender))
            Tap.End
        })
        assertEquals(1, rig.plays.size)
    }

    @Test
    fun `another enemy - two battles that end where the PC does not see it, with the real service - one tap on Auto, one question and no move, and the next tap plays`() {
        // Review 159, M1. Before, the first tap on Auto played in the other battle: with OFF no question about the icon holds it, and `total most` is no rule about the enemy.
        val moves = ArrayList<Int>()
        lateinit var rig: Rig
        val asks = { v: View ->
            assertEquals(listOf(Phase.IDLE, "another_enemy", "Another enemy? New battle or wave: tap Next wave. The same enemy: tap Auto again.", true, false, null, 1), listOf(v.phase, v.code, v.said, v.look, v.auto, v.read, v.wave))
            assertTrue("each way on is alive", listOf(Button.PLAN, Button.AUTO, Button.WAVE).all(v::takes))
            moves += rig.plays.size
            Tap.Auto
        }
        rig = Rig(act = Rig.follow(recorded("another_enemy"), errors))
        rig.use {
            it.run({ _ -> Tap.Start(Settings(flags = mapOf("--total-combos" to "max"), enemyRead = false)) }, plan, { v ->
                assertEquals("way 1: a path in the first battle. He plays the rest of it by hand and stands in the next battle", Phase.READY, v.phase)
                Tap.Auto
            }, asks, { v ->
                assertEquals("way 2: two moves later the HP bar ended, and nobody knows if it is the same enemy", listOf(Phase.UNSURE, "bar_ended", 2), listOf(v.phase, v.code, rig.plays.size))
                Tap.Auto
            }, { v ->
                assertEquals("Still wave 1? Yes starts auto", v.text)
                Tap.Yes
            }, asks, { v ->
                assertEquals(listOf(Phase.CHANGED, 3), listOf(v.phase, rig.plays.size))
                Tap.Wave(WaveStep(next = true))
            }, yes)
        }
        assertEquals(emptyList<String>(), errors)
        assertEquals("no move before the answer", listOf(0, 2), moves)
        assertEquals("one question for each battle", 2, rig.views.count { it.code == "another_enemy" })
        val rule = mapOf("--total-combos" to "max")
        assertEquals("only the tap on Auto after the question names the rules of the wave", listOf(null, rule, null, rule, null), rig.steps().map { it.fields["flags"] })
    }

    @Test
    fun `a new start takes the switch of its own settings - after OFF the arena asks again for the rule of an icon, auto stops there, and the first line is the one of before`() {
        val on = recorded("enemy_text_icon")
        val rig = play(listOf(OFF) + on, start, { _ -> Tap.Start(Settings()) }, { v ->
            assertEquals("Wave 1", v.text)
            Tap.Plan
        }, enemy, yes, plan, { v ->
            assertTrue(v.text, "The enemy icon reads `combo_floor:5`: does the path obey its rule?" in v.text)
            Tap.Auto
        })
        assertEquals(listOf(Phase.IDLE, "enemy_rule"), listOf(rig.last.phase, rig.last.code))
        assertEquals(0, rig.plays.size)
        assertFalse("ON is never said: a service from before the switch would refuse the field", "enemy_read" in rig.service.seen[1].fields)
    }

    @Test
    fun `the stops that are not about the icon are the same views with ON and with OFF`() {
        // Recorded conversations in which nobody says a word about the icon. With OFF only the start differs, in the request and in the answer.
        val replan = { v: View -> Tap.Replan(v.plan!!.id) }
        val scenes = mapOf<String, List<(View) -> Tap>>(
            "preview" to listOf(plan, replan, go), "board_changed" to listOf(plan, go), "too_old" to listOf(plan, go, go), "uncertain" to listOf(plan, go), "full_bar" to listOf(plan, go), "marks" to listOf(plan),
            "no_alternative" to listOf(plan, replan, go),
        )
        val finger = mapOf("uncertain" to Played.Uncertain("x"), "no_alternative" to Played.NotSent("x")) // what the app said of the touch when these two were recorded
        for ((scene, taps) in scenes) {
            val rows = recorded(scene)
            val flags = rows[0].fieldsOf("flags")
            fun views(off: Boolean): List<List<Any?>> {
                val mine = if (off) listOf(rows[0].off()) + rows.drop(1) else rows
                val rig = Rig(act = Rig.follow(mine, errors)).use { rig ->
                    finger[scene]?.let { end -> rig.played = { end } }
                    rig.run({ _ -> Tap.Start(Settings(flags = flags, enemyRead = !off)) }, *taps.toTypedArray())
                    assertEquals(scene, emptyList<String>(), errors)
                    rig
                }
                assertEquals(scene, rows.map { it.call }, rig.service.calls)
                return rig.views.map { v -> listOf(v.phase, v.text.replace(". $said", ""), v.code, v.look, v.wave, v.auto, v.read?.word, v.said, v.dropped, v.cells) }
            }
            assertEquals(scene, views(off = false), views(off = true))
        }
    }

    @Test
    fun `a service from before the switch refuses the start with OFF - no session, and the bar says what to do`() {
        fun first(settings: Settings, status: Int, body: String): View = Rig { i, _ -> if (i == 0) Act.Answer(status, body) else Act.Die }.use { it.run({ _ -> Tap.Start(settings) }).last }
        val old = """{"error": "unknown field: enemy_read"}"""
        val off = first(Settings(enemyRead = false), 400, old)
        assertEquals(listOf(Phase.OFF, "no_enemy_read", "This PC service has no switch Enemy read: switch it ON on the settings screen, or start the new service"), listOf(off.phase, off.code, off.text))
        // each other refusal of the request stays as it is, with OFF and with ON
        for ((settings, body) in listOf(Settings(enemyRead = false) to """{"error": "team: the ID of a team profile"}""", Settings() to old)) {
            val v = first(settings, 400, body)
            assertEquals(listOf(Phase.OFF, "status_400"), listOf(v.phase, v.code))
            assertTrue(v.text, v.text in body)
        }
    }

    @Test
    fun `the service must say OFF back, and nothing for ON - the bar never names a mode that the service does not have`() {
        fun start(enemyRead: Boolean, answer: String): View = Rig { i, _ -> if (i == 0) Act.Answer(200, answer) else Act.Die }.use { it.run({ _ -> Tap.Start(Settings(enemyRead = enemyRead)) }).last }
        val on = recorded("enemy_read")[0].answer
        for ((enemyRead, answer) in listOf(false to on, false to OFF.answer.replace("\"enemy_read\": false", "\"enemy_read\": true"), true to OFF.answer)) {
            val v = start(enemyRead, answer)
            assertEquals("$enemyRead $answer", listOf(Phase.OFF, "broken_answer"), listOf(v.phase, v.code))
            assertTrue(v.text, "Enemy read is ${if (enemyRead) "ON" else "OFF"} in the app and not on the PC" in v.text)
        }
        assertEquals(listOf(Phase.IDLE, "Wave 1. $said"), start(false, OFF.answer).let { listOf(it.phase, it.text) })
        assertEquals(listOf(Phase.IDLE, "Wave 1"), start(true, on).let { listOf(it.phase, it.text) })
        assertNull(start(true, on).read)
    }

    private companion object {
        /** The recorded start of a session with OFF. */
        val OFF = recorded("enemy_off")[0].also { check("\"enemy_read\": false" in it.answer) }

        @Suppress("UNCHECKED_CAST")
        fun Row.fieldsOf(name: String) = request[name] as Map<String, String>

        /** A recorded start as the app sends it with OFF, and its answer as the service gives it then. */
        fun Row.off() = Row(call, request + ("enemy_read" to false), frames, status, answer.replaceFirst("{", "{\"enemy_read\": false, "))
    }
}
