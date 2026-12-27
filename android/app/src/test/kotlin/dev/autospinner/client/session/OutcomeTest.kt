package dev.autospinner.client.session

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.Row
import dev.autospinner.client.net.Settings
import dev.autospinner.client.net.WaveStep
import dev.autospinner.client.net.recorded
import dev.autospinner.client.net.withClears
import dev.autospinner.client.ui.ResultLine
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.concurrent.TimeUnit

/**
 * Work order 172, issue #165: from which view to which view the line of what a path clears is there ([View.clears], [Outcome]). The recorded conversations of `TurnsTest`, in which each plan got the field
 * `clears` with a rune type of its own ([withClears]): so a line says of which plan it is. The calls are the recorded ones: the line changes none.
 */
class OutcomeTest {
    @get:Rule val hang: Timeout = Timeout(10, TimeUnit.MINUTES) // for a deadlock only

    private val errors = java.util.Collections.synchronizedList(ArrayList<String>())
    private val three = mapOf("--first-combos" to "3+")
    private fun start(flags: Map<String, String> = three) = { _: View -> Tap.Start(Settings(flags = flags)) }
    private val plan = { _: View -> Tap.Plan }
    private val go = { v: View -> Tap.Go(v.plan!!.id) }
    private val stop = { _: View -> Tap.Stop }
    private val yes = { _: View -> Tap.Yes }
    private val no = { _: View -> Tap.No }
    private val next = { _: View -> Tap.Wave(WaveStep(next = true)) }
    private val auto = arrayOf<(View) -> Tap>({ Tap.Enemy }, yes, { Tap.Auto })

    /** The conversation [scene] with a line for each plan. Call number [at] gets another answer, and each call after it only the word that nothing is open. */
    private fun play(scene: String, vararg user: (View) -> Tap, at: Int = Int.MAX_VALUE, act: (Row) -> Act = { Act.Die }, set: Rig.() -> Unit = {}): Rig {
        var plans = 0
        val rows = recorded(scene).map { if (it.call == "plan" && "\"plan\"" in it.answer) it.withClears(plans++) else it }
        val good = Rig.follow(rows, errors)
        return Rig { i, r -> if (i < at) good(i, r) else if (i == at) act(rows[i]) else Act.Answer(200, if (r.call == "result") GONE else "{}") }.use { rig ->
            rig.set()
            rig.run(*user)
            assertEquals(emptyList<String>(), errors)
            if (at == Int.MAX_VALUE) assertEquals(rows.map { it.call }, rig.service.calls)
            rig
        }
    }

    /** For each phase in its order the rune types of the first batch of its line, one for each different view: "水" for the first plan, "火" for the second one; "-" no line. */
    private fun Rig.lines() = views.map { v -> v.phase to (v.clears?.let { c -> ResultLine.text(c).substringAfter(": ").take(1) } ?: "-") }.let { all -> all.filterIndexed { i, one -> i == 0 || one != all[i - 1] } }

    private fun List<Pair<Phase, String>>.shown() = filter { it.second != "-" }

    @Test
    fun `preview - the line comes with the path, stays while the finger moves and until the next plan is asked for`() {
        val rig = play("preview", start(), plan, { v -> Tap.Replan(v.plan!!.id) }, go)
        assertEquals(
            listOf(
                Phase.OFF to "-", Phase.STARTING to "-", Phase.IDLE to "-", Phase.PLANNING to "-", Phase.READY to "水", Phase.PLANNING to "-", // Re-plan: the next plan
                Phase.READY to "火", Phase.CHECKING to "火", Phase.MOVING to "火", Phase.WATCHING to "火", Phase.PLANNING to "-", Phase.READY to "木", Phase.CLOSED to "-",
            ),
            rig.lines(),
        )
        assertEquals("the line is the one of the plan on the screen", rig.last.plan!!.clears, rig.last.clears)
    }

    @Test
    fun `auto - no path is on the screen, and the line comes with the check of each plan and stays while the finger moves`() {
        val rig = play("auto", start(emptyMap()), plan, *auto, next, yes, plan)
        val turns = rig.lines().dropWhile { it.first != Phase.CHECKING }
        assertEquals(
            listOf(
                Phase.CHECKING to "火", Phase.MOVING to "火", Phase.WATCHING to "火", Phase.PLANNING to "-", Phase.CHECKING to "木", Phase.MOVING to "木", Phase.WATCHING to "木",
                Phase.CHANGED to "木", Phase.ASKING to "木", // after the last move it stays, also behind the question about the next wave
                Phase.STEPPING to "-", Phase.IDLE to "-", Phase.PLANNING to "-", Phase.READY to "光", Phase.CLOSED to "-",
            ),
            turns,
        )
        // a Stop on that question ends it, although the move was played
        val stopped = play("auto", start(emptyMap()), plan, *auto, next, stop, at = recorded("auto").indexOfLast { it.call == "session/wave" })
        assertEquals(listOf(Phase.CHANGED to "木", Phase.ASKING to "木", Phase.CHANGED to "-"), stopped.lines().dropLast(1).takeLast(3))
        assertEquals("the question of Enemy read is in front of the first path, and the step ends the line", listOf(Phase.READY to "水", Phase.ASKING to "水"), rig.lines().takeWhile { it.first != Phase.CHECKING }.shown())
    }

