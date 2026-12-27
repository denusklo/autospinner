package dev.autospinner.client.ui

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.Request
import dev.autospinner.client.net.recorded
import dev.autospinner.client.session.Tap
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.concurrent.TimeUnit

/**
 * Review 150, H1: a real finger that is down on the bar is known to the app until its UP, in each view and through each change of the view. So a finger that stays on the bar stops the next
 * move: the PC hears `not_sent`, the helper is not asked, the bar stays on the screen and says why. This is the rule of `MovesTest`, `a finger that stays on the bar - the move does not start,
 * ...` (master), asked here through the real `Panes` ([PaneRig]) for each view that the app shows before MOVING, in preview and in auto.
 */
class FingerOnBarTest {
    @get:Rule val hang: Timeout = Timeout(5, TimeUnit.MINUTES) // for a deadlock only

    /**
     * Where the real finger comes down on the bar: with view number [nth] of [phase] (from 1), or [afterMs] later, while the worker waits in that view. It then stays down.
     * [played]: the moves that the helper has played before the move that the finger must stop.
     */
    private class Spot(val phase: String, val nth: Int, val played: Int, val afterMs: Long = 0) {
        override fun toString() = "$phase $nth" + if (afterMs > 0) " +$afterMs ms" else ""
    }

    private val rows = recorded("not_sent") // start, plan, ticket, confirm (GO), result (not_sent)
    private val none = rows.last { it.call == "result" }.answer
    private val moved = recorded("preview").filter { it.call == "result" }.map { it.answer } // after a move that was sent: the board still moves; then the same wave, settled
    private val auto = recorded("auto") // start, plan, two wave steps, then two turns of auto: plan, ticket, confirm, result (the board still moves), result
    private val again = recorded("auto_again") // as auto, but the first confirm is refused and the service asks for another live picture ("... Looking again.")

    /** Preview: the same plan for each board (the service keeps no state here), its ticket and its GO, and for each move that was sent "the board still moves", then "the same wave". */
    private fun previewService(): (Int, Request) -> Act {
        var results = 0
        return { _, r ->
            Act.Answer(
                200,
                when (r.call) {
                    "session/start" -> rows[0].answer
                    "plan" -> rows[1].answer
                    "ticket" -> rows[2].answer
                    "confirm" -> rows[3].answer
                    "result" -> if (r.fields["touch"] == "not_sent") none else moved[results++ % 2]
                    else -> "{}"
                },
            )
        }
    }

    /** Auto, from the rows of a recorded conversation: [plans], [confirms] and [results] are the numbers of its rows, in the order in which the app asks. A call more gets the last row again. */
    private fun autoService(rows: List<dev.autospinner.client.net.Row>, plans: List<Int>, confirms: List<Int>, results: List<Int>): (Int, Request) -> Act {
        val asked = HashMap<String, Int>()
        fun next(call: String, of: List<Int>) = rows[of[minOf(asked.merge(call, 1, Int::plus)!! - 1, of.size - 1)]].answer
        return { _, r ->
            Act.Answer(
                200,
                when (r.call) {
                    "session/start" -> rows[0].answer
                    "session/wave" -> rows[3].answer
                    "plan" -> next("plan", plans)
                    "ticket" -> rows[5].answer
                    "confirm" -> next("confirm", confirms)
                    "result" -> if (r.fields["touch"] == "not_sent") none else next("result", results)
                    else -> "{}"
                },
            )
        }
    }

    /**
     * One overlay. The user taps [first] at "Wave 1" (Plan or Auto) and Go at each path (two at most). The finger comes down at [spot] and stays. The user closes the overlay when the app rests
     * again. Returns what is not as the rule says, for the message of the test; empty: the move did not start.
     */
    private fun stays(first: String, act: (Int, Request) -> Act, spot: Spot): List<String> {
        val rig = PaneRig(act)
        var step = 0
        var gos = 0
        var seen = 0
        var down = -1
        var last: Bar? = null
        rig.user = { bar ->
            if (down < 0 && rig.phase == spot.phase && ++seen == spot.nth) {
                val comes = {
                    rig.fingers.down()
                    down = rig.log.size
                    rig.log += "FINGER"
                }
                if (spot.afterMs == 0L) comes() else rig.clock.at(spot.afterMs, comes)
            }
            when {
                rig.views > 60 -> rig.close() // the app does another thing: the test must not go on for ever
                step == 0 && bar.status.endsWith("Wave 1") -> {
                    step = 1
                    rig.key(bar, first)
                }
                step == 1 && bar.keys[1].tap is Tap.Go && gos < 2 -> {
                    gos++
                    rig.key(bar, "Go")
                }
                step == 1 && rig.alive(bar).any { it != "Stop" } -> {
                    last = bar
                    rig.close()
                }
            }
        }
        rig.run()
        val wrong = ArrayList<String>()
        if (down < 0) return listOf("the finger never came: the app showed no such view (${rig.log})")
        if (rig.touches != spot.played) wrong += "the helper played ${rig.touches} move(s), and the rule permits ${spot.played}"
        val told = List(spot.played * 2) { "sent" } + "not_sent" // each move that was played has two answers: the board still moves, and the judgement
        if (rig.told() != told) wrong += "the PC heard ${rig.told()}, not $told"
        if (last?.status?.endsWith("${Moves.FINGER} [not_sent]") != true) wrong += "the bar says `${last?.status}`"
        if ("-BAR" in rig.log.drop(down)) wrong += "the bar left the screen under the finger"
        if (Pane.BAR !in rig.on) wrong += "the bar is not on the screen at the end"
        if (rig.lines.none { it == "move: not sent: ${Moves.FINGER}" }) wrong += "the log of the phone has no line for the move that was not sent"
        return wrong
    }

