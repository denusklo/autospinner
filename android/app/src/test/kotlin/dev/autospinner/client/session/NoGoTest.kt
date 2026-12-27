package dev.autospinner.client.session

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.AnyOrder
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.Request
import dev.autospinner.client.net.Row
import dev.autospinner.client.net.Settings
import dev.autospinner.client.net.recorded
import dev.autospinner.client.ui.Bar
import dev.autospinner.client.ui.Form
import dev.autospinner.client.ui.Presenter
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.Collections
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong

/**
 * Work order 172, issue #166, the switch "no Go": NOTHING PLAYS WITHOUT A TAP ON PLAN, AND ONE TAP IS ONE MOVE AT MOST. Through the real client, the real state machine and the real bar. The conversations `no_go` and
 * `no_go_eye` are recorded with the real service (../../../../../../record/record_answers.py); [AnyOrder] gives their answers in each order that a test needs. `NoGoPaneTest` has the whole app, with its windows, its
 * fingers and the half second of its keys.
 * The rig checks in EACH test: a move in preview is the word of one tap on Go, or on Plan with the switch on, and no tap has a second move.
 */
class NoGoTest {
    @get:Rule val hang: Timeout = Timeout(10, TimeUnit.MINUTES) // for a deadlock only

    private val errors = Collections.synchronizedList(ArrayList<String>())
    private val stored = ArrayList<Boolean>()
    private val hands = AtomicLong() // the touches of the game that the app has seen
    private fun switch(on: Boolean) = NoGo(on, { stored += it }, hands::get)

    private val still = AnyOrder.ROWS[6].fields.texts("warnings").single() // maybe a new enemy

    private val start = { _: View -> Tap.Start(Settings(enemyRead = false)) }
    private val flip = { _: View -> Tap.NoGo }

    private fun bar(v: View, noTouch: Boolean = false): Bar = Presenter(object : Clock {
        override fun now() = 0L
        override fun sleep(ms: Long) = Unit
    }).bar(v, Form(noTouch = noTouch))

    /** The key [label] of the bar on the screen: its tap, or null when it is dead. */
    private fun key(v: View, label: String) = bar(v).places.singleOrNull { it.label == label }?.tap

    /** A tap on the key [label], which must be alive. */
    private fun press(label: String) = { v: View -> key(v, label) ?: throw AssertionError("`$label` is dead in ${v.phase}: ${bar(v).status}") }

    private fun play(noGo: NoGo, act: (Int, Request) -> Act, vararg user: (View) -> Tap, set: Rig.() -> Unit = {}): Rig = Rig(get = ByHand.STAYS, noGo = noGo, act = act).use { rig ->
        rig.set()
        rig.run(*user)
        assertEquals(emptyList<String>(), errors)
        rig
    }

    private fun Rig.told() = service.seen.filter { it.call == "result" }.map { it.fields["touch"] }

    // ---- one tap, one move

    @Test
    fun `a tap on Plan is one move - its path is played at once, the next one comes by itself and waits for the next tap, and the calls are those of taps on Go`() {
        val rows = recorded("no_go")
        val turn = listOf(Phase.CHECKING, Phase.MOVING, Phase.WATCHING, Phase.PLANNING, Phase.READY)
        fun mark(value: String) = { v: View -> Tap.Mark("--clear-all", value).also { assertTrue(value, v.panel!!.takes(it.id, it.value)) } }
        val begin = arrayOf(start, press("Strategy"), mark("w"), mark("f"), mark("most"))
        val on = play(switch(false), Rig.follow(rows, errors), *begin, flip, press("Use"), press("Plan"), press("Plan"), press("Plan"), { v ->
            assertEquals(listOf("no Go | W1 \u00B7 most: \u6C34\u706B | 7 combos, first 5. \u6C34\u706B 9/11", true, null), listOf(bar(v).status, v.go.plays, v.code))
            Tap.End
        })
        assertEquals(listOf(true), stored)
        assertEquals("one move for each tap on Plan", 3, on.plays.size)
        assertEquals("no path is on the screen before the first move", listOf(Phase.OFF, Phase.STARTING, Phase.IDLE, Phase.RULES, Phase.SENDING, Phase.IDLE, Phase.PLANNING) + turn + turn + turn + Phase.CLOSED, on.phases)
        val looked = rows.map { Row(it.call, it.request - WORD, it.frames, it.status, it.answer) } // with a Go he saw each path, so the app says nothing new
        val off = play(switch(false), Rig.follow(looked, errors), *begin, press("Use"), press("Plan"), press("Go"), press("Go"), press("Go"))
        assertEquals(3, off.plays.size)
        for (rig in listOf(on, off)) assertEquals("each check of a Go", rows.map { it.call }, rig.service.calls)
        assertEquals("the same lists of events, with the same limits", off.plays.map { it.events to it.downBeforeMs - it.atMs }, on.plays.map { it.events to it.downBeforeMs - it.atMs })
    }

