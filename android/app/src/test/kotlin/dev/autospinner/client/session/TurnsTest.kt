package dev.autospinner.client.session

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.Connections
import dev.autospinner.client.net.Device
import dev.autospinner.client.net.FakeService
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.Limits
import dev.autospinner.client.net.Row
import dev.autospinner.client.net.Settings
import dev.autospinner.client.net.TouchEvent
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
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * The state machine through the real client and HTTP, with the recorded answers of the real service. `follow` compares each request with the recorded one.
 * In the lists of taps, each tap answers one view that waits for the user.
 */
class TurnsTest {
    @get:Rule val hang: Timeout = Timeout(10, TimeUnit.MINUTES) // for a deadlock only: no test measures the time

    private val errors = java.util.Collections.synchronizedList(ArrayList<String>())
    private val three = mapOf("--first-combos" to "3+")

    private fun start(flags: Map<String, String> = three) = { _: View -> Tap.Start(Settings(flags = flags)) }
    private val plan = { _: View -> Tap.Plan }
    private val go = { v: View -> Tap.Go(v.plan!!.id) }
    private val replan = { v: View -> Tap.Replan(v.plan!!.id) }
    private val autoKey = { _: View -> Tap.Auto } // the key of the bar: it says nothing about the enemy
    private val stop = { _: View -> Tap.Stop }
    private val yes = { _: View -> Tap.Yes }
    private val no = { _: View -> Tap.No }
    private fun wave(step: WaveStep) = { _: View -> Tap.Wave(step) }
    private val next = wave(WaveStep(next = true))

    /** The key "Enemy read": the view must have the answer that it asks for. */
    private val enemy = { v: View ->
        assertNotNull("${v.phase} ${v.text}", v.read)
        Tap.Enemy
    }

    /** Into auto on an enemy whose icon the PC cannot name, as the bar does it: Enemy read, the key with the answer (No rule), then Auto. The word of the user is a step of its own. */
    private val auto = arrayOf(enemy, yes, autoKey)

    /** What each wave step said about the enemy icon (`icon_read`), in the order of the steps. */
    private fun Rig.said() = service.seen.filter { it.call == "session/wave" }.map { it.fields["icon_read"] }

    /** The recorded conversation [scene] with the taps [user]: every request must be the recorded one, to the last. */
    private fun play(scene: String, vararg user: (View) -> Tap, set: Rig.() -> Unit = {}): Rig {
        val rows = recorded(scene)
        return Rig(act = Rig.follow(rows, errors)).use { rig ->
            rig.set()
            rig.run(*user)
            assertEquals(emptyList<String>(), errors)
            assertEquals(rows.map { it.call }, rig.service.calls)
            rig
        }
    }

    /** As [play] up to call number [at], which gets another answer or none; then the service forgets the plan and knows only the end of the session. */
    private fun hurt(scene: String, at: Int, act: (Row) -> Act, vararg user: (View) -> Tap, limits: Limits = FakeService.SLOW, dieBeforeBody: Int = -1, set: Rig.() -> Unit = {}): Rig {
        val rows = recorded(scene)
        val good = Rig.follow(rows, errors)
        return Rig(limits, dieBeforeBody) { i, r ->
            when {
                i < at -> good(i, r)
                i == at && dieBeforeBody < 0 -> if (good(i, r) == Act.Die) Act.Die else act(rows[i])
                r.call == "result" -> Act.Answer(200, GONE)
                else -> Act.Answer(200, """{"stopped":true}""")
            }
        }.use { rig ->
            rig.set()
            rig.run(*user)
            assertEquals(emptyList<String>(), errors)
            rig
        }
    }

    private fun index(scene: String, call: String, number: Int = 0) = recorded(scene).withIndex().filter { it.value.call == call }[number].index

    private fun Rig.noTouch() = assertEquals("no touch", 0, plays.size)

    // ---- the two modes

    @Test
    fun `preview - Re-plan, one Go, one move, and the next plan comes by itself`() {
        val rig = play("preview", start(), plan, replan, go)
        assertEquals(listOf(Phase.OFF, Phase.STARTING, Phase.IDLE, Phase.PLANNING, Phase.READY, Phase.PLANNING, Phase.READY, Phase.CHECKING, Phase.MOVING, Phase.WATCHING, Phase.PLANNING, Phase.READY, Phase.CLOSED), rig.phases)
        val ready = rig.views.filter { it.phase == Phase.READY }
        assertEquals(3, ready.map { it.plan!!.id }.toSet().size)
        assertEquals(ready[1].plan!!.events, rig.plays.single().events)
        assertEquals(ready[1].path, ready[1].plan!!.path)
        assertTrue(rig.views.filter { it.phase != Phase.READY }.all { it.path == null })
        assertTrue("a plan is taken out before its first use", rig.views.filter { it.phase in setOf(Phase.CHECKING, Phase.MOVING, Phase.WATCHING) }.all { it.plan == null })
        assertEquals("one connection", setOf(1), rig.service.seen.map { it.connection }.toSet())
        assertEquals("each picture is a new one", rig.captures, rig.service.seen.flatMap { it.frames }.map { it.toList() }.toSet().size)
    }

    @Test
    fun `auto - turn after turn without a Go until the wave changes, then only the next wave`() {
        val rig = play("auto", start(emptyMap()), plan, *auto, { v ->
            assertEquals(Phase.CHANGED, v.phase)
            assertFalse(v.auto || v.look)
            assertTrue("another wave: the word about the enemy is gone, and the bar says so", v.dropped)
            assertTrue(v.text, v.text.startsWith("The wave has changed"))
            Tap.Wave(WaveStep(next = true))
        }, yes, plan)
        assertEquals(2, rig.plays.size)
        val turn = listOf(Phase.PLANNING, Phase.CHECKING, Phase.MOVING, Phase.WATCHING)
        assertEquals(
            listOf(Phase.OFF, Phase.STARTING, Phase.IDLE, Phase.PLANNING, Phase.READY, Phase.ASKING, Phase.STEPPING, Phase.IDLE, Phase.STEPPING) + turn + turn +
                listOf(Phase.CHANGED, Phase.ASKING, Phase.STEPPING, Phase.IDLE, Phase.PLANNING, Phase.READY, Phase.CLOSED), rig.phases,
        )
        assertEquals(listOf("Wave 2?"), rig.views.filter { it.phase == Phase.ASKING }.map { it.text }.drop(1))
        assertEquals("the word, the same word again with Auto, and nothing in the next wave", listOf("unknown", "unknown", null), rig.said())
        assertEquals(2, rig.last.wave)
        assertFalse(rig.last.auto)
    }

    @Test
    fun `auto stops - an HP bar that ended, a bar that cannot be read, a board that did not change`() {
        for ((scene, why) in listOf("auto_bar_ended" to "Look at the game. the wave is unknown: an enemy HP bar ended", "auto_bar_unreadable" to "Look at the game. ", "auto_board_same" to "Auto stopped: the board did not change")) {
            val rig = play(scene, start(emptyMap()), plan, *auto)
            assertEquals(1, rig.plays.size)
            assertEquals(if (scene == "auto_board_same") Phase.IDLE else Phase.UNSURE, rig.last.phase) // since order 138 a bar that ended can also be a new enemy
            assertTrue(rig.last.text, rig.last.text.startsWith(why))
            assertTrue(rig.last.look)
            assertTrue("$scene: the word about the enemy does not count any more", rig.last.dropped)
            assertFalse(rig.last.auto)
        }
    }

    @Test
    fun `auto stops - the service refuses the next plan, and Plan goes back to preview`() {
        val rig = play("auto_text", start(emptyMap()), plan, *auto, { v ->
            assertEquals("auto_stopped", v.code)
            assertTrue("the refusal has the code `auto_stopped` whatever its reason is: the word about the enemy is gone", v.dropped)
            assertTrue(v.text, v.text.contains("below 35 percent"))
            assertEquals("the bar has the short text of the answer, which names the reason", "The HP of the team is low. Auto has stopped.", v.said)
            Tap.Plan // the way out of auto is a wave step too, and the wave is known: no question
        })
        assertEquals("the one question is the one about the enemy, before auto", 1, rig.phases.count { it == Phase.ASKING })
        assertEquals(1, rig.plays.size)
        assertEquals(Phase.READY, rig.last.phase) // and waits for Go again
        assertEquals("the step back to preview does not say the word again, so the plan has the question again", listOf(listOf("unknown", "unknown", null), "unknown"), listOf(rig.said(), rig.last.read?.iconRead))
    }

    @Test
    fun `auto stops - the service refuses the first plan`() {
        val rig = play("auto_refused", start(emptyMap()), autoKey)
        rig.noTouch()
        assertEquals(listOf(Phase.IDLE, "enemy_rule", true), listOf(rig.last.phase, rig.last.code, rig.last.look))
    }

    @Test
    fun `auto needs the word of the service in every answer`() {
        val stops = "\"may_continue\": false"
        val goes = "\"may_continue\": true"
        for ((call, number) in listOf("session/wave" to 1, "plan" to 1)) { // the step and the plan of Auto; the step before it is the word about the enemy
            val changes = listOf<(Row) -> Row>({ it.replace(goes, stops) }, { it.replace(goes, "\"may_continue\": null") }, { it.replace(goes, "\"x\": true") }, { it.replace("\"auto\": {", "\"auto\": null, \"y\": {") })
            for (change in changes) {
                val rig = hurt("auto", index("auto", call, number), { Act.Answer(200, change(it).answer) }, start(emptyMap()), plan, *auto)
                rig.noTouch()
                assertEquals(listOf(call, "session/stop"), rig.service.calls.takeLast(2)) // no plan, no ticket
            }
        }
        for (change in listOf<(Row) -> Row>({ it.replace(goes, stops) }, { it.replace("\"wave\": \"same\"", "\"wave\": \"unknown\"") }, { it.replace("\"sub_wave\": \"same\"", "\"sub_wave\": \"unknown\"") }, { it.replace("\"settled\": true", "\"settled\": false") })) {
            val rig = hurt("auto", index("auto", "result", 1), { Act.Answer(200, change(it).answer) }, start(emptyMap()), plan, *auto)
            assertEquals("no second turn", 1, rig.plays.size)
            assertEquals("and no plan for one", listOf("result", "session/stop"), rig.service.calls.takeLast(2))
            assertTrue(rig.last.phase in setOf(Phase.IDLE, Phase.UNSURE))
        }
    }

    // ---- the answers that are no GO

    @Test
    fun `a refused confirm - the board changed`() {
        val rig = play("board_changed", start(), plan, go)
        rig.noTouch()
        assertEquals(listOf(Phase.IDLE, "board_changed"), listOf(rig.last.phase, rig.last.code))
        assertTrue(rig.last.cells.isNotEmpty())
    }

    @Test
    fun `a refused confirm - another picture can help, and only another Go takes it`() {
        val rig = play("too_old", start(), plan, go, { v ->
            assertEquals(listOf(Phase.READY, "capture_too_old"), listOf(v.phase, v.code))
            Tap.Go(v.plan!!.id)
        })
        assertEquals(1, rig.plays.size)
        assertEquals(2, rig.service.calls.count { it == "ticket" })
    }

    @Test
    fun `auto does not try a second picture when the service does not ask for one`() {
        val rig = hurt("auto", index("auto", "confirm"), { Act.Answer(200, REFUSED) }, start(emptyMap()), plan, *auto)
        rig.noTouch()
        assertEquals(listOf(Phase.IDLE, "capture_too_old"), listOf(rig.last.phase, rig.last.code))
        assertEquals("session/stop", rig.service.calls.last())
        assertEquals(1, rig.service.calls.count { it == "confirm" })
    }

    @Test
    fun `a GO that is not for this plan, this path and this list is no GO`() {
        val other = recorded("preview").filter { it.call == "plan" }[0]
        val at = index("preview", "confirm")
        val good = recorded("preview")[at]
        val f = Regex("\"path\": \\[.*?]").find(other.answer)!!.value
        val t = Regex("\"touch\": \\{.*?}").find(other.answer)!!.value
        val swapped = good.answer.replace(Regex("\"path\": \\[.*?]"), f).replace(Regex("\"touch\": \\{.*?}"), t)
        for ((what, body) in mapOf(
            "another plan ID" to good.replace("\"plan\": \"${good.fields.text("plan")}\"", "\"plan\": \"${other.fields.text("plan")}\"").answer, "another path and its list" to swapped,
            "another time in the list" to good.replace("[8, \"m\"", "[9, \"m\"").answer, "no GO" to good.replace("\"go\": true", "\"go\": false").answer, "a text" to good.replace("\"go\": true", "\"go\": \"true\"").answer,
        )) {
            val rig = hurt("preview", at, { Act.Answer(200, body) }, start(), plan, replan, go)
            rig.noTouch()
            assertEquals(what, listOf(Phase.IDLE, "broken_answer", true), listOf(rig.last.phase, rig.last.code, rig.last.look))
            assertEquals(what, listOf("confirm", "result", "session/stop"), rig.service.calls.takeLast(3))
            assertEquals("not_sent", rig.service.seen[rig.service.seen.size - 2].fields["touch"])
        }
    }

    @Test
    fun `a plan of another wave or another mode is no plan`() {
        for ((old, new) in listOf("\"wave\": 1" to "\"wave\": 2", "\"auto\": null" to "\"auto\": {\"may_continue\": true, \"reason\": null}")) {
            val rig = hurt("preview", index("preview", "plan"), { Act.Answer(200, it.replace(old, new).answer) }, start(), plan)
            assertEquals(listOf(Phase.OFF, "other_session"), listOf(rig.last.phase, rig.last.code))
        }
    }

    @Test
    fun `a session that the service does not know any more`() {
        val rig = Rig(act = Rig.follow(recorded("rejected"), errors)).use { it.run(start(mapOf("--dry" to "")), start(), wave(WaveStep(next = true, flags = mapOf("--dry" to ""))), yes, plan) }
        assertEquals(emptyList<String>(), errors)
        assertEquals(4, rig.service.calls.size) // no session/stop: there is no session
        assertEquals(listOf(Phase.OFF, Phase.IDLE, Phase.IDLE, Phase.OFF), rig.phases.filter { it in setOf(Phase.OFF, Phase.IDLE) }.drop(1))
        assertTrue(rig.last.text, rig.last.text.startsWith("session:"))
    }

    // ---- every fault at every call

    @Test
    @Connections(200)
    fun `whatever breaks at whatever call of a preview turn, there is no touch without the whole GO`() = breakAll("preview", listOf(start(), plan, replan, go), 0..7)

    /** The calls that are not the same as in preview: the word about the enemy, into auto, both turns, the step to the next wave. */
    @Test
    @Connections(200)
    fun `whatever breaks at whatever call of an auto wave, there is no touch without the whole GO`() = breakAll("auto", listOf(start(emptyMap()), plan, *auto, next, yes, plan), listOf(2, 3, 4, 6, 8, 9, 11, 14))

    private fun breakAll(scene: String, user: List<(View) -> Tap>, calls: Iterable<Int>) {
        val rows = recorded(scene)
        val confirms = rows.indices.filter { rows[it].call == "confirm" }
        val damages = mapOf<String, (Row) -> Act>(
            "dies" to { Act.Die }, "dies in the answer" to { Act.DieInAnswer(it.answer) }, "500" to { Act.Answer(500, it.answer) }, "400" to { Act.Answer(400, """{"error":"no"}""") }, "401" to { Act.Answer(401, """{"error":"token"}""") },
            "broken" to { Act.Answer(200, it.answer.dropLast(1)) }, "empty object" to { Act.Answer(200, "{}") }, "refused" to { Act.Answer(200, REFUSED.replace("fresh_frame", "look")) }, "dies before the body" to { Act.Die },
        )
        for (at in calls) for ((what, act) in damages) {
            val rig = hurtOpen(scene, at, act, if (what == "dies before the body") at else -1, user)
            val name = "$scene, call $at ${rows[at].call}: $what"
            assertEquals(name, confirms.count { it < at }, rig.plays.size)
            val end = rig.views.first { it.code != null }
            assertTrue(name, end.phase in setOf(Phase.IDLE, Phase.OFF, Phase.CHANGED, Phase.UNSURE) && end.text.isNotBlank() && !end.auto)
            val sent = rig.service.seen.filter { it.call == "confirm" }.map { it.fields["ticket"] }
            assertEquals("$name: a confirm goes out once", sent.size, sent.toSet().size)
        }
    }

    /** As [hurt], for any call: the taps are those up to this call, and End comes at the first view after them. */
    private fun hurtOpen(scene: String, at: Int, act: (Row) -> Act, dieBeforeBody: Int, user: List<(View) -> Tap>): Rig {
        val rows = recorded(scene)
        val good = Rig.follow(rows, errors)
        return Rig(dieBeforeBody = dieBeforeBody) { i, r -> if (i < at) good(i, r) else if (i == at && dieBeforeBody < 0) act(rows[i]) else Act.Answer(200, if (r.call == "result") GONE else "{}") }.use { rig ->
            var faulted = false
            rig.onView = { if (it.code != null) faulted = true }
            rig.run(*user.take(taps(scene, at)).toTypedArray())
            assertTrue(faulted)
            assertEquals(emptyList<String>(), errors)
            rig
        }
    }

    /** How many taps of the user come before call number [at] ends. */
    private fun taps(scene: String, at: Int) = if (scene == "preview") listOf(1, 2, 3, 4, 4, 4, 4, 4)[at] else listOf(1, 2, 4, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 7, 8)[at]

    @Test
    fun `a time-out at each call`() {
        val rows = recorded("auto")
        for ((at, phase) in mapOf(0 to Phase.OFF, 1 to Phase.IDLE, 2 to Phase.IDLE, 3 to Phase.IDLE, 5 to Phase.IDLE, 6 to Phase.IDLE, 7 to Phase.UNSURE)) {
            // Only the silent call has a short limit (connect + answer = 1 s).
            fun ms(call: String) = if (rows[at].call == call) 100 else 20_000
            val limits = Limits(900, ms("session/start").coerceAtMost(ms("session/wave")), ms("plan"), ms("ticket"), ms("confirm"), ms("result"))
            val rig = hurt("auto", at, { Act.Silence }, *listOf(start(emptyMap()), plan, *auto).take(listOf(1, 2, 4).getOrElse(at) { 5 }).toTypedArray(), limits = limits)
            assertEquals(rows[at].call, listOf(phase, "timeout", true), listOf(rig.last.phase, rig.last.code, rig.last.look))
            assertEquals(rows[at].call, if (at == 7) 1 else 0, rig.plays.size)
        }
    }

