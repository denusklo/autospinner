package dev.autospinner.client.ui

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.HandBoard
import dev.autospinner.client.net.Request
import dev.autospinner.client.net.recorded
import dev.autospinner.client.session.BoardTap
import dev.autospinner.client.session.Tap
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.concurrent.TimeUnit

/**
 * Work order 162: the pane "Board" through the whole app, with the real rules of the windows ([PaneRig]): `Client`, the state machine, the HTTP client, `Moves`, `HiddenFrames`, `Fingers`, `KeyRest` and
 * `Panes`, and the places of the parts ([PadPlace]). The answers about the board are written by hand ([HandBoard]). `BoardPanesTest` has the rules of the window one by one, `BoardTurnsTest` the state
 * machine, `BoardPresenterTest` and `PadDrawingTest` what the bar and the pane show.
 */
class BoardPaneTest {
    @get:Rule val hang: Timeout = Timeout(5, TimeUnit.MINUTES) // for a deadlock only

    private val rows = recorded("not_sent") // start, plan, ticket, confirm (GO), result (not_sent)
    /** The bar of the first rest of a wave (work order 157: one line about the strategy, one time). */
    private val FIRST = "W1 \u00B7 plain | Tap Strategy to set your spin strategy"
    private val heart = 35 // the number of the key of the type Heart among the parts of the pane: 30 cells, then the six types

    /** The service: it cannot read the rune on 3,1 of a new picture. A plan with set cells counts them. */
    private fun service(): (Int, Request) -> Act = { _, r ->
        val plan = ByHand.with(rows[1].answer.replace(Regex("\"warnings\": \\[.*?]"), "\"warnings\": []"))
        Act.Answer(
            200,
            when (r.call) {
                "session/start" -> ByHand.with(rows[0].answer)
                "plan" -> (r.fields["cells"] as List<*>?)?.let { set ->
                    val cells = set.map { c -> (c as Map<*, *>).let { HandBoard.cell(it["cell"] as String, (it["base"] as String)[0], it["touch"] as Boolean) } }
                    HandBoard.with(plan.replace("[\"f1\"]", "[\"${r.fields["frame"]}\"]"), HandBoard.reading("${r.fields["frame"]}", cells = cells))
                } ?: HandBoard.refused("unknown_rune", HandBoard.UNKNOWN, listOf("3,1"))
                "ticket" -> rows[2].answer
                "confirm" -> rows[3].answer
                "result" -> recorded("preview").filter { it.call == "result" }[1].let { ByHand.with(it.answer) }
                else -> "{}"
            },
        )
    }