    @Test
    fun `the PC hears that nobody looks for the one move of a tap on Plan at rest - and for nothing else`() {
        fun said(rig: Rig) = rig.service.seen.filter { it.call == "plan" || it.call == "confirm" }.map { "${it.call} ${it.fields[WORD]}" }
        val alone = listOf("plan true", "confirm true")
        val looked = listOf("plan null", "confirm null")
        // the next path comes by itself, and he sees it: Plan in front of it, and Go. Then a path after Stop is one of a tap at rest again
        val on = play(switch(true), AnyOrder(), start, press("Plan"), press("Plan"), press("Go"), press("Stop"), press("Plan"), { Tap.End })
        assertEquals(alone + looked + looked + "plan null" + alone + "plan null", said(on))
        // Re-plan, and Go
        val eye = play(switch(true), AnyOrder(plan = { n, a -> if (n == 1) a.warn(still) else a }), start, press("Plan"), press("Re-plan"), press("Go"), { Tap.End })
        assertEquals(listOf("plan true") + looked + "plan null", said(eye))
        val off = play(switch(false), AnyOrder(), start, press("Plan"), press("Go"), { Tap.End })
        assertEquals(looked + "plan null", said(off))
        // a PC that does not know the word: nothing is said, and each path waits
        val old = Rig(get = { name -> ByHand.STAYS(name).let { a -> if (name == "health") Act.Answer(200, (a as Act.Answer).body.replace(", \"$WORD\"", "")) else a } }, noGo = switch(true), act = AnyOrder()).use { rig ->
            rig.run(start, press("Plan"), { v ->
                assertEquals(listOf(Phase.READY, WhyGo.OLD_PC, null), listOf(v.phase, v.go.why, key(v, "Plan")))
                Tap.End
            })
        }
        assertEquals(listOf(listOf("plan null"), 0), listOf(said(old), old.plays.size))
    }

    @Test
    fun `the real service - he ends the wave with his own hand, and one tap on Plan never plays on the new enemy`() {
        val rows = recorded("no_go_new")
        fun waits(line: String) = { v: View ->
            assertEquals(listOf(Phase.READY, WhyGo.STRATEGY, null, 0), listOf(v.phase, v.go.why, key(v, "Plan"), moves()))
            assertTrue(v.text, line in v.text)
        }
        lateinit var here: Rig
        moves = { here.plays.size }
        val mark = { v: View -> Tap.Mark("--total-combos", "5+").also { assertTrue(v.panel!!.takes(it.id, it.value)) } }
        val rig = play(switch(true), Rig.follow(rows, errors), start, press("Strategy"), mark, press("Use"), press("Plan"), { v ->
            assertEquals("the live picture showed the new enemy: nothing is played, and nothing follows by itself", listOf(Phase.IDLE, "wave_not_same", 0), listOf(v.phase, v.code, moves()))
            assertTrue(bar(v).status, "Another enemy? New battle or wave: tap Next wave. The same enemy: tap Plan." in bar(v).status)
            press("Plan")(v)
        }, { v ->
            waits("No enemy HP bar can be read. The same enemy: tap Go. A new one: tap Next wave.")(v)
            press("Stop")(v)
        }, press("Plan"), { v ->
            waits("Another enemy? New battle or wave: tap Next wave. The same enemy: tap Go.")(v)
            press("Go")(v)
        }, { Tap.End }) { here = this }
        assertEquals(listOf(1, rows.map { it.call }), listOf(rig.plays.size, rig.service.calls))
    }
    private var moves: () -> Int = { 0 }