    @Test
    fun `a GO that comes after the time-out is not played, and the service hears not_sent`() {
        val rows = recorded("preview")
        val at = index("preview", "confirm")
        val release = CountDownLatch(1)
        val good = Rig.follow(rows, errors)
        Rig(Limits(2_900, 20_000, 20_000, 20_000, 100, 20_000)) { i, r ->
            when {
                i < at -> good(i, r)
                i == at -> Act.Late(rows[at].answer, release)
                r.call == "result" -> Act.Answer(200, NOT_SENT)
                r.call == "plan" -> Act.Answer(200, rows[1].answer)
                else -> Act.Answer(200, "{}")
            }
        }.use { rig ->
            rig.run(start(), plan, replan, go, { v ->
                assertEquals("timeout", v.code)
                release.countDown() // now the GO comes
                rig.service.lateDone.await()
                Tap.Plan
            })
            rig.noTouch()
            assertEquals(listOf("confirm", "result", "plan", "session/stop"), rig.service.calls.takeLast(4))
            assertEquals(Phase.READY, rig.last.phase)
        }
    }

    // ---- the age of the picture

    @Test
    fun `the clock runs from the request of the ticket`() {
        val at = index("preview", "ticket")
        for ((ms, plays) in mapOf(3_000L - 130 - 1 to 1, 3_000L - 130 to 1, 3_000L - 130 + 1 to 0, 60_000L to 0)) {
            val rows = recorded("preview")
            Rig { i, r -> if (i <= at) { Rig.follow(rows, errors)(i, r) } else Act.Answer(200, if (r.call == "result") GONE else rows[i].answer) }.use { rig ->
                val picture = rig.picture
                rig.picture = { i -> if (rig.views.last().phase == Phase.CHECKING) rig.clock.pass(ms); picture(i) }
                rig.run(start(), plan, replan, go)
                assertEquals("$ms", plays, rig.plays.size)
                if (plays == 0) {
                    assertEquals("too_late", rig.last.code)
                    assertFalse("a picture that is too old is not sent", "confirm" in rig.service.calls)
                } else {
                    assertTrue(rig.plays.single().atMs <= rig.plays.single().downBeforeMs)
                }
            }
        }
    }

    @Test
    fun `a slow way back of the GO, and the smaller limit of the service`() {
        val at = index("preview", "confirm")
        val said = recorded("preview")[at].fields.int("touch_within_ms")
        val within = 2_000 // smaller than the time that the ticket leaves: the recorded number depends on the speed of the PC
        // (time in the confirm, time until the overlay says MOVING, plays, limit for the DOWN after the ticket)
        for ((confirmMs, showMs, plays) in listOf(Triple(300L, 0L, 1), Triple(2_870L, 0L, 1), Triple(2_871L, 0L, 0), Triple(0L, within.toLong(), 1), Triple(0L, within + 1L, 0), Triple(2_800L, 71L, 0))) {
            val rows = recorded("preview").mapIndexed { i, row -> if (i == at) row.replace("\"touch_within_ms\": $said", "\"touch_within_ms\": $within") else row }
            lateinit var rig: Rig
            rig = Rig { i, r ->
                if (i == at) rig.clock.pass(confirmMs)
                if (i <= at) Rig.follow(rows, errors)(i, r) else Act.Answer(200, if (r.call == "result") GONE else "{}")
            }
            rig.use {
                rig.onView = { if (it.phase == Phase.MOVING) rig.clock.pass(showMs) }
                rig.run(start(), plan, replan, go)
                assertEquals("$confirmMs $showMs", plays, rig.plays.size)
                assertEquals(if (plays == 1) "sent" else "not_sent", rig.service.seen.first { it.call == "result" }.fields["touch"])
                rig.plays.forEach { assertTrue(it.downBeforeMs <= 1_000_000L + 130 + 3_000) }
            }
        }
        assertEquals(emptyList<String>(), errors)
    }

    @Test
    fun `the finger is told the limit, and a DOWN after it is not sure`() {
        val rig = Rig(act = Rig.follow(recorded("uncertain"), errors)).use { rig ->
            rig.played = { p ->
                rig.clock.pass(p.downBeforeMs - p.atMs + 1)
                Played.Sent(rig.clock.now(), rig.clock.now() + 800)
            }
            rig.run(start(), plan, go)
        }
        assertEquals(emptyList<String>(), errors) // the service heard `uncertain`, without a time
        assertEquals("Look at the game: the touch is not sure", rig.last.text)
    }

    @Test
    fun `a picture with a stamp from outside its capture never leaves the phone`() {
        for (shift in listOf(-1L, -4_000L, 131L)) for (phase in listOf(Phase.PLANNING, Phase.CHECKING)) {
            Rig { i, _ -> Act.Answer(200, recorded("not_sent")[i].answer) }.use { rig ->
                val good = rig.picture
                rig.picture = { i -> good(i).let { if (rig.views.last().phase == phase) Frame(it.bytes, it.takenMs + shift, it.device, it.format) else it } }
                rig.run(*listOf(start(), plan, go).take(if (phase == Phase.PLANNING) 2 else 3).toTypedArray())
                rig.noTouch()
                assertEquals("old_picture", rig.last.code)
                assertFalse((if (phase == Phase.PLANNING) "plan" else "confirm") in rig.service.calls)
            }
        }
    }

    @Test
    fun `a picture without a format never leaves the phone`() {
        for (phase in listOf(Phase.PLANNING, Phase.CHECKING, Phase.WATCHING)) {
            Rig { i, r -> Act.Answer(200, if (r.call == "result") GONE else recorded("not_sent")[i].answer) }.use { rig ->
                val good = rig.picture
                rig.picture = { i -> good(i).let { if (rig.views.last().phase == phase) Frame(it.bytes, it.takenMs, it.device, null) else it } }
                rig.run(*listOf(start(), plan, go).take(if (phase == Phase.PLANNING) 2 else 3).toTypedArray())
                assertEquals(listOf(if (phase == Phase.WATCHING) Phase.UNSURE else Phase.IDLE, "no_format"), listOf(rig.last.phase, rig.last.code))
                assertEquals(if (phase == Phase.WATCHING) 1 else 0, rig.plays.size)
                assertTrue(rig.service.seen.flatMap { it.heads }.all { it["format"] == "recorder" })
                assertFalse(mapOf(Phase.PLANNING to "plan", Phase.CHECKING to "confirm", Phase.WATCHING to "sent")[phase]!! in rig.service.seen.map { it.fields["touch"] ?: it.call })
            }
        }
        // the read step of the arena: nothing was sent, so the session and the number of the wave stay
        val rig = script("session/start" to START, "plan" to PLAN, "session/stop" to "{}") {
            val good = picture
            picture = { i -> good(i).let { if (i == 1) Frame(it.bytes, it.takenMs, it.device, null) else it } }
            run(start(), wave(WaveStep(next = true, defender = "unlisted")), yes, { v ->
                assertEquals(listOf(Phase.IDLE, "no_format", 1), listOf(v.phase, v.code, v.wave))
                Tap.Plan
            })
        }
        assertEquals(Phase.READY, rig.last.phase)
    }

    @Test
    fun `a phone that does not show the game sends no picture`() {
        for (bad in listOf(Device(false, true, "1080x2340"), Device(true, false, "1080x2340"), Device(true, true, "1080x2220"))) for (phase in listOf(Phase.PLANNING, Phase.CHECKING, Phase.WATCHING)) {
            Rig { i, _ -> Act.Answer(200, recorded("not_sent")[i].answer) }.use { rig ->
                val good = rig.phone
                rig.onView = { rig.phone = if (it.phase == phase) bad else good }
                rig.run(*listOf(start(), plan, go).take(if (phase == Phase.PLANNING) 2 else 3).toTypedArray())
                assertEquals(listOf(if (phase == Phase.WATCHING) Phase.UNSURE else Phase.IDLE, "phone_state"), listOf(rig.last.phase, rig.last.code))
                assertEquals(if (phase == Phase.WATCHING) 1 else 0, rig.plays.size)
                assertFalse(mapOf(Phase.PLANNING to "plan", Phase.CHECKING to "confirm", Phase.WATCHING to "result")[phase]!! in rig.service.calls)
            }
        }
    }

    // ---- the finger

    @Test
    fun `not_sent - no event was injected`() {
        val rig = play("not_sent", start(), plan, go) { played = { Played.NotSent("the helper is gone") } }
        assertEquals(listOf(Phase.IDLE, "the helper is gone"), listOf(rig.last.phase, rig.last.text))
    }

    @Test
    fun `uncertain - also after a fault of the player, and it never plays again`() {
        for (fault in listOf<(Rig.Play) -> Played>({ Played.Uncertain("x") }, { throw IllegalStateException("x") }, { throw NoClassDefFoundError("x") }, { Played.Sent(it.atMs, it.atMs - 1) }, { Played.Sent(it.atMs - 5_000, it.atMs) })) {
            val rig = play("uncertain", start(), plan, go) { played = fault }
            assertEquals(1, rig.plays.size)
            assertEquals(listOf(Phase.IDLE, true), listOf(rig.last.phase, rig.last.look)) // no next plan by itself
        }
    }

    // ---- Stop, End and taps at the wrong time

    @Test
    fun `Stop in each busy phase`() {
        for ((phase, plays) in mapOf(Phase.PLANNING to 0, Phase.CHECKING to 0, Phase.MOVING to 0, Phase.WATCHING to 1)) {
            val rows = recorded("auto")
            Rig { i, r -> if (i < rows.size && rows[i].call == r.call) Act.Answer(200, rows[i].answer) else Act.Answer(200, if (r.call == "result") NOT_SENT else "{}") }.use { rig ->
                var auto = false
                rig.onView = {
                    auto = auto || it.auto
                    if (auto && it.phase == phase) assertTrue(rig.turns.tap(Tap.Stop))
                }
                rig.run(start(emptyMap()), plan, *this.auto)
                assertEquals("$phase", plays, rig.plays.size)
                assertEquals("$phase", listOf(Phase.IDLE, "Stopped", false), listOf(rig.last.phase, rig.last.text, rig.last.auto))
                assertTrue("$phase: Stop takes the word about the enemy away (work order 137, decision 7)", rig.last.dropped)
                if (phase == Phase.MOVING) assertEquals("not_sent", rig.service.seen.single { it.call == "result" }.fields["touch"])
            }
        }
    }

    @Test
    fun `Stop while the finger moves waits for the UP and the judgement, then no next turn`() {
        val rows = recorded("auto")
        Rig(act = Rig.follow(rows, errors)).use { rig ->
            val good = rig.played
            rig.played = { rig.turns.tap(Tap.Stop); good(it) }
            rig.onView = { if (it.text == "Stopped") rig.service.close() }
            rig.run(start(emptyMap()), plan, *auto)
            assertEquals(1, rig.plays.size)
            assertEquals(emptyList<String>(), errors)
            assertEquals(rows.take(9).map { it.call }, rig.service.calls)
            assertEquals("Stopped", rig.last.text)
        }
    }

    @Test
    fun `Stop cuts a plan and a confirm that wait`() {
        for ((call, plays) in mapOf("plan" to 0, "confirm" to 0)) {
            lateinit var rig: Rig
            rig = Rig { i, r ->
                if (r.call == call) {
                    rig.turns.tap(Tap.Stop)
                    Act.Silence
                } else Act.Answer(200, if (r.call == "result") GONE else if (r.call == "session/stop") "{}" else recorded("not_sent")[i].answer)
            }
            rig.use {
                rig.run(*listOf(start(), plan, go).take(if (call == "plan") 2 else 3).toTypedArray())
                assertEquals(plays, rig.plays.size)
                assertEquals("Stopped", rig.last.text)
                if (call == "confirm") assertEquals("not_sent", rig.service.seen.single { it.call == "result" }.fields["touch"])
            }
        }
    }

    @Test
    fun `End in every phase closes the session and touches nothing more`() {
        for (phase in listOf(Phase.STARTING, Phase.PLANNING, Phase.READY, Phase.CHECKING, Phase.MOVING, Phase.WATCHING, Phase.CHANGED, Phase.ASKING, Phase.STEPPING)) {
            val rows = recorded("auto")
            Rig { i, r -> if (i < rows.size && rows[i].call == r.call) Act.Answer(200, rows[i].answer) else Act.Answer(200, if (r.call == "result") GONE else "{}") }.use { rig ->
                var ended = false
                rig.onView = { if (it.phase == phase && !ended) ended = rig.turns.tap(Tap.End) }
                val user = listOf(start(emptyMap()), plan, *auto, next, yes)
                // the first view of each phase: ASKING is the question about the enemy, STEPPING its step
                rig.run(*user.take(mapOf(Phase.STARTING to 1, Phase.PLANNING to 2, Phase.READY to 3, Phase.ASKING to 3, Phase.STEPPING to 4, Phase.CHANGED to 6)[phase] ?: 5).toTypedArray())
                assertTrue("$phase", ended)
                val plays = mapOf(Phase.WATCHING to 1, Phase.CHANGED to 2)
                assertEquals("$phase", plays[phase] ?: 0, rig.plays.size)
                assertEquals("$phase", if (phase == Phase.STARTING) null else "session/stop", rig.service.calls.lastOrNull()) // End came before the start went out
            }
        }
    }

    @Test
    fun `the taps that count in each phase`() {
        val busy = setOf(Button.STOP, Button.END)
        val table = mapOf(
            Phase.OFF to setOf(Button.START, Button.FOLD, Button.END), Phase.IDLE to setOf(Button.START, Button.PLAN, Button.AUTO, Button.WAVE, Button.ENEMY, Button.FOLD, Button.RULES, Button.END),
            Phase.CHANGED to setOf(Button.START, Button.WAVE, Button.FOLD, Button.RULES, Button.END), Phase.UNSURE to setOf(Button.START, Button.PLAN, Button.AUTO, Button.WAVE, Button.FOLD, Button.RULES, Button.END),
            Phase.OVER to setOf(Button.START, Button.WAVE, Button.FOLD, Button.RULES, Button.END), // work order 157: the battle is over. No key that plans or plays: no Plan, no Go, no Re-plan, no Auto, no Enemy read
            Phase.READY to setOf(Button.GO, Button.REPLAN, Button.AUTO, Button.WAVE, Button.ENEMY, Button.STOP, Button.RULES, Button.END), Phase.ASKING to setOf(Button.YES, Button.NO, Button.STOP, Button.END), Phase.CLOSED to emptySet(),
            Phase.STARTING to busy, Phase.PLANNING to busy, Phase.CHECKING to busy, Phase.MOVING to busy, Phase.WATCHING to busy, Phase.STEPPING to busy,
            // work order 153: the panel of the rules has its own taps and no other one (no Stop, no Fold, no Auto, no Plan), and the call of `session/rules` is a busy phase. NO_GO: the switch in its head (work order 172)
            Phase.RULES to setOf(Button.MARK, Button.USE, Button.CLEAR, Button.BACK, Button.NO_GO, Button.END), Phase.SENDING to busy,
            // work order 162: the pane "Board" has its own taps too. The key that opens it is in no list: it counts by the view (`BoardTurnsTest`)
            Phase.BOARD to setOf(Button.CELL, Button.TYPE, Button.HOLD, Button.REMOVE, Button.USE_RUNES, Button.CLEAR, Button.BACK, Button.END),
        )
        assertEquals(Phase.entries.toSet(), table.keys)
        assertEquals(table, Phase.entries.associateWith { it.buttons })
        // Review 137, M1: ONE tap more counts, by the view: Stop at rest (IDLE) while the user has a "no rule". In each other phase the word changes nothing, and without it nothing changes at rest
        // Work order 153: Rules counts by the view too. The view takes it only in a session whose service gave its list of options. Work order 157: it is in the list of each phase of a session at rest
        assertEquals(setOf(Phase.IDLE, Phase.READY, Phase.UNSURE, Phase.CHANGED, Phase.OVER), Phase.entries.filter { Button.RULES in it.buttons }.toSet())
        for (phase in Phase.entries) for (word in listOf(false, true)) for (listed in listOf(false, true)) {
            val view = View(phase, "x", null, emptyList(), false, 1, false, null, word = word, listed = listed)
            val taken = Button.entries.filter { view.takes(it) }.toSet()
            val counts = (if (phase == Phase.IDLE && word) table.getValue(phase) + Button.STOP else table.getValue(phase)) - if (listed) emptySet() else setOf(Button.RULES)
            assertEquals("$phase, a word: $word, a list: $listed", counts, taken)
            // Work order 150: a folded bar takes the tap on its handle and the end of the overlay, and nothing else, whatever the phase and the word are. Unfold counts only then
            assertFalse("$phase: no handle, no Unfold", view.takes(Button.UNFOLD))
            val folded = View(phase, "x", null, emptyList(), false, 1, false, null, word = word, folded = true, listed = listed)
            assertEquals("$phase folded, a word: $word", setOf(Button.UNFOLD, Button.END), Button.entries.filter { folded.takes(it) }.toSet())
        }
        // Fold counts where the app rests without a path and without a question, and in no busy phase: auto and a move are never folded
        assertEquals(setOf(Phase.OFF, Phase.IDLE, Phase.UNSURE, Phase.CHANGED, Phase.OVER), Phase.entries.filter { Button.FOLD in it.buttons }.toSet())
    }

    @Test
    fun `a tap at the wrong time is dropped and changes nothing`() {
        val all = { v: View ->
            listOf(Tap.Start(Settings()), Tap.Plan, Tap.Go(v.plan?.id ?: ""), Tap.Go("old"), Tap.Replan(v.plan?.id ?: ""), Tap.Replan("old"), Tap.Auto, Tap.Wave(WaveStep(true)), Tap.Wave(WaveStep(false)), Tap.Enemy, Tap.Yes, Tap.No, Tap.Stop,
                Tap.Fold, Tap.Unfold, // work order 150: no Fold in a busy phase (the turns of auto, a move), with a path or with a question; no Unfold without a fold
                Tap.Rules, Tap.Mark("--first-wave-no", "f"), Tap.Use(emptyMap()), Tap.Clear, Tap.Back) // work order 153: the service of this conversation has no list, so no tap of the rules counts in any phase
        }
        play("auto", start(emptyMap()), plan, *auto, next, yes, plan) {
            onView = { v ->
                for (tap in all(v)) {
                    val old = (tap is Tap.Go && tap.plan == "old") || (tap is Tap.Replan && tap.plan == "old")
                    val same = tap is Tap.Wave && !tap.step.next && (v.phase == Phase.CHANGED || v.phase == Phase.OVER)
                    val nothing = tap == Tap.Enemy && v.read == null // the service asks nothing
                    if (!v.takes(tap.button) || old || same || nothing) assertFalse("${tap.button} in ${v.phase}", turns.tap(tap)) // also Stop at rest when no word about the enemy counts
                }
                // "no rule" has one way: no wave step of a tap can name an icon, in no phase
                for (next in listOf(true, false)) assertFalse("${v.phase}", turns.tap(Tap.Wave(WaveStep(next, iconRead = "unknown"))))
            }
        }
    }