    private fun check(first: String, act: () -> (Int, Request) -> Act, spots: List<Spot>) {
        val wrong = spots.mapNotNull { spot -> stays(first, act(), spot).takeIf { it.isNotEmpty() }?.let { spot to it } }
        // first the views, so that a short message names each of them; then what happened at the first one
        val said = if (wrong.isEmpty()) "" else "${wrong.size} of ${spots.size}: ${wrong.joinToString(", ") { it.first.toString() }}. At ${wrong[0].first} (after ${wrong[0].first.played} move): ${wrong[0].second.joinToString("; ")}"
        assertEquals("the finger came down on the bar with this view and stayed there, and a move started (the views at which it happened)", "", said)
    }

    @Test
    fun `preview - a finger that stays on the bar from any view before MOVING stops the move, the PC hears not_sent, and the bar stays`() {
        check(
            "Plan", ::previewService,
            listOf(
                // the tap on Plan shows "Planning" two times (the tap, then the plan itself)
                Spot("IDLE", 1, played = 0), Spot("PLANNING", 1, played = 0), Spot("PLANNING", 2, played = 0), Spot("READY", 1, played = 0), Spot("CHECKING", 1, played = 0),
                // after the first move: the watch, its wait ("The board still moves."), the next plan, its path and its check
                Spot("WATCHING", 1, played = 1), Spot("WATCHING", 2, played = 1), Spot("WATCHING", 2, played = 1, afterMs = 300),
                Spot("PLANNING", 3, played = 1), Spot("READY", 2, played = 1), Spot("CHECKING", 2, played = 1),
            ),
        )
    }

    @Test
    fun `auto - a finger that stays on the bar from any view before MOVING stops the move, the PC hears not_sent, and the bar stays`() {
        val service = { autoService(auto, plans = listOf(4, 9), confirms = listOf(6, 11), results = listOf(7, 8, 12, 13)) }
        check(
            "Auto", service,
            listOf(
                Spot("IDLE", 1, played = 0), Spot("STEPPING", 1, played = 0), Spot("PLANNING", 1, played = 0), Spot("CHECKING", 1, played = 0),
                // the second turn of auto: no tap of the user is between the first move and it
                Spot("WATCHING", 1, played = 1), Spot("WATCHING", 2, played = 1), Spot("WATCHING", 2, played = 1, afterMs = 300),
                Spot("PLANNING", 2, played = 1), Spot("CHECKING", 2, played = 1),
            ),
        )
    }

    @Test
    fun `auto, the look again loop - a finger that stays on the bar from the first check, from the view of the wait or from the wait itself stops the move`() {
        // The first confirm is refused, and the service asks for another live picture: the bar says "... Looking again." (the second view of CHECKING), the app waits 400 ms, then a new ticket,
        // a new picture and the GO.
        assertTrue(again[6].answer, "Looking again." in again[6].answer && "\"after_ms\": 400" in again[6].answer)
        val service = { autoService(again, plans = listOf(4, 11), confirms = listOf(6, 8, 13), results = listOf(9, 10, 14, 15)) }
        check("Auto", service, listOf(Spot("CHECKING", 1, played = 0), Spot("CHECKING", 2, played = 0), Spot("CHECKING", 2, played = 0, afterMs = 200), Spot("PLANNING", 1, played = 0)))
    }

    @Test
    fun `the control - a finger that lifts from the bar delays the move, and then it is played, and with no finger the same user and service play two moves`() {
        // the same rig, service and user as above: so the tests above do not pass because nothing is ever played
        for ((first, act) in listOf("Plan" to previewService(), "Auto" to autoService(auto, plans = listOf(4, 9), confirms = listOf(6, 11), results = listOf(7, 8, 12, 13)))) {
            val rig = PaneRig(act)
            var step = 0
            var gos = 0
            var lifted = false
            rig.user = { bar ->
                if (rig.phase == "PLANNING" && !lifted) {
                    lifted = true
                    rig.fingers.down()
                    rig.clock.at(50) { rig.fingers.up() }
                }
                when {
                    rig.views > 60 -> rig.close()
                    step == 0 && bar.status.endsWith("Wave 1") -> {
                        step = 1
                        rig.key(bar, first)
                    }
                    step == 1 && bar.keys[1].tap is Tap.Go && gos < 2 -> {
                        gos++
                        rig.key(bar, "Go")
                    }
                    step == 1 && rig.alive(bar).any { it != "Stop" } -> rig.close()
                }
            }
            rig.run()
            assertEquals("$first: ${rig.log}", 2, rig.touches)
            assertEquals(first, listOf("sent", "sent", "sent", "sent"), rig.told())
            assertTrue("$first: ${rig.lines}", rig.lines.any { it.startsWith("move: waited ") && it != "move: waited 0 ms for the fingers" })
            assertEquals("$first: the windows go for each move and come back", 2, rig.log.indices.count { rig.log[it] == "UP" && "-BAR" in rig.log.subList(0, it) && rig.log[it + 1] == "+BAR" })
        }
    }

    @Test
    fun `the display of these tests makes the calls of Overlay to Panes`() {
        // `PaneRig.Screen` is written for this list: open; close; show: fold, or bar, the panel of the rules (work order 153), the pane "Board" (162) and the line at the top (172); hide: picture; unhide: back;
        // away: away; the path: off and on
        assertEquals(listOf("open", "close", "fold", "bar", "rules", "board", "result", "picture", "back", "away", "path", "path"), PaneRig.overlayCalls())
    }
}