    @Test
    fun `one unknown rune is three taps - Board, the type, Use - no picture for it, the ring over the path, and the window has left the screen before each picture and before the move`() {
        val seen = LinkedHashMap<String, Any?>()
        var step = 0
        var old: Bar? = null
        var backAt = -1L
        val rig = PaneRig(service(), get = HandBoard.get())
        rig.user = { bar -> // no assertion here: the machine would go on after it
            when {
                rig.views > 60 -> rig.close().also { seen["too many views"] = rig.log.toList() }
                step == 0 && bar.status == FIRST -> {
                    step = 1
                    seen["before a plan: the eighth place"] = listOf(bar.places[7].label, bar.places[7].tap)
                    rig.key(bar, "Plan")
                }
                step == 1 && bar.board?.tap != null -> {
                    step = 2
                    seen["the refusal"] = bar.status
                    seen["Board in its first half second"] = rig.press(bar, "Board")
                    rig.clock.pass(KeyRest.DEAD_MS)
                    seen["Board after it"] = rig.press(bar, "Board")
                }
                step == 2 && bar.pad != null -> {
                    step = 3
                    old = bar
                    seen["the pane: the windows, the shields, the keys of the bar"] = listOf(rig.on.toSet(), rig.panes.shields, bar.places.filter { it.tap != null }.map { it.label })
                    seen["a type, a cell, Use and Back in the first half second"] = listOf(rig.touch(bar, heart), rig.touch(bar, 0), rig.press(bar, "Use"), rig.press(bar, "Back"))
                    seen["the keys of before the pane, by their old taps"] = listOf(Tap.Plan, Tap.Auto, Tap.Stop, Tap.Fold, Tap.Rules, BoardTap.Open).map { rig.tap(it) }
                    rig.clock.pass(KeyRest.DEAD_MS)
                    seen["Back"] = rig.press(bar, "Back")
                }
                step == 3 && bar.pad == null && bar.board?.tap != null -> {
                    step = 4
                    seen["Back: the pane is the shield of its place, and a second tap there is for nobody"] = listOf(rig.on.toSet(), rig.panes.shields, rig.blank.toSet(), rig.touch(old!!, heart), rig.log.count { it == "capture" })
                    backAt = rig.clock.now()
                    rig.clock.pass(200)
                    rig.key(bar, "Plan") // the shield is still there: the picture of this plan removes it
                }
                step == 4 && bar.board?.tap != null -> {
                    step = 5
                    seen["the window left for the picture"] = listOf(rig.left.last { it.first == Pane.BOARD }.second - backAt, rig.log.lastIndexOf("-BOARD") < rig.log.lastIndexOf("capture"), rig.log.count { it == "capture" })
                    rig.clock.pass(KeyRest.DEAD_MS)
                    seen["tap 1: Board"] = rig.press(bar, "Board")
                }
                step == 5 && bar.pad != null -> {
                    step = 6
                    rig.clock.pass(KeyRest.DEAD_MS)
                    seen["tap 2: the type"] = rig.touch(bar, heart)
                }
                step == 6 && bar.pad != null -> {
                    step = 7
                    seen["the pane has the rune"] = bar.pad!!.signs.filter { it.rune != null }.map { "${it.cell.column},${it.cell.row} ${it.rune!!.base} proposed=${it.proposed} selected=${it.selected}" }
                    seen["tap 3: Use, at once"] = rig.press(bar, "Use")
                }
                step == 7 && bar.keys[1].tap is Tap.Go -> {
                    step = 8
                    seen["the path: the first words, the pictures so far, the calls with set cells"] = listOf(bar.status.substringBefore(". 6 combos"), rig.log.count { it == "capture" }, rig.service.seen.count { "cells" in it.fields })
                    seen["a double tap on Use: the second tap, and one after half a second and after one second (all at the place of Go)"] = listOf(rig.press(bar, "Go"), rig.after(500) { rig.press(bar, "Go") }, rig.after(500) { rig.press(bar, "Go") })
                    seen["the other keys count after half a second"] = listOf("Re-plan", "Auto", "Next wave", "Stop").map { label -> rig.keys.takes((listOfNotNull(bar.fold) + bar.places).indexOfFirst { it.label == label }) }
                    seen["nothing was sent for these taps, and nothing moved"] = listOf(rig.service.calls.count { it == "ticket" }, rig.touches)
                    seen["the windows"] = rig.on.toSet()
                    seen["Go, one second and a half after the path came"] = listOf(rig.after(499) { rig.press(bar, "Go") }, rig.after(1) { rig.press(bar, "Go") })
                }
                step == 8 && rig.touches == 1 && bar.places.any { it.tap == Tap.Plan } -> {
                    step = 9
                    val log = rig.log.toList()
                    seen["the move: no window of the app but the watcher"] = log.subList(0, log.indexOf("UP")).filter { it[0] == '+' || it[0] == '-' }.groupBy { it.drop(1) }.filter { (name, all) -> name != "WATCHER" && all.last()[0] == '+' }.keys.toList()
                    rig.close()
                }
            }
        }
        rig.run()
        val expected = linkedMapOf<String, Any?>(
            "before a plan: the eighth place" to listOf("Board", null),
            "the refusal" to "W1 \u00B7 plain | Look at the game. A rune is not known. Look at the red cells. Tap Board to set it.",
            "Board in its first half second" to false,
            "Board after it" to true,
            "the pane: the windows, the shields, the keys of the bar" to listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.BOARD), emptySet<Pane>(), listOf("Use", "Back")),
            "a type, a cell, Use and Back in the first half second" to List(4) { false },
            "the keys of before the pane, by their old taps" to List(6) { false },
            "Back" to true,
            "Back: the pane is the shield of its place, and a second tap there is for nobody" to listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.BOARD), setOf(Pane.BOARD), setOf(Pane.BOARD), false, 1),
            "the window left for the picture" to listOf(200L, true, 2),
            "tap 1: Board" to true,
            "tap 2: the type" to true,
            "the pane has the rune" to listOf("3,1 h proposed=false selected=true"),
            "tap 3: Use, at once" to true,
            "the path: the first words, the pictures so far, the calls with set cells" to listOf("W1 \u00B7 plain | Your runes: 3,1 Heart", 2, 1),
            "a double tap on Use: the second tap, and one after half a second and after one second (all at the place of Go)" to List(3) { false },
            "the other keys count after half a second" to List(4) { true },
            "nothing was sent for these taps, and nothing moved" to listOf(0, 0),
            "the windows" to setOf(Pane.WATCHER, Pane.BAR, Pane.PATH),
            "Go, one second and a half after the path came" to listOf(false, true),
            "the move: no window of the app but the watcher" to emptyList<String>(),
        )
        for ((name, value) in expected) assertEquals(name, value, seen[name])
        assertEquals(expected.keys.toList(), seen.keys.toList())
        assertTrue("the log of the phone has the phase and no rune: ${rig.lines}", rig.lines.any { it.startsWith("BOARD wave 1") } && rig.lines.none { "Heart" in it || "3,1" in it })
    }

    @Test
    fun `a pane that cannot be removed stops the turn - no picture is taken with it, and no move begins`() {
        // (1) a picture: the shield of the pane is still on the screen when Plan is tapped, and the window manager cannot remove it
        val seen = LinkedHashMap<String, Any?>()
        var step = 0
        var rig = PaneRig(service(), get = HandBoard.get())
        rig.user = { bar ->
            when {
                rig.views > 40 -> rig.close().also { seen["too many views"] = rig.log.toList() }
                step == 0 && bar.status == FIRST -> {
                    step = 1
                    rig.key(bar, "Plan")
                }
                step == 1 && bar.board?.tap != null -> {
                    step = 2
                    seen["Board"] = rig.tap(BoardTap.Open)
                }
                step == 2 && bar.pad != null -> {
                    step = 3
                    seen["Back"] = rig.key(bar, "Back")
                }
                step == 3 && bar.places[0].tap == Tap.Plan -> {
                    step = 4
                    rig.stuck += Pane.BOARD
                    seen["Plan"] = rig.key(bar, "Plan")
                }
                step == 4 && bar.places[0].tap == Tap.Plan -> {
                    step = 5
                    seen["the turn stopped: the bar, the calls, the pictures, the pane"] = listOf(bar.status, rig.service.calls, rig.log.count { it == "capture" }, Pane.BOARD in rig.on)
                    rig.stuck.clear()
                    rig.close()
                }
            }
        }
        rig.run()
        assertEquals(
            linkedMapOf<String, Any?>(
                "Board" to true, "Back" to true, "Plan" to true,
                "the turn stopped: the bar, the calls, the pictures, the pane" to listOf("W1 \u00B7 plain | No picture of the screen: BOARD cannot be removed [no_capture]", listOf("session/start", "plan"), 1, true),
            ),
            seen as Map<String, Any?>,
        )
        // (2) a move: a pane is on the screen when the helper is to play (it came after the live picture, by a fault that this test makes), and it cannot be removed
        seen.clear()
        step = 0
        rig = PaneRig(service(), get = HandBoard.get())
        rig.onCapture = { number ->
            if (number == 2) { // the live picture was taken: the GO will come for it
                rig.panes.board(true)
                rig.stuck += Pane.BOARD
            }
        }
        rig.user = { bar ->
            when {
                rig.views > 40 -> rig.close().also { seen["too many views"] = rig.log.toList() }
                step == 0 && bar.status == FIRST -> {
                    step = 1
                    rig.key(bar, "Plan")
                }
                step == 1 && bar.board?.tap != null -> {
                    step = 2
                    rig.tap(BoardTap.Open)
                }
                step == 2 && bar.pad != null -> {
                    step = 3
                    rig.tap(bar.pad!!.keys[heart].tap!!)
                }
                step == 3 && bar.pad != null -> {
                    step = 4
                    rig.key(bar, "Use")
                }
                step == 4 && bar.keys[1].tap is Tap.Go -> {
                    step = 5
                    seen["Go"] = rig.key(bar, "Go")
                }
                step == 5 && rig.alive(bar).contains("Plan") -> {
                    step = 6
                    seen["no move: the touches, what the PC heard, the windows"] = listOf(rig.touches, rig.told(), rig.on.toSet())
                    rig.stuck.clear()
                    rig.close()
                }
            }
        }
        rig.run()
        assertEquals(linkedMapOf<String, Any?>("Go" to true, "no move: the touches, what the PC heard, the windows" to listOf(0, listOf("not_sent"), setOf(Pane.WATCHER, Pane.BAR, Pane.BOARD))), seen as Map<String, Any?>)
        assertTrue("the log of the phone names the reason: ${rig.lines}", rig.lines.any { "The windows of the app did not go away" in it })
    }
}
