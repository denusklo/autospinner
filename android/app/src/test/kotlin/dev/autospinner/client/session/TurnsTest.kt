package dev.autospinner.client.session

import dev.autospinner.client.net.Act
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
    private val auto = { v: View -> Tap.Auto(v.plan?.enemyIcon) }
    private val autoKey = { _: View -> Tap.Auto() } // as the key of the bar: it names no icon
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
        val rig = play("auto", start(emptyMap()), plan, auto, { v ->
            assertEquals(Phase.CHANGED, v.phase)
            assertFalse(v.auto || v.look)
            assertTrue(v.text, v.text.startsWith("The wave has changed"))
            Tap.Wave(WaveStep(next = true))
        }, yes, plan)
        assertEquals(2, rig.plays.size)
        val turn = listOf(Phase.PLANNING, Phase.CHECKING, Phase.MOVING, Phase.WATCHING)
        assertEquals(
            listOf(Phase.OFF, Phase.STARTING, Phase.IDLE, Phase.PLANNING, Phase.READY, Phase.STEPPING) + turn + turn + listOf(Phase.CHANGED, Phase.ASKING, Phase.STEPPING, Phase.IDLE, Phase.PLANNING, Phase.READY, Phase.CLOSED), rig.phases,
        )
        assertEquals(listOf("Wave 2?"), rig.views.filter { it.phase == Phase.ASKING }.map { it.text })
        assertEquals(2, rig.last.wave)
        assertFalse(rig.last.auto)
    }

    @Test
    fun `auto stops - an HP bar that ended, a bar that cannot be read, a board that did not change`() {
        for ((scene, why) in listOf("auto_bar_ended" to "Auto stopped: the enemy HP bar is ended", "auto_bar_unreadable" to "Look at the game. ", "auto_board_same" to "Auto stopped: the board did not change")) {
            val rig = play(scene, start(emptyMap()), plan, auto)
            assertEquals(1, rig.plays.size)
            assertEquals(if (scene == "auto_bar_unreadable") Phase.UNSURE else Phase.IDLE, rig.last.phase)
            assertTrue(rig.last.text, rig.last.text.startsWith(why))
            assertTrue(rig.last.look)
            assertFalse(rig.last.auto)
        }
    }

    @Test
    fun `auto stops - the service refuses the next plan, and Plan goes back to preview`() {
        val rig = play("auto_text", start(emptyMap()), plan, auto, { v ->
            assertEquals("auto_stopped", v.code)
            assertTrue(v.text, v.text.contains("below 35 percent"))
            Tap.Plan // the way out of auto is a wave step too, and the wave is known: no question
        })
        assertFalse(Phase.ASKING in rig.phases)
        assertEquals(1, rig.plays.size)
        assertEquals(Phase.READY, rig.last.phase) // and waits for Go again
    }

    @Test
    fun `auto stops - the service refuses the first plan`() {
        val rig = play("auto_refused", start(emptyMap()), auto)
        rig.noTouch()
        assertEquals(listOf(Phase.IDLE, "enemy_rule", true), listOf(rig.last.phase, rig.last.code, rig.last.look))
    }

    @Test
    fun `auto needs the word of the service in every answer`() {
        val stops = "\"may_continue\": false"
        val goes = "\"may_continue\": true"
        for ((call, number) in listOf("session/wave" to 0, "plan" to 1)) {
            val changes = listOf<(Row) -> Row>({ it.replace(goes, stops) }, { it.replace(goes, "\"may_continue\": null") }, { it.replace(goes, "\"x\": true") }, { it.replace("\"auto\": {", "\"auto\": null, \"y\": {") })
            for (change in changes) {
                val rig = hurt("auto", index("auto", call, number), { Act.Answer(200, change(it).answer) }, start(emptyMap()), plan, auto)
                rig.noTouch()
                assertEquals(listOf(call, "session/stop"), rig.service.calls.takeLast(2)) // no plan, no ticket
            }
        }
        for (change in listOf<(Row) -> Row>({ it.replace(goes, stops) }, { it.replace("\"wave\": \"same\"", "\"wave\": \"unknown\"") }, { it.replace("\"sub_wave\": \"same\"", "\"sub_wave\": \"unknown\"") }, { it.replace("\"settled\": true", "\"settled\": false") })) {
            val rig = hurt("auto", index("auto", "result", 1), { Act.Answer(200, change(it).answer) }, start(emptyMap()), plan, auto)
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
    fun `auto does not try a second picture`() {
        val rig = hurt("auto", index("auto", "confirm"), { Act.Answer(200, REFUSED) }, start(emptyMap()), plan, auto)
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
    fun `whatever breaks at whatever call of a preview turn, there is no touch without the whole GO`() = breakAll("preview", listOf(start(), plan, replan, go), 0..7)

    /** The calls that are not the same as in preview: into auto, both turns, the step to the next wave. */
    @Test
    fun `whatever breaks at whatever call of an auto wave, there is no touch without the whole GO`() = breakAll("auto", listOf(start(emptyMap()), plan, auto, next, yes, plan), listOf(2, 3, 5, 7, 8, 10, 13))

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
    private fun taps(scene: String, at: Int) = if (scene == "preview") listOf(1, 2, 3, 4, 4, 4, 4, 4)[at] else listOf(1, 2, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 5, 6)[at]

    @Test
    fun `a time-out at each call`() {
        val rows = recorded("auto")
        for ((at, phase) in mapOf(0 to Phase.OFF, 1 to Phase.IDLE, 2 to Phase.IDLE, 4 to Phase.IDLE, 5 to Phase.IDLE, 6 to Phase.UNSURE)) {
            // Only the silent call has a short limit (connect + answer = 1 s).
            fun ms(call: String) = if (rows[at].call == call) 100 else 20_000
            val limits = Limits(900, ms("session/start").coerceAtMost(ms("session/wave")), ms("plan"), ms("ticket"), ms("confirm"), ms("result"))
            val rig = hurt("auto", at, { Act.Silence }, *listOf(start(emptyMap()), plan, auto).take(if (at < 2) at + 1 else 3).toTypedArray(), limits = limits)
            assertEquals(rows[at].call, listOf(phase, "timeout", true), listOf(rig.last.phase, rig.last.code, rig.last.look))
            assertEquals(rows[at].call, if (at == 6) 1 else 0, rig.plays.size)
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
                rig.run(start(emptyMap()), plan, this.auto)
                assertEquals("$phase", plays, rig.plays.size)
                assertEquals("$phase", listOf(Phase.IDLE, "Stopped", false), listOf(rig.last.phase, rig.last.text, rig.last.auto))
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
            rig.run(start(emptyMap()), plan, auto)
            assertEquals(1, rig.plays.size)
            assertEquals(emptyList<String>(), errors)
            assertEquals(rows.take(8).map { it.call }, rig.service.calls)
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
                val user = listOf(start(emptyMap()), plan, auto, next, yes)
                rig.run(*user.take(mapOf(Phase.STARTING to 1, Phase.PLANNING to 2, Phase.READY to 3, Phase.CHANGED to 4, Phase.ASKING to 4, Phase.STEPPING to 3)[phase] ?: 3).toTypedArray())
                assertTrue("$phase", ended)
                val plays = mapOf(Phase.WATCHING to 1, Phase.CHANGED to 2, Phase.ASKING to 2)
                assertEquals("$phase", plays[phase] ?: 0, rig.plays.size)
                assertEquals("$phase", if (phase == Phase.STARTING) null else "session/stop", rig.service.calls.lastOrNull()) // End came before the start went out
            }
        }
    }

    @Test
    fun `the taps that count in each phase`() {
        val busy = setOf(Button.STOP, Button.END)
        val table = mapOf(
            Phase.OFF to setOf(Button.START, Button.END), Phase.IDLE to setOf(Button.START, Button.PLAN, Button.AUTO, Button.WAVE, Button.ENEMY, Button.END), Phase.CHANGED to setOf(Button.START, Button.WAVE, Button.END),
            Phase.UNSURE to setOf(Button.START, Button.PLAN, Button.AUTO, Button.WAVE, Button.END),
            Phase.READY to setOf(Button.GO, Button.REPLAN, Button.AUTO, Button.WAVE, Button.ENEMY, Button.STOP, Button.END), Phase.ASKING to setOf(Button.YES, Button.NO, Button.STOP, Button.END), Phase.CLOSED to emptySet(),
            Phase.STARTING to busy, Phase.PLANNING to busy, Phase.CHECKING to busy, Phase.MOVING to busy, Phase.WATCHING to busy, Phase.STEPPING to busy,
        )
        assertEquals(Phase.entries.toSet(), table.keys)
        assertEquals(table, Phase.entries.associateWith { it.buttons })
    }

    @Test
    fun `a tap at the wrong time is dropped and changes nothing`() {
        val all = { v: View ->
            listOf(Tap.Start(Settings()), Tap.Plan, Tap.Go(v.plan?.id ?: ""), Tap.Go("old"), Tap.Replan(v.plan?.id ?: ""), Tap.Replan("old"), Tap.Auto(), Tap.Wave(WaveStep(true)), Tap.Wave(WaveStep(false)), Tap.Enemy, Tap.Yes, Tap.No, Tap.Stop)
        }
        play("auto", start(emptyMap()), plan, auto, next, yes, plan) {
            onView = { v ->
                for (tap in all(v)) {
                    val old = (tap is Tap.Go && tap.plan == "old") || (tap is Tap.Replan && tap.plan == "old")
                    val same = tap is Tap.Wave && !tap.step.next && v.phase == Phase.CHANGED
                    val nothing = tap == Tap.Enemy && v.read == null // the service asks nothing
                    if (tap.button !in v.phase.buttons || old || same || nothing) assertFalse("${tap.button} in ${v.phase}", turns.tap(tap))
                }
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
            Tap.Auto()
        }, next, yes, { v ->
            assertEquals(listOf(Phase.IDLE, "Wave 2", null), listOf(v.phase, v.text, v.read))
            Tap.Auto()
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
            Tap.Auto()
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
    fun `the arena - the user said no rule, and the PC reads a rule from the icon - preview says it, and auto stops before the ticket`() {
        val said = "The enemy icon reads `combo_floor:5`: "
        val rig = play("enemy_text_icon", start(emptyMap()), plan, enemy, yes, plan, { v ->
            assertEquals(Phase.READY, v.phase)
            assertTrue(v.text, v.text.endsWith(". ${said}does the path obey its rule?"))
            Tap.Auto()
        })
        rig.noTouch()
        assertEquals(listOf(Phase.IDLE, "icon_rule", true, false, null), listOf(rig.last.phase, rig.last.code, rig.last.look, rig.last.auto, rig.last.read))
        assertEquals("${said}auto does not play it after `no rule`. Plan, and look at each path", rig.last.text)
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
                    Tap.Auto()
                })
                assertEquals(how, listOf(Phase.IDLE, "icon_rule"), listOf(rig.last.phase, rig.last.code))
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

    // ---- what the service must still hear (a result that did not arrive), and the wave steps

    /** A service that gives these answers in this order, and no other call may come. "!" = it dies. */
    private fun script(vararg answers: Pair<String, String>, use: Rig.() -> Unit): Rig = Rig { i, r ->
        val (call, body) = answers.getOrElse(i) { "nothing" to "!" }
        if (call != r.call) errors += "call $i: ${r.call}, not $call"
        if (body == "!") Act.Die else if (body.startsWith("400")) Act.Answer(400, body.drop(3)) else Act.Answer(200, body)
    }.use { rig ->
        rig.use()
        assertEquals(emptyList<String>(), errors)
        assertEquals(answers.map { it.first }, rig.service.calls)
        rig
    }

    private val opening = arrayOf("session/start" to START, "plan" to PLAN, "ticket" to TICKET, "confirm" to GO_ON)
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
        for ((said, phase) in listOf(CHANGED to Phase.CHANGED, SAME.replace("\"wave\": \"same\"", "\"wave\": \"unknown\"") to Phase.UNSURE, OVER to Phase.UNSURE, READ to Phase.IDLE, GONE to Phase.UNSURE)) for (tap in listOf(plan, auto)) {
            val rig = script(*opening, "result" to "!", "result" to said, "session/stop" to "{}") { run(start(), plan, go, tap, yes) }
            assertEquals(1, rig.plays.size)
            assertEquals(phase, rig.last.phase)
            assertTrue(rig.last.look || phase == Phase.CHANGED)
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
        listOf("result" to "!", "result" to GONE) to listOf(plan, yes), listOf("result" to "!", "result" to GONE) to listOf(auto, yes), listOf("result" to GONE) to emptyList(),
        listOf("result" to SAME.replace("\"wave\": \"same\"", "\"wave\": \"unknown\"")) to emptyList(), listOf("result" to SAME.replace("\"settled\": true", "\"settled\": false")) to emptyList(), listOf("result" to OVER) to emptyList(),
    )

    @Test
    fun `an unknown result closes the wave - Plan and Auto only ask, and No, Stop and a second tap send nothing`() {
        for ((answers, before) in lost) for (tap in listOf(plan, auto)) for (answer in listOf(no, stop)) {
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
        val stepped = WAVE.replace("\"mode\": \"preview\"", "\"mode\": \"auto-wave\"").replace("\"auto\": null", "\"auto\": {\"may_continue\": true, \"reason\": null}")
        val planned = PLAN.replace("\"auto\": null", "\"auto\": {\"may_continue\": true, \"reason\": null}")
        // auto with a read icon, one move, the result is lost and the service has judged it
        val first = arrayOf("session/start" to START, "session/wave" to stepped, "plan" to planned, "ticket" to TICKET, "confirm" to GO_ON, "result" to "!", "result" to GONE)
        val user = arrayOf(start(), { _: View -> Tap.Auto("old icon") }, { _: View -> Tap.Auto() }, yes)
        for ((tap, mode, icon) in listOf(Triple({ _: View -> Tap.Auto() }, "auto-wave", null), Triple({ _: View -> Tap.Auto("new icon") }, "auto-wave", "new icon"), Triple(plan, "preview", null))) {
            // the next step dies on its way: nothing after it, and the wave is still not known
            val dead = script(*first, "session/wave" to "!", "session/stop" to "{}") { run(*user, tap, yes) }
            assertEquals(Phase.UNSURE, dead.last.phase)
            assertEquals(1, dead.plays.size)
            // it arrives: one plan, for the wave that the user has just looked at
            val rig = script(*first, "session/wave" to if (mode == "preview") WAVE else stepped, "plan" to if (mode == "preview") PLAN else GONE, "session/stop" to "{}") { run(*user, tap, yes) }
            val steps = rig.service.seen.filter { it.call == "session/wave" }.map { it.fields }
            assertEquals(listOf("old icon", icon), steps.map { it["icon_read"] })
            assertEquals(listOf("same", mode), listOf(steps[1]["step"], steps[1]["mode"]))
            assertFalse("flags" in steps[1])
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
            val rig = script("session/start" to START, *before.map { "plan" to PLAN }.toTypedArray(), "session/wave" to stepped, "plan" to GONE, "session/stop" to "{}") { run(start(), *before.toTypedArray(), auto) }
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
    fun `a lost not_sent is said before the next plan`() {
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
                for (tap in listOf(Tap.Plan, Tap.Auto(), Tap.Wave(WaveStep(false)))) assertFalse(turns.tap(tap))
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
        val rig = script("session/start" to START, "session/wave" to "!", "session/wave" to WAVE, "plan" to PLAN, "session/stop" to "{}") { run(start(), auto, { v -> assertEquals(Phase.IDLE, v.phase); Tap.Plan }, { v ->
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

private const val GONE = """{"refused":{"code":"plan_gone","text":"no open move with this plan","cells":[],"again":"new_plan"},"auto":null}"""
private const val NOT_SENT = """{"wave":"same","sub_wave":"same","settled":true,"why":["nothing was played"],"auto":null}"""
private const val REFUSED = """{"go":false,"refused":{"code":"capture_too_old","text":"too old","cells":[],"again":"fresh_frame"},"auto":null}"""