    @Test
    fun `two taps on Go are one move, and the second one never counts for the next plan`() {
        play("preview", start(), plan, replan, { v ->
            Tap.Go(v.plan!!.id)
        }) {
            var gone: String? = null
            onView = { v ->
                gone?.let { assertFalse(turns.tap(Tap.Go(it))) }
                if (v.phase == Phase.CHECKING) gone = views.last { it.phase == Phase.READY }.plan!!.id
            }
        }.let { assertEquals(1, it.plays.size) }
        // the second tap comes while the first one still waits in the queue
        val rows = recorded("not_sent")
        Rig(act = Rig.follow(rows, errors)).use { rig ->
            rig.played = { Played.NotSent("x") }
            val second = ArrayList<Boolean>()
            rig.run(start(), plan, { v -> Tap.Go(v.plan!!.id).also { assertTrue(rig.turns.tap(it)); second += rig.turns.tap(it); assertTrue(rig.turns.tap(Tap.Stop)) }; Tap.End })
            assertEquals(listOf(false), second)
            rig.noTouch() // and the Stop after it wins
        }
    }

    @Test
    fun `an overlay that cannot hide its path stops the turn`() {
        for ((phase, last) in mapOf(Phase.CHECKING to "session/stop", Phase.MOVING to "session/stop")) {
            Rig { i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else recorded("not_sent")[i].answer) }.use { rig ->
                rig.onView = { if (it.phase == phase) throw IllegalStateException("no window") }
                rig.run(start(), plan, go)
                rig.noTouch()
                assertEquals(last, rig.service.calls.last())
                assertEquals("Fault in the app: IllegalStateException", rig.last.text)
                if (phase == Phase.CHECKING) assertEquals(1, rig.captures)
            }
        }
    }

    // ---- the other answers of the protocol

    @Test
    fun `GO and END marks need five new pictures`() {
        val rig = play("marks", start(emptyMap()), plan)
        assertEquals(6, rig.captures)
        assertEquals(Phase.READY, rig.last.phase)
    }

    @Test
    fun `no other plan - the earlier one stays, with its Go`() {
        val rig = play("no_alternative", start(mapOf("--first-combos" to "3+", "--end" to "0,0")), plan, replan, { v ->
            assertEquals("no_alternative", v.code)
            assertNotNull(v.path)
            Tap.Go(v.plan!!.id)
        }) { played = { Played.NotSent("x") } }
        assertEquals(1, rig.plays.size)
    }

    @Test
    fun `the arena - the read of the user goes with a new picture, and a change needs the next read`() {
        val read = { next: Boolean -> wave(WaveStep(next, defender = "unlisted")) }
        val rig = play("arena", start(), plan, { v ->
            assertEquals(listOf("read_defender", true), listOf(v.code, v.look))
            Tap.Wave(WaveStep(next = false, defender = "unlisted"))
        }, yes, plan, go, read(true), yes, plan)
        assertEquals(1, rig.plays.size)
        assertEquals(listOf("Still wave 1? Read: unlisted", "Wave 2? Read: unlisted"), rig.views.filter { it.phase == Phase.ASKING }.map { it.text })
    }

    @Test
    fun `a bar that was full before and after - the next plan takes a new picture`() {
        assertEquals(Phase.READY, play("full_bar", start(), plan, go).last.phase)
    }

    @Test
    fun `No goes back, and nothing is sent`() {
        val rig = script("session/start" to START, "plan" to PLAN, "session/stop" to "{}") { run(start(), next, no, plan, next, no, next, stop) }
        assertEquals(listOf(Phase.IDLE, Phase.IDLE, Phase.READY, Phase.READY, Phase.IDLE), rig.phases.filter { it == Phase.IDLE || it == Phase.READY })
        rig.noTouch()
    }

    // ---- what the service does not know about the enemy: "Enemy read" (work order 132)

    @Test
    fun `the PC cannot name the enemy icon - no rule is the word of the user, in a step of its own, and for this wave only`() {
        val rig = play("enemy_read", start(emptyMap()), autoKey, { v ->
            assertEquals(listOf(Phase.IDLE, "enemy_rule", true, "unknown"), listOf(v.phase, v.code, v.look, v.read?.iconRead))
            Tap.Enemy
        }, { v ->
            assertEquals(listOf(Phase.ASKING, true, "unknown"), listOf(v.phase, v.look, v.read?.iconRead))
            assertEquals("Look at the game. No rule: I read the enemy text, and it has no rule for this wave (the PC cannot name the icon)", v.text)
            Tap.Yes
        }, { v ->
            assertEquals("it starts nothing", listOf(Phase.IDLE, "Wave 1. Enemy read: no rule", false, false, null), listOf(v.phase, v.text, v.look, v.auto, v.read))
            Tap.Auto
        }, next, yes, { v ->
            assertEquals(listOf(Phase.IDLE, "Wave 2", null), listOf(v.phase, v.text, v.read))
            Tap.Auto
        })
        assertEquals(1, rig.plays.size)
        assertEquals("the next wave: the service asks again", listOf(Phase.IDLE, "enemy_rule", 2, "unknown"), listOf(rig.last.phase, rig.last.code, rig.last.wave, rig.last.read?.iconRead))
    }

    @Test
    fun `the PC offers the rule of the icon - the user takes it for this wave, and the next wave does not have it`() {
        val rule = mapOf("--total-combos" to "5+")
        val rig = play("enemy_offer", start(emptyMap()), plan, { v ->
            assertEquals("the path stays on the screen", listOf(Phase.READY, rule, null), listOf(v.phase, v.read?.flags, v.read?.iconRead))
            assertEquals("${v.plan!!.combos} combos, first ${v.plan!!.firstCombos}. The enemy icon reads `combo_floor:5`. Auto needs Enemy read first", v.text)
            assertNotNull(v.path)
            Tap.Enemy
        }, { v ->
            assertEquals("Look at the game. Use rule: I read the enemy text, and its rule is --total-combos=5+ (the PC reads combo_floor:5)", v.text)
            assertNull("the path is off the screen", v.path)
            Tap.Yes
        }, { v ->
            assertEquals(listOf(Phase.IDLE, "Wave 1. Enemy read: its rule is --total-combos=5+", null), listOf(v.phase, v.text, v.read))
            Tap.Auto
        }, next, yes, plan)
        assertEquals(1, rig.plays.size)
        assertEquals(listOf(Phase.READY, 2, rule), listOf(rig.last.phase, rig.last.wave, rig.last.read?.flags))
    }

    @Test
    fun `an icon for which the PC always stops - its side rule goes to the wave, auto stays closed, and the app offers nothing more`() {
        val rig = play("enemy_stop_icon", start(emptyMap()), autoKey, enemy, yes, autoKey) {
            onView = { if (it.phase == Phase.IDLE && it.read == null) assertFalse(turns.tap(Tap.Enemy)) }
        }
        rig.noTouch()
        assertEquals(listOf(Phase.IDLE, "enemy_rule", true, null), listOf(rig.last.phase, rig.last.code, rig.last.look, rig.last.read))
    }

    @Test
    fun `the arena - the read goes with a new picture, a read with the dialog open does not count, and after a wave change the service asks again`() {
        val text = "Look at the game. No rule: I read the enemy text, it has no rule for this wave, and its dialog is closed"
        val rig = play("enemy_text", start(emptyMap()), plan, { v ->
            assertEquals(listOf(Phase.IDLE, "read_defender", true, "unlisted"), listOf(v.phase, v.code, v.look, v.read?.defender))
            Tap.Enemy
        }, { v ->
            assertEquals(text, v.text)
            Tap.Yes
        }, { v ->
            assertEquals("the question is still open", listOf(Phase.IDLE, "read_not_recorded", "unlisted"), listOf(v.phase, v.code, v.read?.defender))
            Tap.Enemy
        }, yes, { v ->
            assertEquals(listOf(Phase.IDLE, "Wave 1. Enemy read: no rule", null), listOf(v.phase, v.text, v.read))
            Tap.Plan
        }, go, { v ->
            assertEquals("another wave: first the step to it", listOf(Phase.CHANGED, null), listOf(v.phase, v.read))
            Tap.Wave(WaveStep(next = true))
        }, yes, plan, enemy, yes, plan)
        assertEquals(1, rig.plays.size)
        assertEquals(listOf(Phase.READY, 2, null), listOf(rig.last.phase, rig.last.wave, rig.last.read))
        assertEquals("each picture is a new one", rig.captures, rig.service.seen.flatMap { it.frames }.map { it.toList() }.toSet().size)
    }

    @Test
    fun `the arena - the user said no rule, and the PC reads a rule from the icon - the service asks for this rule, in preview beside the path, and in auto before a plan`() {
        // Since order 138 the service itself asks (recorded). An older one went on without the rule: then the app stops by itself, `a read whose answer is lost ...` below
        val rig = play("enemy_text_icon", start(emptyMap()), plan, enemy, yes, plan, { v ->
            assertEquals(listOf(Phase.READY, mapOf("--total-combos" to "5+")), listOf(v.phase, v.read?.flags))
            assertTrue(v.text, v.text.endsWith(". The enemy icon reads `combo_floor:5`: does the path obey its rule?. The enemy icon reads `combo_floor:5`. Auto needs Enemy read first"))
            Tap.Auto
        })
        rig.noTouch()
        assertEquals(listOf(Phase.IDLE, "enemy_rule", true, false, mapOf("--total-combos" to "5+")), listOf(rig.last.phase, rig.last.code, rig.last.look, rig.last.auto, rig.last.read?.flags))
    }

    @Test
    fun `the arena - a read whose answer is lost or cut by Stop can have been recorded - the icon is looked at all the same`() {
        val named = PLAN.replace("\"enemy_icon\": \"unknown\"", "\"enemy_icon\": \"clear_all:f\"").also { check(it != PLAN) }
        val auto = """"auto": {"may_continue": true, "reason": null}"""
        val stepped = WAVE.replace("\"mode\": \"preview\"", "\"mode\": \"auto-wave\"").replace("\"auto\": null", auto)
        for (how in listOf("dies", "silent")) {
            lateinit var rig: Rig
            rig = Rig { i, r ->
                when (i) {
                    0 -> Act.Answer(200, START)
                    1 -> Act.Answer(200, GONE.replace("plan_gone", "read_defender"))
                    2 -> if (how == "dies") Act.Die else Act.Silence.also { rig.turns.tap(Tap.Stop) } // the service has it, and the app does not know
                    3 -> Act.Answer(200, WAVE)
                    4 -> Act.Answer(200, named)
                    5 -> Act.Answer(200, stepped)
                    6 -> Act.Answer(200, named.replace("\"auto\": null", auto))
                    else -> Act.Answer(200, "{}").also { assertEquals("session/stop", r.call) }
                }
            }
            rig.use {
                rig.run(start(), plan, enemy, yes, { v ->
                    assertEquals(how, listOf(Phase.IDLE, if (how == "dies") "no_connection" else "stopped", "unlisted"), listOf(v.phase, v.code, v.read?.defender))
                    Tap.Plan
                }, yes, { v ->
                    assertEquals(Phase.READY, v.phase)
                    assertTrue(v.text, "The enemy icon reads `clear_all:f`: does the path obey its rule?" in v.text)
                    Tap.Auto
                })
                assertEquals(how, listOf(Phase.IDLE, "icon_rule", true, false), listOf(rig.last.phase, rig.last.code, rig.last.look, rig.last.auto))
                assertEquals("The enemy icon reads `clear_all:f`: auto does not play it after `no rule`. Plan, and look at each path", rig.last.text)
                assertEquals(how, listOf("session/start", "plan", "session/wave", "session/wave", "plan", "session/wave", "plan", "session/stop"), rig.service.calls)
                rig.noTouch()
            }
        }
        // the next wave has another enemy: its icon is judged by the service again
        val rig = script("session/start" to START, "plan" to GONE.replace("plan_gone", "read_defender"), "session/wave" to WAVE, "session/wave" to WAVE.replace("\"wave\": 1", "\"wave\": 2"), "plan" to named.replace("\"wave\": 1", "\"wave\": 2"), "session/stop" to "{}") {
            run(start(), plan, enemy, yes, next, yes, plan)
        }
        assertEquals(Phase.READY, rig.last.phase)
        assertFalse(rig.last.text, "obey" in rig.last.text)
    }

    @Test
    fun `a preview plan with a warning that the app cannot answer shows the words of the service, and each other warning stays`() {
        val warnings = Regex("\"warnings\": \\[.*?]").find(PLAN)!!.value
        fun text(vararg said: String) = script("session/start" to START, "plan" to PLAN.replace(warnings, "\"warnings\": [${said.joinToString(",") { "\"$it\"" }}]"), "session/stop" to "{}") { run(start(), plan) }.last.text.substringAfter(". ", "")
        val sticky = "the enemy icon reads `sticky` and the flags of this wave do not cover it: read the enemy text and set the flags"
        assertEquals("", text())
        assertEquals("first live use. $sticky", text("first live use", sticky))
        assertEquals("first live use. after the last move: x. The enemy icon reads `unknown`. Auto needs Enemy read first", text("first live use", sticky.replace("sticky", "unknown"), "after the last move: x"))
    }

    private val unnamed = """{"refused":{"code":"enemy_rule","text":"the enemy icon reads `unknown` and the flags of this wave do not cover it: read the enemy text","cells":[],"again":"look"},"auto":null}"""
    private fun named(rule: String) = unnamed.replace("`unknown`", "`x` (its rule: $rule)")

    @Test
    fun `Back and Stop answer nothing - an open plan stays with its Go after Back, and nothing is sent`() {
        val rig = script("session/start" to START, "plan" to PLAN, "session/stop" to "{}") {
            run(start(), plan, enemy, no, { v ->
                assertEquals(listOf(Phase.READY, "unknown"), listOf(v.phase, v.read?.iconRead))
                assertNotNull(v.path)
                Tap.Enemy
            }, stop, { v ->
                assertEquals(listOf(Phase.IDLE, "Stopped", "unknown"), listOf(v.phase, v.text, v.read?.iconRead)) // the plan is gone, the question is not
                Tap.Enemy
            }, no, { v ->
                assertEquals(listOf(Phase.IDLE, "Wave 1", "unknown"), listOf(v.phase, v.text, v.read?.iconRead))
                assertTrue(turns.tap(Tap.Enemy)) // a second tap on the same place is dropped, as for each key
                assertFalse(turns.tap(Tap.Enemy))
                assertTrue(turns.tap(Tap.End))
                Tap.End
            })
        }
        rig.noTouch()
    }

    @Test
    fun `the question is for this wave - after an unknown result, a wave change and a new start there is nothing to answer`() {
        val lost = SAME.replace("\"wave\": \"same\"", "\"wave\": \"unknown\"")
        for ((said, phase) in listOf(lost to Phase.UNSURE, CHANGED to Phase.CHANGED)) {
            val rig = script(*opening, "result" to said, "session/start" to START, "session/stop" to "{}") {
                run(start(), plan, go, { v ->
                    assertEquals(listOf(phase, null), listOf(v.phase, v.read))
                    assertFalse(turns.tap(Tap.Enemy))
                    Tap.Start(Settings())
                }, { v ->
                    assertEquals(listOf(Phase.IDLE, null), listOf(v.phase, v.read))
                    assertFalse(turns.tap(Tap.Enemy))
                    Tap.End
                })
            }
            assertEquals(1, rig.plays.size)
        }
        // the next plan of the same wave comes without a warning: the PC sees no icon any more
        val calm = PLAN.replace(Regex("\"warnings\": \\[.*?]"), "\"warnings\": []").replace("\"enemy_icon\": \"unknown\"", "\"enemy_icon\": \"none\"").also { check(it != PLAN) }
        script(*opening, "result" to SAME, "plan" to calm, "session/stop" to "{}") {
            run(start(), plan, { v ->
                assertEquals("unknown", v.read?.iconRead)
                Tap.Go(v.plan!!.id)
            }, { v ->
                assertEquals(listOf(Phase.READY, null), listOf(v.phase, v.read))
                assertFalse(turns.tap(Tap.Enemy))
                Tap.End
            })
        }
        // the service judged the same wave, and it wants to hear about the enemy: the arena
        val rig = script(*opening, "result" to READ, "session/stop" to "{}") { run(start(), plan, go) }
        assertEquals(listOf(Phase.IDLE, "unlisted", true), listOf(rig.last.phase, rig.last.read?.defender, rig.last.look))
        assertTrue(rig.last.text, rig.last.text.startsWith("Read the text of the enemy, then tap Enemy read"))
    }

    @Test
    fun `the read that gets lost or refused - the question stays, and no turn follows`() {
        val rig = script("session/start" to START, "plan" to unnamed, "session/wave" to "!", "session/wave" to WAVE, "plan" to PLAN, "session/stop" to "{}") {
            run(start(), plan, enemy, yes, { v ->
                assertEquals(listOf(Phase.IDLE, true, "unknown"), listOf(v.phase, v.look, v.read?.iconRead))
                Tap.Plan // nobody knows the mode of the service now, so it asks first
            }, yes)
        }
        assertEquals(Phase.READY, rig.last.phase)
        assertEquals("the lost word is not said again", listOf("unknown", null), rig.service.seen.filter { it.call == "session/wave" }.map { it.fields["icon_read"] })
        for (said in listOf(GONE, "400{\"error\":\"no\"}")) {
            val no = script("session/start" to START, "plan" to unnamed, "session/wave" to said, "session/stop" to "{}") { run(start(), plan, enemy, yes) }
            assertEquals(listOf(Phase.IDLE, "unknown"), listOf(no.last.phase, no.last.read?.iconRead))
        }
        // the service says that it has other rules than those that were sent
        val other = script("session/start" to START, "plan" to named("--total-combos=6+"), "session/wave" to WAVE) { run(start(), plan, enemy, yes) }
        assertEquals(listOf(Phase.OFF, "other_session"), listOf(other.last.phase, other.last.code))
    }

    @Test
    fun `a rule of the icon is added to the rules of the wave, and never in the place of one`() {
        fun answer(rule: String, flags: Map<String, String>) = script("session/start" to START, "plan" to named(rule), "session/stop" to "{}") { run(start(flags), plan) }.last.read
        assertEquals(mapOf("--first-combos" to "3+", "--total-combos" to "6+"), answer("--total-combos=6+", three)!!.flags)
        assertEquals(mapOf("--clear-all" to "w", "--total-combos" to "6+"), answer("--clear-all=w --total-combos=6+", mapOf("--total-combos" to "6+"))!!.flags)
        assertNull("another value for the same option", answer("--first-combos=5", three))
        assertNull("one of two has another value", answer("--total-combos=6+ --first-combos=5", three))
        assertNull("the wave has the rule already", answer("--first-combos=3+", three))
        // other words than those of the service of today: the app offers nothing, and the question of the plan before does not come back
        val other = script("session/start" to START, "plan" to PLAN, "plan" to unnamed.replace("the enemy icon reads", "the icon of the enemy is"), "session/stop" to "{}") {
            run(start(), plan, stop, { v ->
                assertEquals("unknown", v.read?.iconRead)
                Tap.Plan
            })
        }
        assertEquals(listOf(Phase.IDLE, "enemy_rule", null), listOf(other.last.phase, other.last.code, other.last.read))
        // an icon that the PC cannot name, in a wave with a rule: the question names the rule that stays
        script("session/start" to START, "plan" to unnamed, "session/stop" to "{}") {
            run(start(), plan, enemy, { v ->
                assertTrue(v.text, "it has no rule for this wave beside --first-combos=3+ (the PC cannot name the icon)" in v.text)
                Tap.No
            })
        }
    }

    // ---- "no rule" is the word about ONE enemy in ONE phase: each doubt takes it away (work order 132 round 2, review 132: the Medium)

    @Test
    fun `the next HP bar of the same enemy - no rule does not count any more, Auto says nothing about the enemy, and the service asks again`() {
        // review 132, case (a), with the real service: a bar that ended (since order 138 it can also be a new enemy: `wave: unknown`), and `wave: same` with a bar that was full before and after
        for ((scene, phase, why) in listOf(Triple("enemy_bar_ended", Phase.UNSURE, "Look at the game. the wave is unknown: an enemy HP bar ended"), Triple("enemy_bar_unknown", Phase.IDLE, "Auto stopped: the enemy HP bar is unknown"))) {
            val again = if (phase == Phase.UNSURE) arrayOf(autoKey, yes) else arrayOf(autoKey) // in UNSURE the tap on Auto asks "Still wave 1?" first
            val rig = play(scene, start(emptyMap()), plan, *auto, { v ->
                assertEquals(scene, listOf(phase, true, true, null), listOf(v.phase, v.dropped, v.look, v.read))
                assertTrue(v.text, v.text.startsWith(why))
                again[0](v)
            }, *again.drop(1).toTypedArray()) {
                onView = { if (it.dropped) assertFalse("nothing to answer before the service asks", turns.tap(Tap.Enemy)) }
            }
            assertEquals(scene, listOf("unknown", "unknown", null), rig.said())
            assertEquals(scene, 1, rig.plays.size)
            assertEquals("$scene: the question comes again", listOf(Phase.IDLE, "enemy_rule", "unknown", false), listOf(rig.last.phase, rig.last.code, rig.last.read?.iconRead, rig.last.dropped))
        }
    }

    @Test
    fun `the enemy may be another one - no rule does not count any more, and auto plays only after the new answer of the user`() {
        // review 132, case (b), with the real service: the refusal `wave_not_same`
        val rig = play("enemy_not_same", start(emptyMap()), plan, *auto, { v ->
            assertEquals(listOf(Phase.IDLE, "wave_not_same", true, true, null), listOf(v.phase, v.code, v.dropped, v.look, v.read))
            Tap.Auto
        }, { v ->
            assertEquals(listOf(Phase.IDLE, "enemy_rule", "unknown", false), listOf(v.phase, v.code, v.read?.iconRead, v.dropped))
            Tap.Enemy
        }, yes, autoKey)
        assertEquals("a step says the word only after the key with the answer", listOf("unknown", "unknown", null, "unknown", "unknown"), rig.said())
        assertEquals(listOf(1, Phase.CHANGED), listOf(rig.plays.size, rig.last.phase))
        assertEquals("no touch before the new answer", "confirm", rig.service.calls[rig.service.calls.lastIndexOf("result") - 2])
    }

    @Test
    fun `a picture that was too old says nothing about the enemy - the word still counts, and the step of the next Auto says it again`() {
        val rig = play("enemy_kept", start(emptyMap()), plan, *auto, { v ->
            assertEquals(listOf(Phase.IDLE, "capture_too_old", false, null), listOf(v.phase, v.code, v.dropped, v.read))
            Tap.Auto
        })
        assertEquals(listOf("unknown", "unknown", "unknown"), rig.said())
        assertEquals(listOf(1, Phase.CHANGED, true), listOf(rig.plays.size, rig.last.phase, rig.last.dropped))
    }

    /**
     * Each refusal code of the service (the table `PHONE` of bridge/core.py, which `Words.TABLE` mirrors). true: the code says nothing about the enemy, the wave or the game, and nothing was played:
     * the word still counts. STATES.md has the reason for each row. A code that is not here drops the word.
     */
    private val codes = mapOf(
        // the picture, its age and its way to the PC
        "capture_too_old" to true, "old_frame" to true, "no_stamp" to true, "bad_frame" to true, "base_gone" to true, "format_refused" to true,
        // the plan and its ticket, the time of the search, no other path
        "ticket" to true, "busy" to true, "plan_expired" to true, "plan_gone" to true, "frame_gone" to true, "solver_timeout" to true, "no_alternative" to true,
        // the read step itself was refused: nothing was recorded
        "read_not_recorded" to true,
        // the wave or the enemy
        "wave_step" to false, "wave_not_same" to false, "enemy_bar_unreadable" to false, "enemy_rule" to false, "read_defender" to false, "defender_list" to false, "result_missing" to false,
        // the game is not what the plan saw, or the app did not see it
        "board_changed" to false, "same_move" to false, "phone_state" to false, "selection_prompt" to false, "selection_prompt_maybe" to false,
        // a mark on the board that an enemy skill makes, or a turn for the hand
        "no_plan" to false, "unknown_rune" to false, "answer_missing" to false, "shield_decision" to false, "shape_outline" to false, "sticky_look_unnamed" to false, "sticky_colour_unreadable" to false,
        "sticky_looks_shocked" to false, "sticky_too_many" to false, "locked_runes_cleared" to false,
        // a free text, or a request that this app does not make
        "auto_stopped" to false, "gate_refused" to false, "auto_flags" to false, "preview_only" to false,
    )

    @Test
    @Connections(200)
    fun `each refusal code of the service - the word about the enemy stays only after a code that says nothing about the enemy`() {
        assertEquals("each code of the table PHONE has its row", dev.autospinner.client.ui.Words.TABLE.keys, codes.keys)
        fun refused(code: String) = """{"refused":{"code":"$code","phone":"The answer says $code.","text":"x","cells":[],"again":"look"},"auto":{"may_continue":false,"reason":"x"}}"""
        for ((code, kept) in codes + ("a_code_of_a_tool_that_the_app_does_not_know" to false)) for (call in listOf("plan", "confirm")) {
            val refusal = if (call == "plan") arrayOf("plan" to refused(code)) else arrayOf("plan" to PLANNED, "ticket" to TICKET, "confirm" to refused(code).replaceFirst("{", "{\"go\":false,"))
            val changed = code == "wave_step" // only the step to the next wave is open then
            val then = if (changed) arrayOf("session/wave" to WAVE.replace("\"wave\": 1", "\"wave\": 2")) else arrayOf("session/wave" to STEPPED, "plan" to GONE)
            val rig = script(*word, "session/wave" to STEPPED, *refusal, *then, "session/stop" to "{}") {
                run(start(), plan, *auto, { v ->
                    assertEquals("$code at $call", listOf(if (changed) Phase.CHANGED else Phase.IDLE, code, !kept), listOf(v.phase, v.code, v.dropped))
                    assertEquals("$code at $call: the short text of the answer goes to the bar", "The answer says $code.", v.said)
                    if (changed) Tap.Wave(WaveStep(next = true)) else Tap.Auto
                }, *(if (changed) arrayOf(yes) else emptyArray()))
            }
            assertEquals("$code at $call", listOf("unknown", "unknown", if (kept) "unknown" else null), rig.said())
            rig.noTouch()
        }
    }

    @Test
    fun `each result of a move in auto - the word about the enemy stays only when the touch is sure and the service judged the move whole and goes on`() {
        val goes = SAME.replace("\"auto\": null", GOES)
        fun stops(why: String, code: String? = null) =
            SAME.replace("\"auto\": null", "\"auto\": {\"may_continue\": false, \"reason\": \"$why\"" + (code?.let { ", \"code\": \"$it\", \"phone\": \"The stop says $it.\"" } ?: "") + "}")
        val turn = arrayOf(*word, "session/wave" to STEPPED, "plan" to PLANNED, "ticket" to TICKET, "confirm" to GO_ON)
        val again = arrayOf("session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}")
        // the one result after which the word still counts. Auto goes on, and here the next plan ends it with a reason that says nothing about the enemy
        val kept = script(*turn, "result" to goes, "plan" to GONE, *again) {
            run(start(), plan, *auto, { v ->
                assertEquals(listOf(Phase.IDLE, "plan_gone", false), listOf(v.phase, v.code, v.dropped))
                Tap.Auto
            })
        }
        assertEquals(listOf("unknown", "unknown", "unknown"), kept.said())
        // Work order 137: the CODE of a stop after a move decides, by the list `AFTER`. Review 137, L3: that list is empty today. `team_hp_low` (the HP of the team is low) was in it, but the
        // service names only the first of its reasons, and behind this one a hard hit can stand. So this stop takes the word away too. The bar has its short text, and the view has its code.
        val low = script(*turn, "result" to stops("the team HP is below 35 percent", "team_hp_low"), *again) {
            run(start(), plan, *auto, { v ->
                assertEquals(listOf(Phase.IDLE, "team_hp_low", "The stop says team_hp_low.", true, true, false), listOf(v.phase, v.code, v.said, v.look, v.dropped, v.auto))
                Tap.Auto
            })
        }
        assertEquals(listOf("unknown", "unknown", null), low.said())
        assertEquals(1, low.plays.size)
        // each other result: the same wave by the pictures, but something is not whole
        val doubts = mapOf(
            "the next HP bar" to stops("the enemy HP bar is ended: x").replace("\"sub_wave\": \"same\"", "\"sub_wave\": \"ended\""),
            "a bar that says nothing" to stops("the enemy HP bar is unknown: x").replace("\"sub_wave\": \"same\"", "\"sub_wave\": \"unknown\""),
            "the service goes on, and the bar ended" to goes.replace("\"sub_wave\": \"same\"", "\"sub_wave\": \"ended\""),
            "a stop with a free text: it can be the banner of a wave" to stops("the banner of a wave is on the screen"),
            // the sentence does not decide: words that say nothing about the enemy, without a code, and with the code of each refusal that hides its reason
            "the HP of the team is low, without a code" to stops("the team HP is below 35 percent"),
            "the HP of the team is low, with another code" to stops("the team HP is below 35 percent", "auto_stopped"),
            // a code that keeps the word BEFORE a touch (the list KEPT) does not keep it after one
            "a code of the list for refusals" to stops("x", "capture_too_old"), "the app's own word for nothing was played" to stops("x", "not_sent"),
            "a code that this app does not know" to stops("x", "a_new_reason_of_the_service"),
            "the banner of a wave" to stops("the banner of a wave is on the screen", "wave_banner"), "a hard hit" to stops("x", "hard_hit"), "the HP of the team cannot be read" to stops("x", "team_hp_unread"),
            "the board did not change" to stops("x", "board_same"), "the move was too long" to stops("x", "time_wrong"), "the move has no time" to stops("x", "time_unknown"),
            "no damage" to stops("x", "no_damage"), "the picture moved" to stops("x", "picture_moved"), "a count stepped" to stops("x", "count_stepped"), "a fault of the service" to stops("x", "fault"),
            // and a move that the service did not judge whole
            "the HP of the team is low, and the bar ended" to stops("x", "team_hp_low").replace("\"sub_wave\": \"same\"", "\"sub_wave\": \"ended\""),
            "the HP of the team is low, and an enemy that must be read" to stops("x", "team_hp_low").replace("\"battle_over\": false", "\"battle_over\": false, \"read_defender\": true"),
            "no word of the service to go on" to SAME,
            "an enemy that must be read" to goes.replace("\"battle_over\": false", "\"battle_over\": false, \"read_defender\": true"),
        )
        for ((what, result) in doubts) {
            val rig = script(*turn, "result" to result, *again) {
                run(start(), plan, *auto, { v ->
                    assertEquals(what, listOf(Phase.IDLE, true, true), listOf(v.phase, v.dropped, v.look))
                    Tap.Auto
                })
            }
            assertEquals(what, listOf("unknown", "unknown", null), rig.said())
            assertEquals(what, 1, rig.plays.size)
        }
        // a touch that is not sure, although the service would go on, and whatever the code of its stop is
        for (result in listOf(goes, stops("x", "team_hp_low"))) {
            val touch = script(*turn, "result" to result, *again) {
                played = { Played.Uncertain("x") }
                run(start(), plan, *auto, { v ->
                    assertEquals(listOf(Phase.IDLE, "Look at the game: the touch is not sure", true), listOf(v.phase, v.text, v.dropped))
                    Tap.Auto
                })
            }
            assertEquals(listOf("unknown", "unknown", null), touch.said())
        }
        // UNSURE (the wave is not known, the board never settled): the question "Still wave 1?" comes first, and the step after Yes says nothing about the enemy
        for (result in listOf(goes.replace("\"wave\": \"same\"", "\"wave\": \"unknown\""), goes.replace("\"settled\": true", "\"settled\": false"))) {
            val rig = script(*turn, "result" to result, *again) {
                run(start(), plan, *auto, { v ->
                    assertEquals(listOf(Phase.UNSURE, true), listOf(v.phase, v.dropped))
                    Tap.Auto
                }, yes)
            }
            assertEquals(listOf("unknown", "unknown", null), rig.said())
        }
        // CHANGED and OVER (work order 157): only the step to the next wave, and the first Auto of that wave says nothing. After the end of a battle the bar has no word about an enemy that is gone
        for ((result, phase) in listOf(CHANGED to Phase.CHANGED, goes.replace("\"battle_over\": false", "\"battle_over\": true") to Phase.OVER)) {
            val next = script(*turn, "result" to result, "session/wave" to WAVE.replace("\"wave\": 1", "\"wave\": 2"), "session/wave" to STEPPED.replace("\"wave\": 1", "\"wave\": 2"), "plan" to GONE, "session/stop" to "{}") {
                run(start(), plan, *auto, { v ->
                    assertEquals(listOf(phase, phase == Phase.CHANGED), listOf(v.phase, v.dropped))
                    Tap.Wave(WaveStep(next = true))
                }, yes, autoKey)
            }
            assertEquals("$phase", listOf("unknown", "unknown", null, null), next.said())
        }
    }

    @Test
    fun `preview - after a move that ends the HP bar the word is gone, no plan comes by itself, and the tap on Plan makes the service forget the word first`() {
        val ended = SAME.replace("\"sub_wave\": \"same\"", "\"sub_wave\": \"ended\"")
        // the word, then preview: Plan needs no step, and a move that the service judges whole keeps the word. The next plan comes by itself, and Auto says the word again
        val kept = script(*word, "plan" to CALM, "ticket" to TICKET, "confirm" to GO_ON, "result" to SAME, "plan" to CALM, "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") {
            run(start(), plan, enemy, yes, plan, go, { v ->
                assertEquals(listOf(Phase.READY, false), listOf(v.phase, v.dropped))
                Tap.Auto
            })
        }
        assertEquals(listOf("unknown", "unknown"), kept.said())
        // the bar ended: IDLE with the reason. The service still has the word, so the tap on Plan is a wave step (`same`, preview, no `icon_read`), and the plan after it has the question again
        val rig = script(*word, "plan" to CALM, "ticket" to TICKET, "confirm" to GO_ON, "result" to ended, "session/wave" to WAVE, "plan" to PLAN, "plan" to PLAN, "session/stop" to "{}") {
            run(start(), plan, enemy, yes, plan, go, { v ->
                assertEquals(listOf(Phase.IDLE, true, true, null), listOf(v.phase, v.dropped, v.look, v.read))
                assertTrue(v.text, v.text.startsWith("Look at the game. ") && "HP bar" in v.text)
                Tap.Plan
            }, stop, plan) // the service has forgotten the word: the second Plan is a plan only, without a step
        }
        assertEquals(listOf("unknown", null), rig.said())
        assertEquals(listOf("same", "preview"), rig.service.seen.last { it.call == "session/wave" }.fields.let { listOf(it["step"], it["mode"]) })
        assertEquals("the question again", listOf(Phase.READY, "unknown", false), listOf(rig.last.phase, rig.last.read?.iconRead, rig.last.dropped))
        assertFalse(Phase.ASKING in rig.phases.drop(rig.phases.lastIndexOf(Phase.MOVING)))
        // without a word of the user nothing changes: the next plan comes by itself, as before
        val none = script(*opening, "result" to ended, "plan" to PLAN, "session/stop" to "{}") { run(start(), plan, go) }
        assertEquals(listOf(Phase.READY, false), listOf(none.last.phase, none.views.any { it.dropped }))
    }

    @Test
    fun `the PC names the icon now - a plan that asks about the enemy takes the older no rule away, and the answer with the rule does not say it`() {
        val asks = PLAN.replace("the enemy icon reads `unknown`", "the enemy icon reads `x` (its rule: --total-combos=6+)").also { check(it != PLAN) }
        val ruled = WAVE.replace("\"flags\": {}", "\"flags\": {\"--total-combos\": \"6+\"}").also { check(it != WAVE) }
        val rig = script(*word, "plan" to asks, "session/wave" to ruled, "session/wave" to STEPPED.replace("\"flags\": {}", "\"flags\": {\"--total-combos\": \"6+\"}"), "plan" to GONE, "session/stop" to "{}") {
            run(start(emptyMap()), plan, enemy, yes, plan, { v ->
                assertEquals(listOf(Phase.READY, true, mapOf("--total-combos" to "6+"), null), listOf(v.phase, v.dropped, v.read?.flags, v.read?.iconRead))
                Tap.Enemy
            }, yes, autoKey)
        }
        assertEquals(listOf("unknown", null, null), rig.said())
        // Issue #108: the user plays the path that stayed. The move is clean, and the service still has the older "no rule": a plan by itself would come without a question if the PC cannot name the icon
        // again. So the app rests, and Plan makes the step at which the service forgets the word
        val played = script(*word, "plan" to asks, "ticket" to TICKET, "confirm" to GO_ON, "result" to SAME, "session/wave" to WAVE, "plan" to PLAN, "session/stop" to "{}") {
            run(start(emptyMap()), plan, enemy, yes, plan, { v ->
                assertEquals(listOf(Phase.READY, true), listOf(v.phase, v.dropped))
                Tap.Go(v.plan!!.id)
            }, { v ->
                assertEquals(listOf(Phase.IDLE, false, false, "The move was played. Tap Plan for the next path"), listOf(v.phase, v.look, v.auto, v.text))
                Tap.Plan
            }, { v ->
                assertEquals("the PC cannot name the icon, and the question is back", listOf(Phase.READY, "unknown"), listOf(v.phase, v.read?.iconRead))
                Tap.End
            })
        }
        assertEquals(listOf("unknown", null), played.said())
        assertEquals(1, played.plays.size)
        // the same in auto. The service of today refuses there (`enemy_rule`); if it ever only warns, auto still does not play a plan for which the service asks
        val inAuto = script(*word, "session/wave" to STEPPED, "plan" to asks.replace("\"auto\": null", GOES), "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") {
            run(start(emptyMap()), plan, *auto, { v ->
                assertEquals(listOf(Phase.IDLE, "icon_rule", true, false, mapOf("--total-combos" to "6+")), listOf(v.phase, v.code, v.dropped, v.auto, v.read?.flags))
                Tap.Auto
            })
        }
        assertEquals(listOf("unknown", "unknown", null), inAuto.said())
        inAuto.noTouch()
    }

    @Test
    fun `the reasons of the app itself - too slow, no event and no picture keep the word, and a Stop and everything that the app did not see take it away`() {
        fun own(what: String, kept: Boolean, vararg answers: Pair<String, String>, set: Rig.() -> Unit = {}) {
            val rig = script(*word, "session/wave" to STEPPED, *answers, "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") {
                set()
                run(start(), plan, *auto, { v ->
                    assertEquals("$what: ${v.text}", listOf(Phase.IDLE, !kept), listOf(v.phase, v.dropped))
                    Tap.Auto
                })
            }
            assertEquals(what, listOf("unknown", "unknown", if (kept) "unknown" else null), rig.said())
        }
        val go = arrayOf("plan" to PLANNED, "ticket" to TICKET, "confirm" to GO_ON)
        own("no event was injected (NO TOUCH)", true, *go, "result" to NOT_SENT) { played = { Played.NotSent("x") } }
        own("too slow", true, "plan" to PLANNED, "ticket" to TICKET) {
            val good = picture
            picture = { i -> if (views.last().phase == Phase.CHECKING) clock.pass(60_000); good(i) }
        }
        own("no picture", true) {
            val good = picture
            picture = { i -> if (i == 2) throw java.io.IOException("the helper is gone") else good(i) }
        }
        own("Stop while the plan waits (decision 7: after a Stop the user can play by hand)", false, "plan" to "...")
        own("the phone does not show the game", false) {
            val good = phone
            var first = true
            onView = { phone = if (it.phase == Phase.PLANNING && it.auto && first) Device(true, false, "1080x2340").also { first = false } else good }
        }
        own("the PC does not answer", false, "plan" to "!")
        own("the PC does not take the request", false, "plan" to "400{\"error\":\"no\"}")
        own("an answer that is not valid", false, "plan" to "{}")
        own("a fault in the app", false, "plan" to PLANNED) {
            var first = true
            onView = { if (it.phase == Phase.CHECKING && first) throw IllegalStateException().also { first = false } }
        }
    }

    @Test
    fun `a new session has no word about the enemy - its first Auto says nothing, and the old word never comes back`() {
        // review 132, Low: the code was right, and no test failed without it
        val rig = script(*word, "session/start" to START, "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") { run(start(), plan, enemy, yes, start(), autoKey) }
        assertEquals(listOf("unknown", null), rig.said())
        assertFalse("a new session is no doubt: there is nothing to say", rig.views.any { it.dropped })
    }

    @Test
    fun `Next wave from rest - the user ended the wave by hand, and the first Auto of the next wave says nothing about the enemy`() {
        // the wave did not change by a move of the app, so nothing took the word away before the step
        val second = { text: String -> text.replace("\"wave\": 1", "\"wave\": 2").also { check(it != text) } }
        val rig = script(*word, "session/wave" to second(WAVE), "session/wave" to second(STEPPED), "plan" to GONE, "session/stop" to "{}") { run(start(), plan, enemy, yes, next, yes, autoKey) }
        assertEquals(listOf("unknown", null, null), rig.said())
        assertEquals(2, rig.last.wave)
    }

    // ---- work order 137: the second live frame, the texts of the answers, a kind without a live proof, Stop

    private fun ticket(n: Int) = """{"ticket":"t$n"}"""

    /**
     * The refusal of live picture number [n] in auto-wave with the wish for another one, in the form of `_refused` and `_again` in bridge/core.py: `refused` with [code] and the hint [hint], `auto`
     * stopped, and `again` with the reason [look] and the count [n] of [of] ([count]: another count, or null for none).
     */
    private fun again(n: Int, of: Int = 5, code: String = "wave_not_same", look: String = "bar_hidden", hint: String = "fresh_frame", count: String? = "\"try\":$n,\"of\":$of"): String {
        val wish = listOfNotNull("\"code\":\"$look\"", "\"phone\":\"The service looks again: $look.\"", "\"after_ms\":400", count).joinToString(",")
        return """{"go":false,"refused":{"code":"$code","phone":"The answer says $code.","text":"x","cells":[],"again":"$hint"},"auto":{"may_continue":false,"reason":"confirm was refused: $code","code":"$code","phone":"The answer says $code."},"again":{$wish}}"""
    }

    /** The answers up to the first live picture of an auto turn. The taps: `start(), plan, *auto`. */
    private val toLive get() = arrayOf(*word, "session/wave" to STEPPED, "plan" to PLANNED, "ticket" to ticket(1))

    @Test
    fun `auto - the service refuses a live picture and asks for another one - a new ticket, a new picture, and the touch only after the GO for the newest one`() {
        val goes = SAME.replace("\"auto\": null", GOES)
        val shown = ArrayList<Pair<String?, Int>>() // each view of CHECKING: the short text of the service, and the touches so far
        val rig = script(
            *toLive, "confirm" to again(1), "ticket" to ticket(2), "confirm" to again(2, look = "picture_moves"), "ticket" to ticket(3), "confirm" to GO_ON,
            "result" to goes, "plan" to GONE, "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}",
        ) {
            onView = { if (it.phase == Phase.CHECKING) shown += it.said to plays.size }
            run(start(), plan, *auto, { v ->
                assertEquals("the GO for the newest picture says that the enemy is the one of the plan: the word still counts", listOf(Phase.IDLE, "plan_gone", false), listOf(v.phase, v.code, v.dropped))
                Tap.Auto
            })
        }
        assertEquals(1, rig.plays.size)
        assertEquals("the bar says why the app looks again, and nothing is played before the GO", listOf(null to 0, "The service looks again: bar_hidden." to 0, "The service looks again: picture_moves." to 0), shown)
        val confirms = rig.service.seen.filter { it.call == "confirm" }
        assertEquals("each live picture has its own ticket", listOf("t1", "t2", "t3"), confirms.map { it.fields["ticket"] })
        assertEquals("and each one is a new picture", 3, confirms.map { it.frames.single().toList() }.toSet().size)
        val first = rig.service.calls.indexOf("confirm")
        assertEquals(listOf("confirm", "ticket", "confirm", "ticket", "confirm", "result"), rig.service.calls.subList(first, first + 6))
        assertEquals("the app waits the time that the service names, then it asks for the new ticket", listOf(400L, 400L), listOf(times[first + 1] - times[first], times[first + 3] - times[first + 2]))
        assertEquals(listOf("unknown", "unknown", "unknown"), rig.said())
        assertTrue("no view of the turn says that the word is gone", rig.views.none { it.dropped })
    }

    @Test
    fun `auto - a wish for another live picture is followed only inside the bounds of the service - each other refusal ends auto, as before`() {
        val cases = mapOf(
            "the refusal does not say fresh_frame" to again(1, hint = "look"), "the refusal wants a new plan" to again(1, hint = "new_plan"),
            "a reason that this app does not know" to again(1, look = "glow_moves"), "the reason of a result, not of a confirm" to again(1, look = "board_moves"),
            "the count of the service is not the count of the app" to again(2), "the count of the service is far ahead" to again(5),
            "this was the last try" to again(1, of = 1), "more tries than a plan can have" to again(1, of = 6), "no number of tries" to again(1, count = null),
        )
        for ((what, refusal) in cases) {
            val rig = script(*toLive, "confirm" to refusal, "session/stop" to "{}") { run(start(), plan, *auto) }
            rig.noTouch()
            assertEquals(what, listOf(Phase.IDLE, "wave_not_same", true, "The answer says wave_not_same."), listOf(rig.last.phase, rig.last.code, rig.last.dropped, rig.last.said))
            assertEquals(what, 1, rig.service.calls.count { it == "ticket" })
        }
        // the app counts its own live pictures: a service that says "1 of 5" again and again gets no second try for the same count
        val same = script(*toLive, "confirm" to again(1), "ticket" to ticket(2), "confirm" to again(1), "session/stop" to "{}") { run(start(), plan, *auto) }
        same.noTouch()
        assertEquals(2, same.service.calls.count { it == "ticket" })
        // preview is not changed: a refusal with `fresh_frame` waits for another Go of the user, whatever stands beside it
        val preview = script("session/start" to START, "plan" to PLAN, "ticket" to ticket(1), "confirm" to again(1, code = "capture_too_old", look = "too_old").replace(Regex("\"auto\":\\{.*?}"), "\"auto\":null"), "session/stop" to "{}") {
            run(start(), plan, go)
        }
        preview.noTouch()
        assertEquals(listOf(Phase.READY, "capture_too_old", "The answer says capture_too_old."), listOf(preview.last.phase, preview.last.code, preview.last.said))
        assertNotNull(preview.last.path)
    }

    @Test
    fun `auto - the enemy stays hidden - four wishes, the fifth live picture ends the plan, and a doubt in the chain takes the word away`() {
        val end = """{"go":false,"refused":{"code":"capture_too_old","phone":"The picture was too old.","text":"x","cells":[],"again":"new_plan"},"auto":{"may_continue":false,"reason":"x","code":"capture_too_old","phone":"The picture was too old."}}"""
        fun late(n: Int) = again(n, code = "capture_too_old", look = "too_old")
        // one picture of the chain said "the enemy may be another one", and no GO came after it. The last refusal alone (the time of the PC) would keep the word: the doubt of the chain counts
        val rig = script(
            *toLive, "confirm" to late(1), "ticket" to ticket(2), "confirm" to again(2), "ticket" to ticket(3), "confirm" to late(3), "ticket" to ticket(4), "confirm" to late(4), "ticket" to ticket(5), "confirm" to end,
            "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}",
        ) {
            run(start(), plan, *auto, { v ->
                assertEquals(listOf(Phase.IDLE, "capture_too_old", true, false), listOf(v.phase, v.code, v.dropped, v.auto))
                Tap.Auto
            })
        }
        rig.noTouch()
        assertEquals("five live pictures, and no more", listOf(5, 5), listOf("ticket", "confirm").map { call -> rig.service.calls.count { it == call } })
        assertEquals(listOf("unknown", "unknown", null), rig.said())
        // only the time of the PC was wrong, each time: nothing was said about the enemy, and the word still counts
        val kept = script(*toLive, "confirm" to late(1), "ticket" to ticket(2), "confirm" to end, "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") {
            run(start(), plan, *auto, { v ->
                assertEquals(listOf(Phase.IDLE, "capture_too_old", false), listOf(v.phase, v.code, v.dropped))
                Tap.Auto
            })
        }
        kept.noTouch()
        assertEquals(listOf("unknown", "unknown", "unknown"), kept.said())
    }

    @Test
    fun `auto - while the app waits for another live picture, a Stop, a lost answer and a slow phone end the turn as they end each turn`() {
        // Stop in the wait: no second ticket
        val stopped = script(*toLive, "confirm" to again(1, code = "capture_too_old", look = "too_old"), "session/stop" to "{}") {
            onView = { if (it.phase == Phase.CHECKING && it.said != null) assertTrue(turns.tap(Tap.Stop)) }
            run(start(), plan, *auto)
        }
        stopped.noTouch()
        assertEquals(listOf("Stopped", 1), listOf(stopped.last.text, stopped.service.calls.count { it == "ticket" }))
        // the answer to the second live picture does not come: nobody knows if it was a GO. The service hears `not_sent`, and nothing is played
        val lost = script(*toLive, "confirm" to again(1), "ticket" to ticket(2), "confirm" to "!", "result" to NOT_SENT, "session/stop" to "{}") { run(start(), plan, *auto) }
        lost.noTouch()
        assertEquals(listOf(Phase.IDLE, "no_connection", true), listOf(lost.last.phase, lost.last.code, lost.last.dropped))
        assertEquals(listOf("not_sent"), lost.touches())
        // the second picture takes too long: the 3 s run from the request of ITS ticket. Too slow alone keeps the word; the refusal before it took it away
        val slow = script(*toLive, "confirm" to again(1), "ticket" to ticket(2), "session/stop" to "{}") {
            val good = picture
            picture = { i -> if (views.count { it.phase == Phase.CHECKING } == 2) clock.pass(60_000); good(i) }
            run(start(), plan, *auto)
        }
        slow.noTouch()
        assertEquals(listOf(Phase.IDLE, "too_late", true), listOf(slow.last.phase, slow.last.code, slow.last.dropped))
        // a GO for the second picture that comes back too late for the DOWN is no touch either
        val late = script(*toLive, "confirm" to again(1, code = "capture_too_old", look = "too_old"), "ticket" to ticket(2), "confirm" to GO_ON, "result" to NOT_SENT, "session/stop" to "{}") {
            onView = { if (it.phase == Phase.MOVING) clock.pass(60_000) }
            run(start(), plan, *auto)
        }
        late.noTouch()
        assertEquals(listOf(Phase.IDLE, "too_late", false), listOf(late.last.phase, late.last.code, late.last.dropped))
        // Review 137, L6: the SECOND live picture cannot be taken (the helper is gone). No picture is sent, nothing is owed (no `result`), no touch. "No picture" alone keeps the word; the
        // refusal before it took it away
        val none = script(*toLive, "confirm" to again(1), "ticket" to ticket(2), "session/stop" to "{}") {
            val good = picture
            picture = { i -> if (views.count { it.phase == Phase.CHECKING } == 2) throw java.io.IOException("the helper is gone") else good(i) }
            run(start(), plan, *auto)
        }
        none.noTouch()
        assertEquals(listOf(Phase.IDLE, "no_capture", true, 1), listOf(none.last.phase, none.last.code, none.last.dropped, none.service.calls.count { it == "confirm" }))
        // the same, and only the time of the PC was wrong before: the word still counts
        val kept = script(*toLive, "confirm" to again(1, code = "capture_too_old", look = "too_old"), "ticket" to ticket(2), "session/stop" to "{}") {
            val good = picture
            picture = { i -> if (views.count { it.phase == Phase.CHECKING } == 2) throw java.io.IOException("the helper is gone") else good(i) }
            run(start(), plan, *auto)
        }
        kept.noTouch()
        assertEquals(listOf(Phase.IDLE, "no_capture", false), listOf(kept.last.phase, kept.last.code, kept.last.dropped))
        // the phone does not show the game any more at the second live picture: the picture never leaves the phone, and the app did not see the game: the word is gone
        val away = script(*toLive, "confirm" to again(1, code = "capture_too_old", look = "too_old"), "ticket" to ticket(2), "session/stop" to "{}") {
            val good = phone
            onView = { phone = if (it.phase == Phase.CHECKING && it.said != null) Device(true, false, "1080x2340") else good }
            run(start(), plan, *auto)
        }
        away.noTouch()
        assertEquals(listOf(Phase.IDLE, "phone_state", true, 1), listOf(away.last.phase, away.last.code, away.last.dropped, away.service.calls.count { it == "confirm" }))
    }

    @Test
    fun `the second live frame with the real service - a hidden HP bar on the first live picture, the GO for the second one, and the turns go on`() {
        // record_answers.py, `auto_again`: the first live picture has no readable HP bar (`wave_not_same`, `again: bar_hidden`, try 1 of 5)
        val rig = play("auto_again", start(emptyMap()), plan, *auto, { v ->
            assertEquals(listOf(Phase.CHANGED, "wave_changed", "The wave changed. Read the enemy, then tap Next wave."), listOf(v.phase, v.code, v.said))
            Tap.End
        })
        assertEquals(2, rig.plays.size)
        assertEquals("the first turn has two live pictures", 3, rig.service.calls.count { it == "confirm" })
        assertEquals(listOf("Something is in front of an enemy HP bar. Looking again."), rig.views.filter { it.phase == Phase.CHECKING }.mapNotNull { it.said })
        assertEquals("the word counts for the whole wave", listOf("unknown", "unknown"), rig.said())
        assertEquals("no view before the wave change says that the word is gone", listOf(Phase.CHANGED), rig.views.filter { it.dropped }.map { it.phase })
    }

    @Test
    fun `the second live frame with the real service - the bar stays hidden, the fifth picture ends the plan, and the service asks about the enemy again`() {
        // record_answers.py, `auto_again_end`
        val rig = play("auto_again_end", start(emptyMap()), plan, *auto, { v ->
            assertEquals(listOf(Phase.IDLE, "wave_not_same", "The enemy may be another one. Look at the game.", true), listOf(v.phase, v.code, v.said, v.dropped))
            Tap.Auto
        })
        rig.noTouch()
        assertEquals(5, rig.service.calls.count { it == "confirm" })
        assertEquals(listOf("unknown", "unknown", null), rig.said())
        assertEquals(listOf(Phase.IDLE, "enemy_rule", "unknown"), listOf(rig.last.phase, rig.last.code, rig.last.read?.iconRead))
    }

    @Test
    fun `the second live frame with the real service - the checks of the PC took too long, and the next live picture gets the GO`() {
        // record_answers.py, `auto_again_slow`: `capture_too_old` with `again: too_old`. It says nothing about the game
        val rig = play("auto_again_slow", start(emptyMap()), plan, *auto, { v ->
            assertEquals(Phase.CHANGED, v.phase)
            Tap.End
        })
        assertEquals(listOf(1, 2), listOf(rig.plays.size, rig.service.calls.count { it == "confirm" }))
        assertEquals(listOf("The checks of this picture took too long. Looking again."), rig.views.filter { it.phase == Phase.CHECKING }.mapNotNull { it.said })
    }

    @Test
    fun `the bar gets the short text of each answer - a stop after a move, a wave change, a board that the service still watches, and more pictures for a plan`() {
        val looks = "Something is in front of an enemy HP bar. Looking again."
        fun stops(code: String, phone: String) = "\"auto\": {\"may_continue\": false, \"reason\": \"a text for the log\", \"code\": \"$code\", \"phone\": \"$phone\"}"
        val turn = arrayOf(*word, "session/wave" to STEPPED, "plan" to PLANNED, "ticket" to TICKET, "confirm" to GO_ON)
        // auto stops after a move: the code and the short text of `auto`
        val full = "The enemy HP bar is still full. No damage: tap Auto. A NEW enemy: tap Next wave."
        val stop = script(*turn, "result" to SAME.replace("\"auto\": null", stops("no_damage", full)).replace("\"sub_wave\": \"same\"", "\"sub_wave\": \"unknown\""), "session/stop" to "{}") { run(start(), plan, *auto) }
        assertEquals(listOf(Phase.IDLE, "no_damage", full, true), listOf(stop.last.phase, stop.last.code, stop.last.said, stop.last.dropped))
        // the wave changed
        val next = "The wave changed. Read the enemy, then tap Next wave."
        val changed = script(*turn, "result" to CHANGED.replace("\"auto\": null", stops("wave_changed", next)), "session/stop" to "{}") { run(start(), plan, *auto) }
        assertEquals(listOf(Phase.CHANGED, "wave_changed", next), listOf(changed.last.phase, changed.last.code, changed.last.said))
        // preview has no `auto`: the text of the app, as before
        val preview = script(*opening, "result" to CHANGED, "session/stop" to "{}") { run(start(), plan, go) }
        assertEquals(listOf(Phase.CHANGED, null, null), listOf(preview.last.phase, preview.last.code, preview.last.said))
        assertTrue(preview.last.text, preview.last.text.startsWith("The wave has changed"))
        // an enemy that must be read (the arena): the text of the app, because it names the key Enemy read. The short text of the stop does not know that key
        val read = script(*opening, "result" to READ.replace("\"auto\": null", stops("bar_ended", "An enemy HP bar ended. Look at the enemy, then start Auto again.")), "session/stop" to "{}") { run(start(), plan, go) }
        assertEquals(listOf(Phase.IDLE, null, null), listOf(read.last.phase, read.last.code, read.last.said))
        assertTrue(read.last.text, read.last.text.startsWith("Read the text of the enemy, then tap Enemy read"))
        // the service is not ready with the move and says why: the bar says it while the app watches
        val waits = """{"wave":"unknown","sub_wave":"unknown","settled":false,"board_changed":null,"why":["the enemy is not clear"],"again_ms":400,"again":{"code":"bar_hidden","phone":"$looks","after_ms":400,"try":1,"of":3},"auto":null}"""
        val moves = """{"wave":"unknown","sub_wave":"unknown","settled":false,"board_changed":null,"why":["the screen has not settled"],"again_ms":1050,"again":{"code":"board_moves","phone":"The board still moves.","after_ms":1050},"auto":null}"""
        val quiet = moves.replace(Regex("\"again\":\\{.*?},"), "").also { check(it != moves) } // a service that does not say why
        val watched = script(*opening, "result" to quiet, "result" to moves, "result" to waits, "result" to waits, "result" to SAME, "plan" to PLAN, "session/stop" to "{}") { run(start(), plan, go) }
        assertEquals(listOf("Watching the board" to null, "The board still moves." to "The board still moves.", looks to looks), watched.views.filter { it.phase == Phase.WATCHING }.map { it.text to it.said })
        // the service wants more pictures for a plan because something hides an enemy HP bar
        val need = """{"need":{"frames":3,"gap_ms":400,"code":"bar_hidden","phone":"$looks","why":"x"},"auto":null}"""
        val more = script("session/start" to START, "plan" to need, "plan" to PLAN, "session/stop" to "{}") { run(start(), plan) }
        assertEquals(listOf("Planning" to null, looks to looks), more.views.filter { it.phase == Phase.PLANNING }.map { it.text to it.said }.distinct())
        assertEquals(listOf(4, Phase.READY), listOf(more.captures, more.last.phase))
    }

    @Test
    fun `a kind of board that no live wave has proven - its name stands in front of the plan before Go, and auto asks for no ticket`() {
        val held = "\"first_live_kind\": \"sticky+lock_glow\", "
        val named = PLAN.replace("\"auto\": null", held + "\"auto\": null").also { check(it != PLAN) }
        // preview: the name is the first thing of the status text, and Go is free
        val preview = script("session/start" to START, "plan" to named, "ticket" to TICKET, "confirm" to GO_ON, "result" to NOT_SENT, "session/stop" to "{}") {
            played = { Played.NotSent("x") }
            run(start(), plan, { v ->
                assertEquals(Phase.READY, v.phase)
                assertTrue(v.text, v.text.startsWith("First live use (sticky+lock_glow): look at the path before Go. ${v.plan!!.combos} combos, first ${v.plan!!.firstCombos}"))
                Tap.Go(v.plan!!.id)
            })
        }
        assertEquals("sticky+lock_glow", preview.views.first { it.phase == Phase.READY }.plan!!.firstLiveKind)
        // auto, the service of today: it holds the turn itself (`may_continue: false`, the code `first_live_kind`). No ticket, and no second plan by itself
        val phone = "A rare kind of board. Look at the path and tap Go yourself."
        val stops = "\"auto\": {\"may_continue\": false, \"reason\": \"first_live_kind: sticky+lock_glow: this board has sticky runes\", \"code\": \"first_live_kind\", \"phone\": \"$phone\"}"
        for ((what, says) in mapOf("the service holds the turn" to stops, "a service that would go on" to GOES)) {
            val rig = script(*word, "session/wave" to STEPPED, "plan" to CALM.replace("\"auto\": null", held + says), "session/stop" to "{}") { run(start(), plan, *auto) }
            rig.noTouch()
            assertEquals(what, listOf(Phase.IDLE, "first_live_kind", true, false, true), listOf(rig.last.phase, rig.last.code, rig.last.look, rig.last.auto, rig.last.dropped))
            assertEquals(what, "plan", rig.service.calls[rig.service.calls.size - 2]) // no ticket, and the app does not ask again
            if (says == stops) assertEquals(phone, rig.last.said) else assertTrue(rig.last.text, rig.last.text.startsWith("First live use (sticky+lock_glow): auto does not play this board"))
        }
        // a name that is no name of a kind is no plan
        val odd = script("session/start" to START, "plan" to PLAN.replace("\"auto\": null", "\"first_live_kind\": \"Sticky runes!\", \"auto\": null"), "session/stop" to "{}") { run(start(), plan) }
        assertEquals(listOf(Phase.IDLE, "broken_answer"), listOf(odd.last.phase, odd.last.code))
    }

    @Test
    fun `a kind without a live proof with the real service - auto holds the turn, the user goes to preview, sees the name and taps Go`() {
        // record_answers.py, `first_live`: a board with locked runes (bridge/test_first_live.py)
        val rig = play("first_live", start(emptyMap()), plan, *auto, { v ->
            assertEquals(listOf(Phase.IDLE, "first_live_kind", "A rare kind of board. Look at the path and tap Go yourself.", true), listOf(v.phase, v.code, v.said, v.dropped))
            Tap.Plan // the way back to preview is a wave step
        }, { v ->
            assertEquals(Phase.READY, v.phase)
            assertTrue(v.text, v.text.startsWith("First live use (lock_glow): look at the path before Go. "))
            Tap.Go(v.plan!!.id)
        }) {
            played = { Played.NotSent("x") } // the recording ends at the GO
        }
        assertEquals("the GO of the user came, and the finger of this test injected nothing", listOf("not_sent"), rig.touches())
        assertEquals("one ticket: the one of the user's Go", 1, rig.service.calls.count { it == "ticket" })
        assertEquals("the stop took the word away, so the step back to preview does not say it", listOf("unknown", "unknown", null), rig.said())
    }

    @Test
    fun `a kind that has its live proof with the real service - the answer names no kind, and auto plays the board`() {
        // record_answers.py, `proven_kind` (work order 174): a board with the no-entry sign, in auto. Nobody taps Go
        val rig = play("proven_kind", start(emptyMap()), plan, *auto) {
            played = { Played.NotSent("x") } // the recording ends at the GO
        }
        assertEquals("the app asked for the ticket by itself, and the GO came", listOf("ticket", "confirm", "result"), rig.service.calls.filter { it in setOf("ticket", "confirm", "result") })
        assertEquals(listOf("not_sent"), rig.touches())
        assertTrue("no text about a first live use", rig.views.none { it.code == "first_live_kind" || "irst live use" in it.text })
    }

    @Test
    fun `Stop takes the word about the enemy away - the user can play by hand after it, and the next Auto says nothing about the enemy`() {
        // Work order 137, decision 7. Before it, the word stayed after Stop, and only Close overlay took it away when the same enemy had another HP bar after a move of the hand.
        // Stop on a path that waits for Go
        val ready = script(*word, "plan" to CALM, "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") {
            run(start(), plan, enemy, yes, plan, stop, { v ->
                assertEquals(listOf(Phase.IDLE, "Stopped", true, null), listOf(v.phase, v.text, v.dropped, v.read))
                Tap.Auto
            })
        }
        assertEquals(listOf("unknown", null), ready.said())
        // Stop on a question
        val asking = script(*word, "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") {
            run(start(), plan, enemy, yes, next, stop, { v ->
                assertEquals(listOf(Phase.IDLE, "Stopped", true), listOf(v.phase, v.text, v.dropped))
                Tap.Auto
            })
        }
        assertEquals(listOf("unknown", null), asking.said())
        // Stop while auto plays: after the judgement of the move, also when the service would go on
        val moving = script(*word, "session/wave" to STEPPED, "plan" to PLANNED, "ticket" to TICKET, "confirm" to GO_ON, "result" to SAME.replace("\"auto\": null", GOES), "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") {
            val good = played
            played = { turns.tap(Tap.Stop); good(it) }
            run(start(), plan, *auto, { v ->
                assertEquals(listOf(Phase.IDLE, "Stopped", true), listOf(v.phase, v.text, v.dropped))
                Tap.Auto
            })
        }
        assertEquals(listOf(1, listOf("unknown", "unknown", null)), listOf(moving.plays.size, moving.said()))
        // a Stop without a word of the user says nothing about the enemy
        val none = script("session/start" to START, "plan" to PLAN, "session/stop" to "{}") { run(start(), plan, stop) }
        assertEquals(listOf("Stopped", false), listOf(none.last.text, none.views.any { it.dropped }))
        // after the Stop the service can still have the word: the tap on Plan makes a wave step first, so that the service forgets it too, and its plan asks again
        val plans = script(*word, "plan" to CALM, "session/wave" to WAVE, "plan" to PLAN, "session/stop" to "{}") { run(start(), plan, enemy, yes, plan, stop, plan) }
        assertEquals(listOf(listOf("unknown", null), Phase.READY, "unknown"), listOf(plans.said(), plans.last.phase, plans.last.read?.iconRead))
    }

    // ---- review 137: Stop at rest (M1), a Stop that no call saw (L1), a stop of auto in a plan or a wave step (L2)

    @Test
    fun `Stop at rest - one tap takes a stored word about the enemy away and sends nothing, a second tap does nothing, and without a word the key is dead`() {
        // Review 137, M1. At rest (IDLE) a stored "no rule" waits: directly after "Enemy read: no rule", and after each stop that keeps it. A user who then plays a move or a skill by hand
        // needs one tap to take the word away. Before, Stop was dead there, and the way was Plan, then Stop.
        var before = emptyList<Int>() // the calls, the pictures and the touches when Stop is tapped
        fun Rig.counts() = listOf(service.calls.size, captures, plays.size)
        // (1) directly after the answer of the user
        val rig = script(*word, "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") {
            run(start(), plan, enemy, yes, { v ->
                assertEquals(listOf(Phase.IDLE, "Wave 1. Enemy read: no rule", true, false), listOf(v.phase, v.text, v.word, v.dropped))
                assertTrue("Stop is alive at rest while the word is stored", v.takes(Button.STOP))
                before = counts()
                Tap.Stop
            }, { v ->
                assertEquals("it stopped, and the word is gone", listOf(Phase.IDLE, "Stopped", true, false, false), listOf(v.phase, v.text, v.dropped, v.word, v.look))
                assertEquals("no busy view between the tap and this one", "Wave 1. Enemy read: no rule", views[views.size - 2].text)
                assertEquals("no call to the PC, no picture, nothing for the finger", before, counts())
                assertFalse(v.takes(Button.STOP))
                assertFalse("a second tap does nothing: the key is dead again", turns.tap(Tap.Stop))
                assertEquals(before, counts())
                Tap.Auto
            })
        }
        assertEquals("the step of the next Auto says nothing about the enemy: the service forgets the word too", listOf("unknown", null), rig.said())
        assertEquals("the second tap made no view", 1, rig.views.count { it.text == "Stopped" })
        rig.noTouch()
        // (2) after a stop that keeps the word (the plan is gone at the PC: nothing about the enemy)
        val kept = script(*word, "session/wave" to STEPPED, "plan" to GONE, "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") {
            run(start(), plan, *auto, { v ->
                assertEquals(listOf(Phase.IDLE, "plan_gone", true, false), listOf(v.phase, v.code, v.word, v.dropped))
                before = counts()
                Tap.Stop
            }, { v ->
                // Work order 150, point 6 (review 137, N1): the reason of the stop stays on the bar. Before, the view was "Stopped" here, and the reason was in logcat only.
                val had = views[views.size - 2]
                assertEquals(listOf(Phase.IDLE, had.text, "plan_gone", had.said, had.look, true, false, before), listOf(v.phase, v.text, v.code, v.said, v.look, v.dropped, v.word, counts()))
                assertFalse(turns.tap(Tap.Stop))
                Tap.Auto
            })
        }
        assertEquals(listOf("unknown", "unknown", null), kept.said())
        assertTrue("a view that names its reason keeps it after a Stop at rest", kept.views.none { it.text == "Stopped" })
        // (3) no word was ever said: Stop is dead at rest, as before this order
        val none = script("session/start" to START, "session/stop" to "{}") {
            run(start(), { v ->
                assertEquals(listOf(Phase.IDLE, false, false), listOf(v.phase, v.word, v.takes(Button.STOP)))
                assertFalse("no word: Stop does not count at rest", turns.tap(Tap.Stop))
                Tap.End
            })
        }
        assertEquals(listOf(Phase.OFF, Phase.STARTING, Phase.IDLE, Phase.CLOSED), none.phases)
        assertTrue(none.views.none { it.text == "Stopped" || it.dropped })
        // (4) the word is gone already (the enemy may be another one): Stop is dead again. And in UNSURE and CHANGED, where no word can be
        val refused = """{"refused":{"code":"wave_not_same","phone":"x","text":"x","cells":[],"again":"look"},"auto":{"may_continue":false,"reason":"x"}}"""
        val gone = script(*word, "session/wave" to STEPPED, "plan" to refused, "session/stop" to "{}") {
            run(start(), plan, *auto, { v ->
                assertEquals(listOf(Phase.IDLE, "wave_not_same", true, false), listOf(v.phase, v.code, v.dropped, v.word))
                assertFalse(turns.tap(Tap.Stop))
                Tap.End
            })
        }
        assertTrue(gone.views.none { it.text == "Stopped" })
        for (result in listOf(CHANGED, SAME.replace("\"wave\": \"same\"", "\"wave\": \"unknown\""))) {
            val closed = script(*word, "plan" to CALM, "ticket" to TICKET, "confirm" to GO_ON, "result" to result, "session/stop" to "{}") {
                run(start(), plan, enemy, yes, plan, go, { v ->
                    assertEquals(listOf(true, false, false), listOf(v.phase in setOf(Phase.CHANGED, Phase.UNSURE), v.word, v.takes(Button.STOP)))
                    assertFalse("${v.phase}", turns.tap(Tap.Stop))
                    Tap.End
                })
            }
            assertTrue(closed.last.dropped)
        }
    }

    @Test
    fun `a Stop that no call of the worker saw is a Stop all the same - the word about the enemy is gone at the next rest`() {
        // Review 137, L1. Stop does not cut the step to the next wave (nobody would know if it was done). Here the PC refuses that step with a code that keeps the word. Before, the rest only
        // cleared the flag of the Stop: the bar did not say that the word is gone, the key was dead, and the next Auto said the old word for an enemy that the user can have changed by hand.
        val busy = """{"refused":{"code":"busy","phone":"The PC is still busy.","text":"x","cells":[],"again":"look"},"auto":null}"""
        val rig = script(*word, "session/wave" to busy, "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") {
            var steps = 0
            onView = { if (it.phase == Phase.STEPPING && ++steps == 2) assertTrue(turns.tap(Tap.Stop)) } // the second step is the one to the next wave
            run(start(), plan, enemy, yes, next, yes, { v ->
                assertEquals("the refusal of the step, and the Stop took the word away", listOf(Phase.IDLE, "busy", true, false), listOf(v.phase, v.code, v.dropped, v.word))
                assertFalse("the Stop was used up: it does not wait for the next thing that the app does", turns.tap(Tap.Stop))
                Tap.Auto
            })
        }
        assertEquals("the word, the step that was refused, and an Auto that says nothing about the enemy", listOf("unknown", null, null), rig.said())
        assertEquals(listOf("same", "next", "same"), rig.service.seen.filter { it.call == "session/wave" }.map { it.fields["step"] })
        rig.noTouch()
    }

    @Test
    fun `auto - a plan or a wave step that stops auto takes the word about the enemy away, also when its code keeps the word before a touch`() {
        // Review 137, L2. The service can put each of its refusal codes into `auto.code` of a plan or of a wave step (`_refused` in bridge/core.py). The list KEPT is for a refusal: a stop of
        // auto with such a code is not that refusal, and its reason is not known. The service of today sends only `first_live_kind` there.
        for (code in listOf("capture_too_old", "plan_gone", "busy", "no_alternative", "not_sent")) {
            val stops = "\"auto\": {\"may_continue\": false, \"reason\": \"x\", \"code\": \"$code\", \"phone\": \"The stop says $code.\"}"
            val held = mapOf(
                "a plan" to arrayOf("session/wave" to STEPPED, "plan" to PLANNED.replace(GOES, stops).also { check(stops in it) }),
                "a wave step" to arrayOf("session/wave" to STEPPED.replace(GOES, stops).also { check(stops in it) }),
            )
            for ((what, answers) in held) {
                val rig = script(*word, *answers, "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") {
                    run(start(), plan, *auto, { v ->
                        assertEquals("$what stops auto with $code", listOf(Phase.IDLE, code, "The stop says $code.", true, false, false), listOf(v.phase, v.code, v.said, v.dropped, v.word, v.auto))
                        Tap.Auto
                    })
                }
                assertEquals("$what stops auto with $code", listOf("unknown", "unknown", null), rig.said())
                rig.noTouch()
            }
        }
    }

    // ---- work order 150: the fold of the bar

    /** Each tap that a key of the bar can send, and a Fold. */
    private fun everyTap(v: View) = listOf(
        Tap.Start(Settings()), Tap.Plan, Tap.Go(v.plan?.id ?: ""), Tap.Replan(v.plan?.id ?: ""), Tap.Auto, Tap.Wave(WaveStep(true)), Tap.Wave(WaveStep(false)), Tap.Enemy, Tap.Yes, Tap.No, Tap.Stop, Tap.Fold,
        Tap.Rules, Tap.Mark("--first-wave-no", "f"), Tap.Use(emptyMap()), Tap.Clear, Tap.Back, // work order 153
    )

    private fun Rig.counts() = listOf(service.calls.size, captures, plays.size)

    @Test
    fun `the fold - from the Fold to the view of the Unfold no tap counts but the handle and End, nothing is sent, and the unfold brings the view back and starts nothing`() {
        var before = emptyList<Int>()
        val rig = script("session/start" to START, "plan" to CALM, "session/stop" to "{}") {
            onView = { v -> if (v.phase !in Rig.WAITING || v.phase == Phase.READY) assertFalse("Fold in ${v.phase}", turns.tap(Tap.Fold)) }
            run(start(), { v ->
                assertEquals(listOf(Phase.IDLE, "Wave 1", false), listOf(v.phase, v.text, v.folded))
                assertTrue("the key Fold is alive at rest", v.takes(Button.FOLD))
                assertFalse("no handle, no unfold", turns.tap(Tap.Unfold))
                before = counts()
                Tap.Fold
            }, { v ->
                assertEquals("the view of the fold: the same phase and text, folded", listOf(Phase.IDLE, "Wave 1", true, false, null), listOf(v.phase, v.text, v.folded, v.dropped, v.path))
                assertEquals("no busy view between the tap and this one", "Wave 1", views[views.size - 2].text)
                for (tap in everyTap(v)) assertFalse("${tap.button} while the bar is folded", turns.tap(tap))
                assertEquals("no call to the PC, no picture, nothing for the finger", before, counts())
                Tap.Unfold
            }, { v ->
                assertEquals("the view that the bar had", listOf(Phase.IDLE, "Wave 1", false, false, false), listOf(v.phase, v.text, v.folded, v.dropped, v.look))
                assertEquals("the unfold starts nothing", before, counts())
                assertFalse("the handle is gone: a second tap on its place is nothing", turns.tap(Tap.Unfold))
                Tap.Plan // the keys count again
            }, { v ->
                assertEquals(listOf(Phase.READY, false), listOf(v.phase, v.takes(Button.FOLD))) // a path waits for Go: Stop first
                Tap.End
            })
        }
        assertEquals(listOf(Phase.OFF, Phase.STARTING, Phase.IDLE, Phase.PLANNING, Phase.READY, Phase.CLOSED), rig.phases)
        assertEquals("one view of the fold", 1, rig.views.count { it.folded })
        rig.noTouch()
    }

    @Test
    fun `the fold is a Stop too - the word about the enemy is gone, the unfold says so, and the next Auto does not say it again`() {
        var before = emptyList<Int>()
        // (1) the view is the answer itself: its text would say the opposite, so the unfold has the plain text of a rest
        val rig = script(*word, "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") {
            run(start(), plan, enemy, yes, { v ->
                assertEquals(listOf(Phase.IDLE, "Wave 1. Enemy read: no rule", true, false), listOf(v.phase, v.text, v.word, v.dropped))
                before = counts()
                Tap.Fold
            }, { v ->
                assertEquals("folded: the word is gone, and no bar can say it yet", listOf(Phase.IDLE, true, false, false), listOf(v.phase, v.folded, v.word, v.dropped))
                assertFalse("Stop does not count while the bar is folded", turns.tap(Tap.Stop))
                Tap.Unfold
            }, { v ->
                assertEquals("the bar is back, and it says that the word is gone", listOf(Phase.IDLE, "Wave 1", false, true, false, before), listOf(v.phase, v.text, v.folded, v.dropped, v.word, counts()))
                assertFalse("no word: Stop is dead at rest", v.takes(Button.STOP))
                Tap.Auto
            })
        }
        assertEquals("the step of the next Auto says nothing about the enemy", listOf("unknown", null), rig.said())
        rig.noTouch()
        // (2) a view that names a reason keeps its text, its code and its colour through the fold
        val kept = script(*word, "session/wave" to STEPPED, "plan" to GONE, "session/stop" to "{}") {
            run(start(), plan, *auto, { v ->
                assertEquals(listOf(Phase.IDLE, "plan_gone", true), listOf(v.phase, v.code, v.word))
                Tap.Fold
            }, { _ -> Tap.Unfold }, { v ->
                val had = views[views.size - 3]
                assertEquals(listOf(Phase.IDLE, had.text, "plan_gone", had.said, had.look, false, true, false), listOf(v.phase, v.text, v.code, v.said, v.look, v.folded, v.dropped, v.word))
                Tap.End
            })
        }
        assertEquals(listOf("unknown", "unknown"), kept.said())
        // (3) no word: the unfold says nothing about the enemy
        val none = script("session/start" to START, "session/stop" to "{}") { run(start(), { _ -> Tap.Fold }, { _ -> Tap.Unfold }) }
        assertTrue(none.views.none { it.dropped })
    }

    @Test
    fun `the fold in each phase of rest - without a session, after a wave change and after a move that nobody judged - the same phase, text and colour come back`() {
        // no session: nothing was ever sent, and nothing is sent
        val off = script {
            run({ v ->
                assertEquals(listOf(Phase.OFF, true), listOf(v.phase, v.takes(Button.FOLD)))
                Tap.Fold
            }, { v ->
                assertEquals(listOf(Phase.OFF, true), listOf(v.phase, v.folded))
                assertFalse("no Start from a folded bar", turns.tap(Tap.Start(Settings())))
                Tap.Unfold
            }, { v ->
                assertEquals(listOf(Phase.OFF, "Not connected", false), listOf(v.phase, v.text, v.folded))
                Tap.End
            })
        }
        assertEquals(listOf(Phase.OFF, Phase.CLOSED), off.phases)
        for (result in listOf(CHANGED, SAME.replace("\"wave\": \"same\"", "\"wave\": \"unknown\""))) {
            var before = emptyList<Int>()
            val closed = script(*word, "plan" to CALM, "ticket" to TICKET, "confirm" to GO_ON, "result" to result, "session/stop" to "{}") {
                run(start(), plan, enemy, yes, plan, go, { v ->
                    assertTrue("${v.phase}", v.phase in setOf(Phase.CHANGED, Phase.UNSURE) && v.takes(Button.FOLD))
                    before = counts()
                    Tap.Fold
                }, { v ->
                    for (tap in everyTap(v)) assertFalse("${tap.button} while the bar is folded", turns.tap(tap))
                    Tap.Unfold
                }, { v ->
                    val had = views[views.size - 3]
                    assertEquals(listOf(had.phase, had.text, had.code, had.look, had.dropped, false, before), listOf(v.phase, v.text, v.code, v.look, v.dropped, v.folded, counts()))
                    Tap.End
                })
            }
            assertEquals("one move, before the fold", 1, closed.plays.size)
        }
    }

    @Test
    fun `the fold and another tap - a tap that waits for the worker wins against a Fold, a Stop wins against a Fold, and nothing wins against a Fold that the worker has`() {
        // (1) Plan was tapped, and the worker has not taken it yet: the Fold is refused, and the plan is made with the bar on the screen
        var tried = false
        val plans = script("session/start" to START, "plan" to CALM, "session/stop" to "{}") {
            afterTap = { v ->
                if (v.phase == Phase.IDLE && !tried) {
                    tried = true
                    assertFalse("Plan waits for the worker: no Fold", turns.tap(Tap.Fold))
                }
            }
            run(start(), plan)
        }
        assertTrue(tried && plans.views.none { it.folded })
        // (2) a Fold waits for the worker: no other key counts, and the next view is the fold
        tried = false
        val folds = script("session/start" to START, "session/stop" to "{}") {
            afterTap = { v ->
                if (v.phase == Phase.IDLE && !v.folded && !tried) {
                    tried = true
                    for (tap in everyTap(v) - Tap.Stop) assertFalse("${tap.button} beside a Fold", turns.tap(tap))
                }
            }
            run(start(), { _ -> Tap.Fold })
        }
        assertTrue(tried)
        assertEquals("the fold, then End from the folded bar: the session is closed", listOf(true, Phase.CLOSED), listOf(folds.last.folded, folds.views.last().phase))
        // (3) a Stop at rest beside a Fold (the word about the enemy is stored): the Stop wins, the bar stays, and the word is gone
        tried = false
        val stops = script(*word, "session/stop" to "{}") {
            afterTap = { v ->
                if (v.phase == Phase.IDLE && v.word && !tried) {
                    tried = true
                    assertTrue(turns.tap(Tap.Stop))
                }
            }
            run(start(), plan, enemy, yes, { _ -> Tap.Fold })
        }
        assertTrue(tried)
        assertEquals(listOf(Phase.IDLE, "Stopped", false, true, false), stops.last.let { listOf(it.phase, it.text, it.folded, it.dropped, it.word) })
        assertTrue(stops.views.none { it.folded })
    }

    // ---- what the service must still hear (a result that did not arrive), and the wave steps

    /** A service that gives these answers in this order, and no other call may come. "!" = it dies. "..." = it never answers, and the user taps Stop when the call has come. */
    private fun script(vararg answers: Pair<String, String>, use: Rig.() -> Unit): Rig {
        lateinit var made: Rig
        times.clear()
        made = Rig { i, r ->
            times += made.clock.now()
            val (call, body) = answers.getOrElse(i) { "nothing" to "!" }
            if (call != r.call) errors += "call $i: ${r.call}, not $call"
            when {
                body == "!" -> Act.Die
                body == "..." -> Act.Silence.also { made.turns.tap(Tap.Stop) }
                body.startsWith("400") -> Act.Answer(400, body.drop(3))
                else -> Act.Answer(200, body)
            }
        }
        return made.use { rig ->
            rig.use()
            assertEquals(emptyList<String>(), errors)
            assertEquals(answers.map { it.first }, rig.service.calls)
            rig
        }
    }

    /** The time of the test clock at each call of the last [script]. */
    private val times = java.util.Collections.synchronizedList(ArrayList<Long>())

    private val opening = arrayOf("session/start" to START, "plan" to PLAN, "ticket" to TICKET, "confirm" to GO_ON)

    /** The answers to [start], [plan], Enemy read and its key: after them the user has said "no rule" for the icon of wave 1, and the service is in preview. The taps: `start(), plan, enemy, yes`. */
    private val word = arrayOf("session/start" to START, "plan" to PLAN, "session/wave" to WAVE)
    private fun Rig.touches() = service.seen.filter { it.call == "result" }.map { it.fields["touch"] }

    @Test
    fun `a lost result - the user looks and says that it is still this wave, then the result goes again with a new picture`() {
        val rig = script(*opening, "result" to "!", "result" to WAIT, "result" to SAME, "session/wave" to WAVE, "plan" to PLAN, "session/stop" to "{}") {
            run(start(), plan, go, { v ->
                assertEquals(listOf(Phase.UNSURE, true), listOf(v.phase, v.look))
                Tap.Plan
            }, yes)
        }
        assertEquals(1, rig.plays.size)
        assertEquals(listOf("sent", "sent", "sent"), rig.touches())
        assertEquals(3, rig.service.seen.filter { it.call == "result" }.map { it.frames.single().toList() }.toSet().size)
        assertEquals(Phase.READY, rig.last.phase)
    }

    @Test
    fun `a lost result - what the late judgement closes stays closed`() {
        for ((said, phase) in listOf(CHANGED to Phase.CHANGED, SAME.replace("\"wave\": \"same\"", "\"wave\": \"unknown\"") to Phase.UNSURE, OVER to Phase.OVER, READ to Phase.IDLE, GONE to Phase.UNSURE)) for (tap in listOf(plan, autoKey)) {
            val rig = script(*opening, "result" to "!", "result" to said, "session/stop" to "{}") { run(start(), plan, go, tap, yes) }
            assertEquals(1, rig.plays.size)
            assertEquals(phase, rig.last.phase)
            assertTrue(rig.last.look || phase == Phase.CHANGED || phase == Phase.OVER)
        }
    }

    @Test
    fun `a lost result - no wave step before the judgement`() {
        val step = WAVE.replace("\"wave\": 1", "\"wave\": 2")
        val rig = script(*opening, "result" to "!", "result" to CHANGED, "session/wave" to step, "session/stop" to "{}") { run(start(), plan, go, next, yes) }
        assertEquals(listOf(Phase.IDLE, 2), listOf(rig.last.phase, rig.last.wave))
        script(*opening, "result" to "!", "result" to "!", "session/stop" to "{}") { run(start(), plan, go, next, yes) } // still not judged: no step
        // the user says "still this wave", the pictures say it is another one
        assertEquals(Phase.CHANGED, script(*opening, "result" to "!", "result" to CHANGED, "session/stop" to "{}") { run(start(), plan, go, wave(WaveStep(false)), yes) }.last.phase)
    }

    /** Every way to lose the result of a move that was played: what the service said, and the taps until nobody can judge it any more. */
    private val lost = listOf(
        listOf("result" to "!", "result" to GONE) to listOf(plan, yes), listOf("result" to "!", "result" to GONE) to listOf(autoKey, yes), listOf("result" to GONE) to emptyList(),
        listOf("result" to SAME.replace("\"wave\": \"same\"", "\"wave\": \"unknown\"")) to emptyList(), listOf("result" to SAME.replace("\"settled\": true", "\"settled\": false")) to emptyList(),
    )

    @Test
    fun `an unknown result closes the wave - Plan and Auto only ask, and No, Stop and a second tap send nothing`() {
        for ((answers, before) in lost) for (tap in listOf(plan, autoKey)) for (answer in listOf(no, stop)) {
            val rig = script(*opening, *answers.toTypedArray(), "session/stop" to "{}") { run(start(), plan, go, *before.toTypedArray(), tap, answer, tap, answer) }
            assertEquals(1, rig.plays.size)
            val end = rig.views.dropLast(1).takeLast(5)
            assertEquals(listOf(Phase.UNSURE, Phase.ASKING, Phase.UNSURE, Phase.ASKING, Phase.UNSURE), end.map { it.phase })
            assertTrue(end.all { !it.auto && it.plan == null } && end.filter { it.phase == Phase.UNSURE }.all { it.look })
            assertTrue(end[1].text, end[1].text.startsWith("Still wave 1?") && end[1].look) // the question of UNSURE says "look"
        }
    }

    @Test
    fun `an unknown result - the step after Yes does not carry the icon of the move before, and a plan follows only the step`() {
        val stepped = STEPPED
        // the user said "no rule", auto, one move, the result is lost and the service has judged it
        val first = arrayOf(*word, "session/wave" to stepped, "plan" to PLANNED, "ticket" to TICKET, "confirm" to GO_ON, "result" to "!", "result" to GONE)
        val user = arrayOf(start(), plan, *auto, autoKey, yes)
        for ((tap, mode) in listOf(autoKey to "auto-wave", plan to "preview")) {
            // the next step dies on its way: nothing after it, and the wave is still not known
            val dead = script(*first, "session/wave" to "!", "session/stop" to "{}") { run(*user, tap, yes) }
            assertEquals(Phase.UNSURE, dead.last.phase)
            assertEquals(1, dead.plays.size)
            // it arrives: one plan, for the wave that the user has just looked at
            val rig = script(*first, "session/wave" to if (mode == "preview") WAVE else stepped, "plan" to if (mode == "preview") PLAN else GONE, "session/stop" to "{}") { run(*user, tap, yes) }
            val steps = rig.service.seen.filter { it.call == "session/wave" }.map { it.fields }
            assertEquals("the word, the same word with Auto, and no word after the unknown result", listOf("unknown", "unknown", null), rig.said())
            assertEquals(listOf("same", mode), listOf(steps[2]["step"], steps[2]["mode"]))
            assertFalse("flags" in steps[2])
            assertTrue("the bar said that the word is gone, one time", rig.views.count { it.dropped } == 1 && rig.views.first { it.dropped }.phase == Phase.UNSURE)
            assertEquals(1, rig.plays.size)
            assertEquals(if (mode == "preview") Phase.READY else Phase.IDLE, rig.last.phase)
        }
        // the user sees another wave
        val rig = script(*first, "session/wave" to WAVE.replace("\"wave\": 1", "\"wave\": 2"), "plan" to PLAN.replace("\"wave\": 1", "\"wave\": 2"), "session/stop" to "{}") { run(*user, next, yes, plan) }
        assertEquals(listOf(Phase.READY, 2), listOf(rig.last.phase, rig.last.wave))
        assertFalse("icon_read" in rig.service.seen.last { it.call == "session/wave" }.fields)
    }

    /** [Rig] checks in every test: no `session/wave` without its own word of the user, and in UNSURE only Yes is one. */
    @Test
    fun `the wave is known - Auto starts at once from IDLE and from READY`() {
        val stepped = WAVE.replace("\"mode\": \"preview\"", "\"mode\": \"auto-wave\"").replace("\"auto\": null", "\"auto\": {\"may_continue\": true, \"reason\": null}")
        for (before in listOf(emptyList(), listOf(plan))) {
            val rig = script("session/start" to START, *before.map { "plan" to PLAN }.toTypedArray(), "session/wave" to stepped, "plan" to GONE, "session/stop" to "{}") { run(start(), *before.toTypedArray(), autoKey) }
            assertFalse(Phase.ASKING in rig.phases)
            assertEquals(listOf("same", "auto-wave"), rig.service.seen.single { it.call == "session/wave" }.fields.let { listOf(it["step"], it["mode"]) })
            rig.noTouch()
        }
    }

    @Test
    fun `an Error in a call does not end the worker, and an interrupt closes it`() {
        val rig = script("session/start" to START, "plan" to PLAN, "session/stop" to "{}") {
            val good = picture
            picture = { i -> if (i == 1) throw OutOfMemoryError("x") else good(i) }
            run(start(), plan, { v ->
                assertEquals(listOf(Phase.IDLE, "Fault in the app: OutOfMemoryError", true), listOf(v.phase, v.text, v.look))
                Tap.Plan
            })
        }
        assertEquals(Phase.READY, rig.last.phase)
        FakeService { i, _ -> Act.Answer(200, if (i == 0) START else "{}") }.use { service ->
            val none = object : FrameSource, TouchPlayer {
                override fun capture() = throw AssertionError()
                override fun device() = throw AssertionError()
                override fun play(events: List<TouchEvent>, downBeforeMs: Long) = throw AssertionError()
            }
            val phases = ArrayList<Phase>()
            lateinit var turns: Turns
            turns = Turns(service.bridge(), none, none, Rig.FakeClock()) { v ->
                phases += v.phase
                if (phases.size == 1) turns.tap(Tap.Start(Settings()))
                if (phases.size == 3) Thread.currentThread().interrupt() // IDLE: the worker goes to wait for a tap with the flag set
            }
            turns.run()
            assertEquals(listOf(Phase.OFF, Phase.STARTING, Phase.IDLE, Phase.IDLE, Phase.CLOSED), phases)
            assertEquals(listOf("session/start", "session/stop"), service.calls)
        }
    }

    @Test
    fun `a fault of the app while the bar is folded - the view of the fault is folded too, so the handle stays and only Unfold and End count`() {
        // Review 150, L2: `Turns.show` gives each view the fold of the moment. The handlers of Fold and Unfold show their views with `again`, which lets nothing out. So the one way to a
        // view of `show` while the bar is folded is a fault outside of a handler: the worker is interrupted while it waits for a tap.
        FakeService { i, _ -> Act.Answer(200, if (i == 0) START else "{}") }.use { service ->
            val none = object : FrameSource, TouchPlayer {
                override fun capture() = throw AssertionError()
                override fun device() = throw AssertionError()
                override fun play(events: List<TouchEvent>, downBeforeMs: Long) = throw AssertionError()
            }
            val views = ArrayList<View>()
            val taps = ArrayList<Boolean>()
            lateinit var turns: Turns
            turns = Turns(service.bridge(), none, none, Rig.FakeClock()) { v ->
                views += v
                when (views.size) {
                    1 -> turns.tap(Tap.Start(Settings()))
                    3 -> taps += turns.tap(Tap.Fold) // IDLE, "Wave 1"
                    4 -> Thread.currentThread().interrupt() // the view of the fold: the worker goes to wait for a tap with the flag set
                    5 -> taps += listOf(turns.tap(Tap.Plan), turns.tap(Tap.Auto), turns.tap(Tap.Stop), turns.tap(Tap.Fold)) // the view of the fault
                }
            }
            turns.run()
            assertEquals(listOf(Phase.OFF, Phase.STARTING, Phase.IDLE, Phase.IDLE, Phase.IDLE, Phase.CLOSED), views.map { it.phase })
            assertEquals("the fold, and then the view of the fault with the fold", listOf(false, false, false, true, true), views.take(5).map { it.folded })
            assertEquals(listOf("Fault in the app: InterruptedException", true), listOf(views[4].text, views[4].look))
            assertEquals("the bar of that view has no key but the handle", listOf(true, true, false, false, false), listOf(Button.UNFOLD, Button.END, Button.PLAN, Button.STOP, Button.FOLD).map { views[4].takes(it) })
            assertEquals("the Fold counted, and no tap of the view of the fault", listOf(true, false, false, false, false), taps)
            assertEquals(listOf("session/start", "session/stop"), service.calls)
        }
    }

    @Test
    fun `a view names a reason by its code, by the short text of the service, or by look alone`() {
        // Review 150, L3: the third part had no test. No view of today has the word of the user with `look` alone; the rule is there so that a brown bar stays brown after a Stop at rest.
        fun view(code: String? = null, look: Boolean = false, said: String? = null) = View(Phase.IDLE, "x", code, emptyList(), look, 1, false, null, said = said, word = true)
        assertEquals(listOf(false, true, true, true), listOf(view().reasoned, view(code = "too_late").reasoned, view(said = "The picture was too old.").reasoned, view(look = true).reasoned))
    }

    @Test
    fun `a Stop cuts the wave step of Auto and of Plan - no plan follows, and nobody knows the mode of the service then`() {
        // Issue #108: a version in which these two steps were not cut passed all tests. The step has no answer here, so without the cut the call ends at its limit (`timeout`)
        fun Rig.stopped(what: String) = { v: View ->
            assertEquals("$what: ${v.text}", listOf(Phase.IDLE, "stopped", false), listOf(v.phase, v.code, v.auto))
            assertEquals(what, "session/wave", service.calls.last())
            Tap.Plan
        }
        fun asks(v: View): Tap = Tap.End.also { assertEquals(listOf(Phase.ASKING, "Still wave 1? Yes makes a plan"), listOf(v.phase, v.text)) }
        lateinit var rig: Rig
        fun silent() = Act.Silence.also { assertTrue(rig.turns.tap(Tap.Stop)) }
        // Auto from rest
        rig = Rig { i, _ -> if (i == 0) Act.Answer(200, START) else if (i == 1) silent() else Act.Answer(200, "{}") }
        rig.use {
            rig.run(start(), autoKey, rig.stopped("Auto"), ::asks)
            assertEquals(listOf("session/start", "session/wave", "session/stop"), rig.service.calls)
        }
        // Plan, while the service is still in auto
        rig = Rig { i, _ -> listOf(START, STEPPED, GONE).getOrNull(i)?.let { Act.Answer(200, it) } ?: if (i == 3) silent() else Act.Answer(200, "{}") }
        rig.use {
            rig.run(start(), autoKey, plan, rig.stopped("Plan"), ::asks)
            assertEquals(listOf("auto-wave", "preview"), rig.service.seen.filter { it.call == "session/wave" }.map { it.fields["mode"] })
            assertEquals("no plan after the Stop", listOf("session/start", "session/wave", "plan", "session/wave", "session/stop"), rig.service.calls)
        }
    }

    @Test
    fun `a lost not_sent is said before the next plan - in auto before the wave step that goes back to preview`() {
        val rig = script(*opening, "result" to "!", "result" to NOT_SENT, "plan" to PLAN, "session/stop" to "{}") {
            played = { Played.NotSent("x") }
            run(start(), plan, go, plan)
        }
        assertEquals(listOf("not_sent", "not_sent"), rig.touches())
        assertEquals(1, rig.plays.size)
        // the overlay failed after the GO: the service hears it with the next plan
        script(*opening, "result" to NOT_SENT, "plan" to PLAN, "session/stop" to "{}") {
            onView = { if (it.phase == Phase.MOVING) throw IllegalStateException() }
            run(start(), plan, go, plan)
        }.noTouch()
        // the service is in auto: the wave step comes before the plan, and the service hears it before that step
        val auto = script("session/start" to START, "session/wave" to STEPPED, "plan" to PLANNED, "ticket" to TICKET, "confirm" to GO_ON, "result" to "!", "result" to NOT_SENT, "session/wave" to WAVE, "plan" to PLAN, "session/stop" to "{}") {
            played = { Played.NotSent("x") }
            run(start(), autoKey, plan)
        }
        assertEquals(listOf("not_sent", "not_sent"), auto.touches())
        assertEquals(Phase.READY, auto.last.phase)
    }

    @Test
    fun `a board that is never judged ends the watch`() {
        val rig = Rig { i, r -> Act.Answer(200, opening.getOrNull(i)?.second ?: if (r.call == "result") WAIT else "{}") }.use { it.run(start(), plan, go) }
        assertEquals(listOf(Phase.UNSURE, "not_judged", true), listOf(rig.last.phase, rig.last.code, rig.last.look))
        assertTrue(rig.service.calls.count { it == "result" } in 30..50) // about 45 s of the clock of the phone
        assertEquals(1, rig.plays.size)
    }

    @Test
    fun `the end of a battle, an enemy that must be read and a board that never settled stop the next plan`() {
        for ((said, text) in listOf(OVER to "The battle is over", READ to "Read the text of the enemy", SAME.replace("\"settled\": true", "\"settled\": false") to "Look at the game")) {
            val rig = script(*opening, "result" to said, "session/stop" to "{}") { run(start(), plan, go) }
            assertTrue(rig.last.text, rig.last.text.startsWith(text))
        }
    }

    @Test
    fun `preview takes one new picture when the service did not keep the frame`() {
        val gone = GONE.replace("plan_gone", "frame_gone")
        val rig = script(*opening, "result" to SAME, "plan" to gone, "plan" to PLAN, "session/stop" to "{}") { run(start(), plan, go) }
        assertEquals(listOf("f4", null), rig.service.seen.filter { it.call == "plan" }.drop(1).map { it.fields["frame"] })
        assertEquals("frame_gone", script(*opening, "result" to SAME, "plan" to gone, "plan" to gone, "session/stop" to "{}") { run(start(), plan, go) }.last.code)
    }

    @Test
    fun `a plan that the service refuses because the wave changed opens only the next wave`() {
        val rig = script("session/start" to START, "plan" to GONE.replace("plan_gone", "wave_step"), "session/stop" to "{}") {
            run(start(), plan, { v ->
                for (tap in listOf(Tap.Plan, Tap.Auto, Tap.Wave(WaveStep(false)))) assertFalse(turns.tap(tap))
                Tap.End
            })
        }
        assertEquals(Phase.CHANGED, rig.last.phase)
    }

    @Test
    fun `a wave step without an answer`() {
        // the next wave: nobody knows the number of the wave now
        assertEquals(Phase.OFF, script("session/start" to START, "session/wave" to "!") { run(start(), next, yes) }.last.phase)
        // the step into auto: it stays off, and the next plan first makes sure of preview
        val rig = script("session/start" to START, "session/wave" to "!", "session/wave" to WAVE, "plan" to PLAN, "session/stop" to "{}") { run(start(), autoKey, { v -> assertEquals(Phase.IDLE, v.phase); Tap.Plan }, { v ->
            assertEquals(listOf(Phase.ASKING, "Still wave 1? Yes makes a plan", true), listOf(v.phase, v.text, v.look))
            Tap.Yes
        }) }
        assertEquals(listOf("auto-wave", "preview"), rig.service.seen.filter { it.call == "session/wave" }.map { it.fields["mode"] })
        // refused or not valid: nothing was done
        for (no in listOf(GONE, "400{\"error\":\"no\"}")) assertEquals(Phase.IDLE, script("session/start" to START, "session/wave" to no, "plan" to PLAN, "session/stop" to "{}") { run(start(), next, yes, plan, stop) }.last.phase)
        // another number or another mode
        for (said in listOf(WAVE, WAVE.replace("\"wave\": 1", "\"wave\": 3"), WAVE.replace("\"wave\": 1", "\"wave\": 2").replace("preview", "auto-wave")))
            assertEquals("other_session", script("session/start" to START, "session/wave" to said) { run(start(), next, yes) }.last.code)
    }

    @Test
    fun `a Re-plan that fails leaves no plan`() {
        for (said in listOf("!", GONE, "{}", MORE)) {
            val rig = script("session/start" to START, "plan" to PLAN, "plan" to said, "session/stop" to "{}") { run(start(), plan, replan) }
            assertEquals(Phase.IDLE, rig.last.phase)
        }
    }

    @Test
    fun `after 20 refused plans the last one stays`() {
        val id = Regex("\"plan\": \"\\w+\"")
        val rig = Rig { i, r -> Act.Answer(200, if (r.call == "plan") PLAN.replace(id, "\"plan\": \"p$i\"") else if (i == 0) START else "{}") }.use { it.run(start(), plan, *Array(21) { replan }) }
        assertEquals(listOf(Phase.READY, "no_alternative", "p21"), listOf(rig.last.phase, rig.last.code, rig.last.plan!!.id))
        assertEquals((1..20).map { "p$it" }, rig.service.seen.last { it.call == "plan" }.fields["exclude"])
    }

    @Test
    fun `five pictures are asked for one time only, and Stop ends the series`() {
        assertEquals("broken_answer", script("session/start" to START, "plan" to MORE, "plan" to MORE, "session/stop" to "{}") { run(start(), plan) }.last.code)
        val rig = script("session/start" to START, "plan" to MORE, "session/stop" to "{}") {
            val good = picture
            picture = { i -> if (i == 3) turns.tap(Tap.Stop); good(i) }
            run(start(), plan)
        }
        assertEquals(listOf(3, "Stopped"), listOf(rig.captures, rig.last.text))
    }

    @Test
    fun `no picture, no plan`() {
        val rig = script("session/start" to START, "session/stop" to "{}") {
            picture = { throw java.io.IOException("the helper is gone") }
            run(start(), plan)
        }
        assertEquals("No picture of the screen: the helper is gone", rig.last.text)
    }

    @Test
    fun `a new start forgets everything of the old session`() {
        val rig = script(*opening, "result" to "!", "session/start" to START, "plan" to PLAN, "session/stop" to "{}") { run(start(), plan, go, start(), plan) }
        assertEquals(Phase.READY, rig.last.phase)
        assertEquals(1, rig.plays.size)
    }

    @Test
    fun `grid_hidden and grid_doubt take one more live picture in auto, and an unknown again code still stops auto`() {
        fun retry(code: String, phone: String) =
            """{"go":false,"refused":{"code":"board_changed","phone":"$phone","text":"board changed","cells":[],"again":"fresh_frame"},"auto":{"may_continue":false,"reason":"board changed","code":"board_changed","phone":"$phone"},"again":{"code":"$code","phone":"$phone","after_ms":400,"try":1,"of":2}}"""
        for (code in listOf("grid_hidden", "grid_doubt")) {
            val rig = script(
                *word, "session/wave" to STEPPED, "plan" to PLANNED,
                "ticket" to TICKET, "confirm" to retry(code, "Checking under the green grid."),
                "ticket" to TICKET, "confirm" to GO_ON, "result" to CHANGED, "session/stop" to "{}",
            ) { run(start(), plan, *auto) }
            assertEquals(code, Phase.CHANGED, rig.last.phase)
            assertEquals(code, 1, rig.plays.size)
        }
        val stopped = script(
            *word, "session/wave" to STEPPED, "plan" to PLANNED,
            "ticket" to TICKET, "confirm" to retry("unknown_reason", "Unknown reason."),
            "session/stop" to "{}",
        ) { run(start(), plan, *auto) }
        assertEquals(Phase.IDLE, stopped.last.phase)
        assertEquals(0, stopped.plays.size)
        assertEquals("board_changed", stopped.last.code)
        assertEquals("Unknown reason.", stopped.last.said)
    }

    @Test
    fun `lock_sparkle need captures more frames, shield_held stops auto, and owner_cell_lock and not_first_count refuse`() {
        val sparkle = """{"need":{"frames":2,"gap_ms":400,"code":"lock_sparkle","phone":"Sparkle near a locked rune. Looking again.","why":"unknown_or_special_cell:3,4"},"auto":null}"""
        val needRig = script(*word, "session/wave" to STEPPED, "plan" to sparkle, "plan" to PLANNED, "ticket" to TICKET, "confirm" to GO_ON, "result" to CHANGED, "session/stop" to "{}") {
            run(start(), plan, *auto)
        }
        assertEquals(Phase.CHANGED, needRig.last.phase)
        assertEquals(1, needRig.plays.size)
        assertEquals(2, needRig.service.seen.filter { it.call == "plan" }.last().frames.size)

        val heldPhone = "The HP bar did not fall. Does the shield still hold? Check Strategy, then tap Auto."
        val heldResult = SAME.replace("\"auto\": null", """"auto": {"may_continue": false, "reason": "no enemy HP bar is lower than before the move", "code": "shield_held", "phone": "$heldPhone"}""").replace("\"sub_wave\": \"same\"", "\"sub_wave\": \"unknown\"")
        val heldRig = script(*word, "session/wave" to STEPPED, "plan" to PLANNED, "ticket" to TICKET, "confirm" to GO_ON, "result" to heldResult, "session/stop" to "{}") {
            run(start(), plan, *auto)
        }
        assertEquals(listOf(Phase.IDLE, "shield_held", heldPhone, true, false), listOf(heldRig.last.phase, heldRig.last.code, heldRig.last.said, heldRig.last.dropped, heldRig.last.auto))
        assertEquals(1, heldRig.plays.size)

        for ((code, phone) in listOf(
            "owner_cell_lock" to "A rune beside a locked one cannot be set. Clear it, then tap Plan.",
            "not_first_count" to "The second count of this path does not hold \"Not in 1st batch\". Plan again.",
        )) {
            val refused = """{"refused":{"code":"$code","text":"$code: reason","cells":["1,2"],"again":"look","phone":"${phone.replace("\"", "\\\"")}"},"auto":null}"""
            val rig = script(*word, "session/wave" to STEPPED, "plan" to refused, "session/stop" to "{}") {
                run(start(), plan, *auto)
            }
            assertEquals(code, listOf(Phase.IDLE, code, phone, true, true, false), listOf(rig.last.phase, rig.last.code, rig.last.said, rig.last.look, rig.last.dropped, rig.last.auto))
            assertEquals(code, 0, rig.plays.size)
        }
    }
}