    @Test
    fun `nothing plays without a tap on Plan - each other way to a path leaves it on the screen`() {
        fun waits(moves: Int, next: String) = { v: View ->
            assertEquals("${v.phase}: ${v.text}", Phase.READY, v.phase)
            assertTrue("Plan is alive in front of a path that needs no look", v.go.plays && (key(v, "Plan") as Tap.Go).byPlan && key(v, "Go") is Tap.Go)
            seen += moves
            press(next)(v)
        }
        // the switch is switched on with a path on the screen; Back, No and Re-plan bring a path
        val rig = play(switch(false), AnyOrder(), start, press("Plan"), press("Strategy"), flip, press("Back"), waits(0, "Next wave"), press("No"), waits(0, "Re-plan"), waits(0, "Plan"), waits(1, "Go"), waits(2, "Re-plan"), waits(2, "Stop"), { v ->
            assertEquals(listOf(Phase.IDLE, "Stopped"), listOf(v.phase, v.text))
            Tap.End
        }) { onView = { v -> if (v.phase == Phase.READY && v.go.on) counted += plays.size } }
        assertEquals("the moves when each path came", seen, counted)
        assertEquals(2, rig.plays.size)
        // the answer after the first move is lost: Plan asks, and the path after Yes waits, also behind the late judgement
        val yes = play(switch(true), AnyOrder(comes = { call, n -> call == "result" && n == 1 }), start, press("Plan"), { v ->
            assertEquals(Phase.UNSURE, v.phase)
            press("Plan")(v)
        }, { v ->
            assertEquals("Still wave 1? Yes makes a plan", v.text)
            press("Yes")(v)
        }, { v ->
            assertEquals(listOf(Phase.READY, true, false), listOf(v.phase, v.used, v.go.turn))
            Tap.End
        })
        assertEquals(1, yes.plays.size)
    }

    private val seen = ArrayList<Int>()
    private val counted = ArrayList<Int>()

    @Test
    fun `one tap is one move at most - each further tap on Plan until the next path is there counts for nothing, and a late tap never plays another path`() {
        val late = Collections.synchronizedList(ArrayList<String>())
        val rig = play(switch(true), AnyOrder(), start, press("Plan"), press("Plan"), { Tap.End }) {
            fun all(v: View, vararg taps: Tap) = taps.filter { turns.tap(it) }.forEach { late += "${it.button} in ${v.phase} after ${plays.size} moves" }
            onView = { v ->
                if (v.phase in setOf(Phase.PLANNING, Phase.CHECKING, Phase.MOVING, Phase.WATCHING)) all(v, Tap.Plan, Tap.Go("plan-1", true), Tap.Go("plan-2", true), Tap.Go("plan-1"), Tap.Go("plan-2"))
                if (v.phase == Phase.READY) all(v, Tap.Plan, Tap.Go("plan-${v.plan!!.id.substringAfter('-').toInt() - 1}", true))
            }
        }
        assertEquals(emptyList<String>(), late)
        assertEquals(2, rig.plays.size)
        assertEquals("the plans that got a GO", listOf<Any?>("plan-1", "plan-2"), rig.service.seen.filter { it.call == "confirm" }.map { it.fields["plan"] })
    }

    @Test
    fun `a check that refuses takes the word of the tap too - the path waits, and only a new tap plays it`() {
        val old = recorded("too_old").first { it.call == "confirm" }.answer.replaceFirst("{", "{${AnyOrder.PLAIN}, ")
        for (open in listOf(false, true)) {
            lateinit var here: Rig
            val rig = play(switch(true), AnyOrder(confirm = { n, a -> if (n == 1) old.replace("\"line\": \"plain\", \"open\": false", "\"line\": \"plain\", \"open\": $open") else a }), start, press("Plan"), { v ->
                assertEquals(listOf(Phase.READY, "capture_too_old", if (open) WhyGo.STRATEGY else WhyGo.REFUSED), listOf(v.phase, v.code, v.go.why))
                val words = "The picture was too old. Tap Go again. 6 combos, first 5"
                // nobody has seen this path yet: Plan is dead in front of it, whatever the reason of the refusal is, and only Go plays it
                assertEquals("no Go | W1 \u00B7 " + if (open) "strategy? plain | Check the strategy before Go. $words" else "plain | Look, then tap Go. $words", bar(v).status)
                assertNull(key(v, "Plan"))
                assertFalse("and its tap counts for nothing", here.turns.tap(Tap.Go(v.plan!!.id, byPlan = true)))
                press("Go")(v)
            }, { Tap.End }) { here = this }
            assertEquals(listOf(1, 2), listOf(rig.plays.size, rig.service.calls.count { it == "ticket" }))
        }
        // each other refusal: at rest, and nothing follows by itself
        val changed = recorded("board_changed").first { it.call == "confirm" }.answer.replaceFirst("{", "{${AnyOrder.PLAIN}, ")
        val rig = play(switch(true), AnyOrder(confirm = { n, a -> if (n == 1) changed else a }), start, press("Plan"), { v ->
            assertEquals(listOf(Phase.IDLE, "board_changed"), listOf(v.phase, v.code))
            press("Plan")(v)
        }, { Tap.End })
        assertEquals(listOf(1, listOf<Any?>("plan-1", "plan-2")), listOf(rig.plays.size, rig.service.seen.filter { it.call == "confirm" }.map { it.fields["plan"] }))
    }