    @Test
    fun `a plan that leaves without a move takes its line with it - a refusal, a move that was not sent, a Stop`() {
        val refused = play("board_changed", start(), plan, go)
        assertEquals(listOf(Phase.CHECKING to "水", Phase.IDLE to "-"), refused.lines().dropLast(1).takeLast(2))
        val none = play("not_sent", start(), plan, go) { played = { Played.NotSent("too late for the DOWN") } }
        assertEquals("nothing was played", listOf(Phase.READY to "水", Phase.CHECKING to "水", Phase.MOVING to "水", Phase.IDLE to "-"), none.lines().dropLast(1).takeLast(4))
        // a Stop with the path on the screen; the answer No leaves the path and its line
        val rows = recorded("not_sent")
        for ((tap, line) in listOf(stop to (Phase.IDLE to "-"), next to (Phase.ASKING to "水"))) {
            val user = listOfNotNull(start(), plan, tap, no.takeIf { line.first == Phase.ASKING })
            val rig = play("not_sent", *user.toTypedArray(), at = 2) { Act.Answer(200, rows.last().answer) }
            val after = rig.lines().dropWhile { it.first != Phase.READY }
            assertEquals("$line", listOf(Phase.READY to "水", line) + (if (line.first == Phase.ASKING) listOf(Phase.READY to "水") else emptyList()) + (Phase.CLOSED to "-"), after)
        }
    }

    @Test
    fun `after a move the line stays also when nobody is sure of it - and a Stop while the finger moves ends it at the rest`() {
        val unsure = play("uncertain", start(), plan, go) { played = { p -> clock.pass(p.events.last().ms.toLong()); Played.Uncertain("fault") } }
        assertEquals(listOf(Phase.MOVING to "水", Phase.WATCHING to "水", Phase.IDLE to "水"), unsure.lines().dropLast(1).takeLast(3))
        // the result is lost: nobody knows the wave, and the line is still about the move that was played
        val at = recorded("preview").indexOfFirst { it.call == "result" }
        val lost = play("preview", start(), plan, { v -> Tap.Replan(v.plan!!.id) }, go, at = at)
        assertEquals(listOf(Phase.WATCHING to "火", Phase.UNSURE to "火"), lost.lines().dropLast(1).takeLast(2))
        val stopped = play("auto", start(emptyMap()), plan, *auto, at = 9, act = { row -> Act.Answer(200, row.answer) }) {
            played = { p ->
                assertTrue("the finger is down: the Stop waits for the UP", turns.tap(Tap.Stop))
                clock.pass(p.events.last().ms.toLong())
                Played.Sent(p.atMs, clock.now())
            }
        }
        assertEquals("Stopped", stopped.last.text)
        assertEquals(listOf(Phase.MOVING to "火", Phase.WATCHING to "火", Phase.IDLE to "-"), stopped.lines().dropLast(1).takeLast(3))
    }

    @Test
    fun `a fold ends the line, and the view of the unfold does not bring it back`() {
        val unsure = play("uncertain", start(), plan, go, { v -> assertTrue("the line of the move is there at rest", v.clears != null); Tap.Fold }, { Tap.Unfold }) { played = { p -> clock.pass(p.events.last().ms.toLong()); Played.Uncertain("fault") } }
        val last = unsure.views.filter { it.phase == Phase.IDLE }.takeLast(3)
        assertEquals(listOf(false, true, false), last.map { it.folded })
        assertEquals(listOf(true, false, false), last.map { it.clears != null })
        assertEquals("the rest of the view is the one of before", listOf(last[0].text, last[0].look), listOf(last[2].text, last[2].look))
    }

    @Test
    fun `the end of the battle ends the line - it was there while the app watched the board, and nothing brings it back`() {
        val rig = play("battle_over", start(), plan, go, next, no, next, yes, plan)
        val after = rig.lines().dropWhile { it.first != Phase.WATCHING }
        assertEquals(listOf(Phase.WATCHING to "水", Phase.OVER to "-", Phase.ASKING to "-", Phase.OVER to "-", Phase.ASKING to "-", Phase.STEPPING to "-", Phase.IDLE to "-", Phase.PLANNING to "-", Phase.READY to "火", Phase.CLOSED to "-"), after)
    }

    @Test
    fun `an answer without the field - no line in any view, and the same views`() {
        val rows = recorded("preview")
        val rig = Rig(act = Rig.follow(rows, errors)).use { it.run(start(), plan, { v -> Tap.Replan(v.plan!!.id) }, go) }
        assertEquals(emptyList<String>(), errors)
        assertTrue(rig.views.all { it.clears == null })
        assertNull(rig.last.plan!!.clears)
        assertEquals(rig.views.map { listOf(it.phase, it.text, it.look) }, play("preview", start(), plan, { v -> Tap.Replan(v.plan!!.id) }, go).views.map { listOf(it.phase, it.text, it.look) })
    }

    private companion object {
        const val GONE = """{"refused": {"code": "plan_gone", "text": "no open move with this plan", "cells": [], "again": "new_plan"}, "auto": null}"""
    }
}