private val TURN = recorded("uncertain") // start, plan, ticket, confirm, result (not settled), result (settled), stop
private val START = TURN[0].answer
private val PLAN = TURN[1].answer
private val TICKET = TURN[2].answer
private val GO_ON = TURN[3].answer
private val WAIT = TURN[4].answer
private val SAME = TURN[5].answer
private val CHANGED = TURN[5].replace("\"wave\": \"same\"", "\"wave\": \"changed\"").answer
private val OVER = TURN[5].replace("\"battle_over\": false", "\"battle_over\": true").answer
private val READ = TURN[5].replace("\"battle_over\": false", "\"battle_over\": false, \"read_defender\": true").answer
private val WAVE = recorded("auto_text").last { it.call == "session/wave" }.answer
private val MORE = recorded("marks")[1].answer
private val CALM = PLAN.replace(Regex("\"warnings\": \\[.*?]"), "\"warnings\": []").also { check(it != PLAN) } // a plan that asks nothing about the enemy icon
private const val GOES = "\"auto\": {\"may_continue\": true, \"reason\": null}"
private val STEPPED = WAVE.replace("\"mode\": \"preview\"", "\"mode\": \"auto-wave\"").replace("\"auto\": null", GOES).also { check(GOES in it) } // the step into auto
private val PLANNED = CALM.replace("\"auto\": null", GOES).also { check(GOES in it) } // a plan in auto

private const val GONE = """{"refused":{"code":"plan_gone","text":"no open move with this plan","cells":[],"again":"new_plan"},"auto":null}"""
private const val NOT_SENT = """{"wave":"same","sub_wave":"same","settled":true,"why":["nothing was played"],"auto":null}"""
private const val REFUSED = """{"go":false,"refused":{"code":"capture_too_old","text":"too old","cells":[],"again":"fresh_frame"},"auto":null}"""