    // ---- Go stays necessary

    private fun String.warn(vararg lines: String) = replace("\"warnings\": [], \"infos\": [], ", "\"warnings\": [${lines.joinToString(", ") { "\"$it\"" }}], \"infos\": [], ").also { check(it != this) }

    @Test
    fun `a path that needs his eye waits for Go - nothing is played, Plan is dead, the bar says why, and Go plays it`() {
        val icon = "the enemy icon reads `unknown` and the flags of this wave do not cover it: read the enemy text and set the flags"
        val kept = recorded("twos_unseen").last { it.call == "plan" }.fields.texts("warnings").first { "(1 turn)" in it && "to check (" !in it } // in the words of the service
        class Case(val name: String, val why: WhyGo, val status: String, val change: (String) -> String)
        val path = "6 combos, first 5"
        val cases = listOf(
            Case("maybe a new enemy", WhyGo.WARNING, "plain | Read the warning before Go. $path. $still") { it.warn(still) },
            Case("a line that nobody knows, behind one that only informs", WhyGo.WARNING, "plain | Read the warning before Go. $path. A line of a later order. Grid: only the first batch clears.") { // the PC has them the other way round
                it.warn("Grid: only the first batch clears.", "A line of a later order").replace("\"infos\": []", "\"infos\": [\"Grid: only the first batch clears.\"]")
            },
            Case("nobody saw if the last move was played, and 2\u6D88 for one turn still counts", WhyGo.WARNING, "plain | Read the warning before Go. $path. $kept") { it.warn(kept) },
            Case("what an earlier plan said and nobody has read", WhyGo.WARNING, "plain | Read the warning before Go. $path. $still") { it.replace("\"infos\": [], ", "\"infos\": [], \"unread\": [\"$still\"], ") },
            Case("a kind of board without a live proof", WhyGo.FIRST_LIVE, "plain | First live use (sticky): look at the path before Go. $path") { "{\"first_live_kind\": \"sticky\", " + it.drop(1) },
            Case("the same with its line", WhyGo.FIRST_LIVE, "plain | First live use (grid): look at the path before Go. $path. first live use (grid): look") { "{\"first_live_kind\": \"grid\", " + it.warn("first live use (grid): look").drop(1) },
            Case("the same, and what nobody has read: the line is whole, with shorter words in front", WhyGo.FIRST_LIVE, "plain | First live use (sticky): look before Go. $path. $still") {
                "{\"first_live_kind\": \"sticky\", " + it.replace("\"infos\": [], ", "\"infos\": [], \"unread\": [\"$still\"], ").drop(1)
            },
            Case("rules that are to check", WhyGo.STRATEGY, "strategy? total 5+ | Check the strategy before Go. $path. Check it: tap Strategy") {
                it.warn("rules to check (total 5+): the enemy may have changed").replace("\"rules_now\": {\"line\": \"plain\", \"open\": false", "\"rules_now\": {\"line\": \"total 5+\", \"open\": true")
            },
            // review 171, M1, beside the reasons of this order: the line about a rule for one turn stands directly behind the combos, wherever the PC has it
            Case("rules that are to check, and nobody saw if the last move was played", WhyGo.STRATEGY, "strategy? total 5+ | Check the strategy before Go. $path. $kept Check it: tap Strategy") {
                it.warn("rules to check (total 5+): the enemy may have changed", kept).replace("\"rules_now\": {\"line\": \"plain\", \"open\": false", "\"rules_now\": {\"line\": \"total 5+\", \"open\": true")
            },
            Case("another battle, and the rule about the runes that turn was set for the one before: the PC says which rule it is", WhyGo.STRATEGY, "strategy? \u8F49\u5316 5 | Check the strategy before Go. $path. Another battle: check \u8F49\u5316") {
                it.warn("rules to check (\u8F49\u5316 5): another battle has begun: check \u8F49\u5316").replace("\"rules_now\": {\"line\": \"plain\", \"open\": false", "\"rules_now\": {\"line\": \"\u8F49\u5316 5\", \"open\": true")
            },
            Case("a first live use, and nobody saw if the last move was played", WhyGo.FIRST_LIVE, "plain | First live use (grid): look before Go. $path. $kept first live use (grid): look") {
                "{\"first_live_kind\": \"grid\", " + it.warn("first live use (grid): look", kept).drop(1)
            },
            Case("the PC asks about the enemy", WhyGo.ENEMY, "plain | Read the enemy before Go. $path. The enemy icon reads `unknown`. Auto needs Enemy read first") { it.warn(icon) },
            Case("a service that does not say which lines inform", WhyGo.OLD_PC, "plain | No Go needs a newer PC service: look at the path before Go. $path") { it.replace("\"infos\": [], ", "") },
            Case("an answer to that question that is none", WhyGo.OLD_PC, "plain | No Go needs a newer PC service: look at the path before Go. $path") { it.replace("\"infos\": []", "\"infos\": [1]") },
            Case("the same for what nobody has read", WhyGo.OLD_PC, "plain | No Go needs a newer PC service: look at the path before Go. $path") { it.replace("\"infos\": []", "\"infos\": [], \"unread\": \"x\"") },
        )
        for (case in cases) {
            lateinit var here: Rig
            val rig = play(switch(true), AnyOrder(plan = { n, a -> if (n == 1) case.change(a) else a }), start, press("Plan"), { v ->
                assertEquals(case.name, listOf(Phase.READY, case.why, 0), listOf(v.phase, v.go.why, here.plays.size))
                assertEquals(case.name, "no Go | W1 \u00B7 ${case.status}", bar(v).status)
                assertNull("${case.name}: Plan is dead", key(v, "Plan"))
                assertFalse("${case.name}: and its tap counts for nothing", here.turns.tap(Tap.Go(v.plan!!.id, byPlan = true)) || here.turns.tap(Tap.Plan))
                press("Go")(v)
            }, { v ->
                assertEquals("${case.name}: the next path needs no look", listOf(Phase.READY, null, 1), listOf(v.phase, v.go.why, here.plays.size))
                Tap.End
            }) { here = this }
            assertEquals(case.name, 1, rig.plays.size)
            // with the switch off the bar says what it said before this order, and Plan is dead in front of a path
            play(switch(false), AnyOrder(plan = { n, a -> if (n == 1) case.change(a) else a }), start, press("Plan"), { v ->
                assertEquals(case.name, listOf(Phase.READY, null, null), listOf(v.phase, v.go.why, key(v, "Plan")))
                val status = bar(v).status
                assertFalse("${case.name}: $status", "no Go" in status || WhyGo.entries.any { why -> why.text != null && why.text in status })
                Tap.End
            })
        }
    }

    @Test
    fun `a line that only informs does not stop the move - as the PC names it, to the letter`() {
        for (line in listOf("\u6C34\u706B 10/11", "\u706B stays 93%", "Grid: only the first batch clears.", "2\u6D88 (1 turn) is over.")) {
            fun change(info: String) = { n: Int, a: String -> if (n == 1) a.warn(line).replace("\"infos\": []", "\"infos\": [\"$info\"]") else a }
            assertEquals(line, 1, play(switch(true), AnyOrder(plan = change(line)), start, press("Plan"), { Tap.End }).plays.size)
            assertEquals("$line: almost the same line", 0, play(switch(true), AnyOrder(plan = change("$line ")), start, press("Plan"), { Tap.End }).plays.size)
        }
    }

    @Test
    fun `the arena - after the read of the text the icon of the enemy has a rule, and the path waits for Go`() {
        val read = recorded("enemy_text")
        val asked = read[1].answer.replaceFirst("{", "{${AnyOrder.PLAIN}, ")
        val steps = read[3].answer.replaceFirst("{", "{${AnyOrder.PLAIN}, ")
        val good = AnyOrder(plan = { n, a -> if (n == 1) asked else a.replace("\"enemy_icon\": \"unknown\"", "\"enemy_icon\": \"combo_floor:5\"") })
        val act = { i: Int, r: Request -> if (r.call == "session/wave") Act.Answer(200, steps) else good(i, r) }
        val rig = play(switch(true), act, { Tap.Start(Settings()) }, press("Plan"), press("Enemy read"), press("No rule"), press("Plan"), { v ->
            assertEquals(listOf(Phase.READY, WhyGo.ENEMY), listOf(v.phase, v.go.why))
            assertEquals("no Go | W1 \u00B7 plain | Read the enemy before Go. 6 combos, first 5. The enemy icon reads `combo_floor:5`: does the path obey its rule?", bar(v).status)
            Tap.End
        }) { picture = { i -> dev.autospinner.client.net.Frame(byteArrayOf(0, i.toByte()), clock.now(), phone, dev.autospinner.client.net.Format.RECORDER).also { clock.pass(130) } } }
        assertEquals(0, rig.plays.size)
    }

    @Test
    fun `the real service - after a move without damage the path waits for Go, a warning that Stop cut away waits in front of the next path, and so does another enemy that nobody told the PC of`() {
        var plans = 0
        val rows = recorded("no_go_eye")
        lateinit var here: Rig
        fun eyes(v: View) = listOf(v.phase, v.go.why, key(v, "Plan"), still in bar(v).status)
        val rig = play(switch(true), Rig.follow(rows, errors) { i, row ->
            if (row.call != "plan" || ++plans != 3) Act.Answer(row.status, row.answer)
            else Act.Silence.also { here.turns.tap(Tap.Stop) } // call 11: Stop cuts the answer that has the warning, and nobody reads it
        }, start, press("Plan"), { v ->
            assertEquals(listOf(Phase.READY, WhyGo.WARNING, null, true), eyes(v)) // the first path was played at once
            press("Go")(v)
        }, { v ->
            assertEquals(listOf(Phase.IDLE, "Stopped"), listOf(v.phase, v.text))
            press("Plan")(v)
        }, { v ->
            assertEquals("the plan has no warning of its own", emptyList<String>(), v.plan!!.warnings)
            assertEquals(listOf(Phase.READY, WhyGo.WARNING, null, true), eyes(v))
            press("Stop")(v)
        }, press("Plan"), { v ->
            assertEquals(listOf(Phase.READY, WhyGo.WARNING, null, true), eyes(v))
            press("Go")(v)
        }, { v ->
            assertEquals("after his Go nothing is left to read", listOf<Any?>(Phase.READY, null, false), listOf(v.phase, v.go.why, still in bar(v).status))
            press("Stop")(v) // he ends this wave with his own hand, and he does not tap Next wave
        }, press("Plan"), { v ->
            assertEquals(listOf(Phase.READY, WhyGo.WARNING, emptyList<String>()), listOf(v.phase, v.go.why, v.plan!!.warnings))
            assertEquals("no Go | W1 \u00B7 plain | Read the warning before Go. ${v.plan!!.brief}. Another enemy? New battle or wave: tap Next wave. The same enemy: tap Go.", bar(v).status)
            Tap.End
        }) { here = this }
        assertEquals(listOf(3, rows.map { it.call }), listOf(rig.plays.size, rig.service.calls))
    }

    // ---- between the tap and the move

    @Test
    fun `a finger on the game, a Stop and a Fold between the tap on Plan and its move - nothing is played`() {
        for (what in listOf("finger", "Stop", "Fold")) for (at in listOf("session/wave", "plan", "ticket", "confirm", "MOVING")) {
            val name = "$what at $at"
            lateinit var here: Rig
            var steps = 0
            var counts = true
            fun comes() {
                if (what == "finger") hands.incrementAndGet() else counts = here.turns.tap(if (what == "Stop") Tap.Stop else Tap.Fold)
            }
            val first = if (at == "session/wave") arrayOf(start, press("Auto"), press("Plan")) else arrayOf(start, press("Plan")) // the PC is in auto-wave after a Stop: Plan makes the step to preview first
            val auto = at == "session/wave"
            val act = AnyOrder(comes = { call, n ->
                if (auto && call == "plan" && n == 1) here.turns.tap(Tap.Stop)
                else if (call == at && n == (if (auto) 2 else 1)) comes()
                false
            })
            val rests = { v: View ->
                steps++
                assertEquals(name, 0, here.plays.size)
                if (what == "finger" && (at == "plan" || auto)) {
                    // the path is not lost: it waits, and a new tap on Plan is its word
                    assertEquals(name, listOf(Phase.READY, "touched", null), listOf(v.phase, v.code, v.go.why))
                    assertEquals(name, "no Go | W1 \u00B7 plain | You touched the game: nothing was played. 6 combos, first 5", bar(v).status)
                } else {
                    val words = if (what == "finger") "You touched the game: nothing was played. Tap Plan again." else "Stopped [stopped]"
                    assertEquals(name, listOf(Phase.IDLE, "no Go | W1 \u00B7 plain | $words", false), listOf(v.phase, bar(v).status, v.folded))
                }
                if (what == "Fold") Tap.Fold else press("Plan")(v)
            }
            val rig = play(switch(true), act, *first, rests, { v ->
                assertEquals(name, listOf(if (what == "Fold") Phase.IDLE else Phase.READY, what == "Fold"), listOf(v.phase, v.folded)) // the next tap on Fold folds the bar
                Tap.End
            }) {
                here = this
                if (at == "MOVING") onView = { v -> if (v.phase == Phase.MOVING && steps == 0) comes() }
            }
            assertTrue("$name: the tap counts", counts)
            assertEquals("$name: one move, for the tap after it", if (what == "Fold") 0 else 1, rig.plays.size)
            if (at == "MOVING" || (what == "finger" && (at == "ticket" || at == "confirm"))) assertEquals("$name: the PC hears it", "not_sent", rig.told().first())
        }
    }

    @Test
    fun `a finger that was on the game before the tap or comes after the move stops nothing - and without the switch all is as before`() {
        val touch = { call: String, n: Int -> false.also { if (call == "result" || (call == "plan" && n == 2)) hands.incrementAndGet() } }
        val rig = play(switch(true), AnyOrder(comes = touch), start, { v -> press("Plan")(v).also { hands.incrementAndGet() } }, { v ->
            assertEquals(listOf(Phase.READY, null), listOf(v.phase, v.code))
            press("Plan")(v)
        }, { Tap.End })
        assertEquals(2, rig.plays.size)
        val off = play(switch(false), AnyOrder(comes = { call, _ -> false.also { if (call != "session/start") hands.incrementAndGet() } }), start, press("Plan"), { v ->
            assertEquals(listOf(Phase.READY, null), listOf(v.phase, v.code))
            press("Go")(v)
        }, { Tap.End }) {
            onView = { v -> if (v.phase in setOf(Phase.PLANNING, Phase.CHECKING, Phase.MOVING)) assertFalse("Fold in ${v.phase}", v.takes(Button.FOLD) || turns.tap(Tap.Fold)) }
        }
        assertEquals(1, off.plays.size)
    }

    @Test
    fun `Fold is alive as a Stop only from a tap on Plan with the switch on until its move`() {
        val alive = LinkedHashMap<String, Boolean>()
        play(switch(true), AnyOrder(), start, press("Plan"), press("Go"), press("Auto"), { Tap.End }) {
            var auto = 0
            onView = { v ->
                if (v.phase !in setOf(Phase.OFF, Phase.STARTING, Phase.CLOSED)) alive["${plays.size} ${if (v.auto) "auto " else ""}${v.phase}"] = v.takes(Button.FOLD)
                assertEquals("${v.phase}", v.go.turn && v.phase != Phase.MOVING, bar(v).fold!!.tap != null && v.phase !in setOf(Phase.OFF, Phase.IDLE, Phase.UNSURE))
                if (v.auto && auto++ == 0) turns.tap(Tap.Stop)
            }
        }
        val turn = listOf("0 PLANNING", "0 CHECKING", "0 MOVING")
        assertEquals(alive.keys.associateWith { it in turn || it.endsWith("IDLE") }, alive)
        assertTrue("$alive", alive.keys.containsAll(turn + listOf("1 WATCHING", "1 PLANNING", "1 READY", "1 CHECKING", "1 MOVING", "2 WATCHING", "2 PLANNING", "2 READY", "2 STEPPING")))
    }

    // ---- the switch

    @Test
    fun `the switch - OFF from the start, it changes at once and is stored, the marks stay, Back keeps it, nothing goes to the PC, and only the panel has it`() {
        lateinit var here: Rig
        val rig = play(switch(false), AnyOrder(), start, press("Strategy"), { v -> Tap.Mark("--clear-all", "w").also { assertFalse(v.go.on) } }, flip, { v ->
            assertEquals(listOf(true, mapOf("--clear-all" to "w")), listOf(v.go.on, v.panel!!.flags()))
            assertEquals("no Go | W1 \u00B7 plain | no Go is ON: Plan plays the path at once, one move for each tap", bar(v).status)
            assertTrue(bar(v).panel!!.noGo)
            Tap.NoGo
        }, { v ->
            assertEquals(listOf(false, "W1 \u00B7 plain | no Go is OFF: each path waits for Go", false), listOf(v.go.on, bar(v).status, bar(v).panel!!.noGo))
            Tap.NoGo
        }, press("Back"), { v ->
            assertEquals(listOf(Phase.IDLE, "no Go | W1 \u00B7 plain"), listOf(v.phase, bar(v).status))
            assertEquals("nothing went to the PC", listOf("session/start"), here.service.calls)
            Tap.Fold
        }, { v -> Tap.Unfold.also { assertTrue(v.folded) } }, { v ->
            assertTrue("a fold changes nothing", v.go.on && bar(v).status.startsWith("no Go | "))
            press("Next wave")(v)
        }, press("Yes"), { v ->
            assertEquals("the next wave", listOf(2, true, 0), listOf(v.wave, v.go.on, here.plays.size))
            press("Plan")(v)
        }, { v ->
            assertEquals("Next wave played nothing, and the tap on Plan did", listOf(Phase.READY, 1), listOf(v.phase, here.plays.size))
            press("Stop")(v)
        }, start, { v -> // a new session
            assertTrue(v.go.on)
            Tap.End
        }) {
            here = this
            onView = { v -> if (v.phase != Phase.RULES) assertFalse("${v.phase}", v.takes(Button.NO_GO) || turns.tap(Tap.NoGo)) }
        }
        assertEquals(listOf(true, false, true), stored)
        assertEquals(listOf("session/start", "session/wave", "plan", "ticket", "confirm", "result", "result", "plan", "session/start", "session/stop"), rig.service.calls)
        assertFalse("a machine that nobody gives a switch", View(Phase.IDLE, "x", null, emptyList(), false, 1, false, null).go.on)
    }

    @Test
    fun `a service without the list - there is no panel to switch it off, so the stored switch does not count`() {
        // the answers of today, without a line that needs his eye: so nothing but the missing list makes these paths wait
        val rows = recorded("preview").map { row -> if (row.call == "plan") row.with(row.answer.replace(Regex("\"warnings\": \\[.*?]"), "\"warnings\": [], \"infos\": []").also { check(it != row.answer) }) else row }
        val start = { _: View -> Tap.Start(Settings(flags = mapOf("--first-combos" to "3+"))) }
        fun user() = arrayOf(start, { _: View -> Tap.Plan }, { v: View -> Tap.Replan(v.plan!!.id) }, { v: View -> Tap.Go(v.plan!!.id) })
        val (on, off) = listOf(true, false).map { with -> Rig(noGo = switch(with), act = Rig.follow(rows, errors)).use { it.run(*user()) } }
        assertEquals(emptyList<String>(), errors)
        assertTrue(on.views.none { it.go.on || it.go.turn || it.go.why != null || "no Go" in bar(it).status })
        assertEquals(off.views.map { listOf(it.phase, it.text, bar(it).status, bar(it).places.map { key -> key.tap?.button }) }, on.views.map { listOf(it.phase, it.text, bar(it).status, bar(it).places.map { key -> key.tap?.button }) })
    }

    @Test
    fun `auto is the same with the switch on - the same calls, the same moves and the same words behind no Go`() {
        val rows = recorded("rules_open") // a set, a path and its Go, auto that asks for the rules, and one turn of auto
        val list = { v: View -> v.panel!!.options.wave.first().let { Tap.Mark(it.id, it.choices.first().value) } }
        val (on, off) = listOf(true, false).map { with ->
            Rig(get = ByHand.TODAY, noGo = switch(with), act = Rig.follow(rows, errors)).use {
                it.run(start, press("Strategy"), list, press("Use"), press("Plan"), press("Go"), press("Plan"), press("Yes"), press("Auto"), press("Strategy"), press("Use"), press("Auto"))
            }
        }
        assertEquals(emptyList<String>(), errors)
        assertEquals(listOf(rows.map { it.call }, rows.map { it.call }), listOf(on.service.calls, off.service.calls))
        assertEquals(listOf(2, 2), listOf(on.plays.size, off.plays.size))
        fun turns(rig: Rig) = rig.views.filter { it.auto }.map { listOf(it.phase, it.text, bar(it).status.removePrefix("no Go | "), bar(it).places.map { key -> key.tap?.button }, bar(it).fold!!.tap) }
        assertTrue(turns(on).size > 5)
        assertEquals(turns(off), turns(on))
        assertTrue("the bar shows it always", on.views.filter { it.listed && it.phase != Phase.OFF }.all { bar(it).status.startsWith("no Go | ") })
    }

    private companion object {
        const val WORD = "nobody_looks"
    }
}
