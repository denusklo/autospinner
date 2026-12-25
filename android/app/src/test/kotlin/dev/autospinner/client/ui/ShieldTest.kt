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
 * Review 150, M1, through the whole app with the real rules of the windows ([PaneRig]): the place of a key whose tap sends the window of the bar away takes no tap for the game in the half
 * second after that tap. Three keys do that: Fold (the bar folds), and Go and Auto (the bar leaves for the move). The handle does the same to its own window. `PanesTest` has the rules of the
 * shield one by one.
 */
class ShieldTest {
    @get:Rule val hang: Timeout = Timeout(5, TimeUnit.MINUTES) // for a deadlock only

    private val rows = recorded("not_sent") // start, plan, ticket, confirm (GO), result (not_sent)
    private val moved = recorded("preview").filter { it.call == "result" }.map { it.answer } // the board still moves; the same wave, settled
    private val auto = recorded("auto").filterIndexed { i, _ -> i != 1 && i != 2 } // start, the step to auto, then two turns: plan, ticket, confirm, result, result

    @Test
    fun `a second tap on the place of Fold is for nobody - the window of the bar stays for half a second as a shield, and the window of the handle does the same after the tap on it`() {
        val seen = LinkedHashMap<String, Any?>()
        var step = 0
        var rest: Bar? = null
        val rig = PaneRig({ _, r -> Act.Answer(200, if (r.call == "session/start") rows[0].answer else "{}") })
        rig.user = { bar -> // no assertion here: the machine would go on after it
            when {
                rig.views > 20 -> rig.close().also { seen["too many views"] = rig.log.toList() }
                step == 0 && bar.status == "Wave 1" -> {
                    step = 1
                    rest = bar
                    rig.clock.pass(KeyRest.DEAD_MS) // the user reads the bar
                    seen["the tap on Fold counts"] = rig.press(bar, "Fold")
                }
                step == 1 && bar.folded -> {
                    step = 2
                    val from = rig.clock.now()
                    seen["at the fold: the windows, the shields, what draws nothing"] = listOf(rig.on.toSet(), rig.panes.shields, rig.blank.toSet())
                    rig.clock.pass(200)
                    // the second tap on the place of Fold ("did my tap count?"): the finger lands on the window of the bar, and no key of the bar passes it on
                    rig.fingers.down(Pane.BAR)
                    seen["200 ms: the bar is on the screen"] = Pane.BAR in rig.on
                    seen["200 ms: a click on Fold, Plan, Auto, Next wave, Stop; on the handle; the taps themselves"] =
                        listOf("Fold", "Plan", "Auto", "Next wave", "Stop").map { rig.press(rest!!, it) } + rig.pressHandle() + listOf(Tap.Fold, Tap.Plan, Tap.Auto, Tap.Stop).map { rig.tap(it) }
                    rig.fingers.up(Pane.BAR)
                    rig.clock.pass(299)
                    seen["499 ms: the bar is on the screen"] = Pane.BAR in rig.on
                    rig.clock.pass(1)
                    seen["500 ms: the windows, and when the bar left"] = listOf(rig.on.toSet(), rig.left.last().first, rig.left.last().second - from)
                    seen["the handle takes its tap now"] = rig.pressHandle()
                }
                step == 2 && !bar.folded -> {
                    step = 3
                    val from = rig.clock.now()
                    seen["at the unfold: the windows, the shields, what draws nothing"] = listOf(rig.on.toSet(), rig.panes.shields, rig.blank.toSet())
                    seen["0 ms: a second click on the handle, a click on Plan"] = listOf(rig.pressHandle(), rig.press(bar, "Plan"))
                    rig.clock.pass(KeyRest.DEAD_MS - 1)
                    seen["499 ms: the handle is on the screen; a click on it, a click on Plan"] = listOf(Pane.HANDLE in rig.on, rig.pressHandle(), rig.press(bar, "Plan"))
                    rig.clock.pass(1)
                    seen["500 ms: the windows, and when the handle left"] = listOf(rig.on.toSet(), rig.left.last().first, rig.left.last().second - from)
                    seen["the keys of the bar count now"] = rig.keys.takes(1)
                    rig.close()
                }
            }
        }
        rig.run()
        val expected = linkedMapOf<String, Any?>(
            "the tap on Fold counts" to true,
            "at the fold: the windows, the shields, what draws nothing" to listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.HANDLE), setOf(Pane.BAR), setOf(Pane.BAR)),
            "200 ms: the bar is on the screen" to true,
            "200 ms: a click on Fold, Plan, Auto, Next wave, Stop; on the handle; the taps themselves" to List(10) { false },
            "499 ms: the bar is on the screen" to true,
            "500 ms: the windows, and when the bar left" to listOf(setOf(Pane.WATCHER, Pane.HANDLE), Pane.BAR, KeyRest.DEAD_MS),
            "the handle takes its tap now" to true,
            "at the unfold: the windows, the shields, what draws nothing" to listOf(setOf(Pane.WATCHER, Pane.BAR, Pane.HANDLE), setOf(Pane.HANDLE), emptySet<Pane>()),
            "0 ms: a second click on the handle, a click on Plan" to listOf(false, false),
            "499 ms: the handle is on the screen; a click on it, a click on Plan" to listOf(true, false, false),
            "500 ms: the windows, and when the handle left" to listOf(setOf(Pane.WATCHER, Pane.BAR), Pane.HANDLE, KeyRest.DEAD_MS),
            "the keys of the bar count now" to true,
        )
        assertEquals(expected, seen as Map<String, Any?>)
        assertEquals("nothing went to the PC but the start and the end, no picture, no touch", listOf(listOf("session/start", "session/stop"), 0, 0), listOf(rig.service.calls, rig.log.count { it == "capture" }, rig.touches))
        assertEquals("each window came and left one time more than at the start: no window was added or removed twice", listOf("+WATCHER", "+BAR", "+HANDLE", "-BAR", "+BAR", "-HANDLE"), rig.log.filter { it[0] == '+' || it[0] == '-' })
    }

    @Test
    fun `the bar leaves for a move half a second after the last tap at the soonest - the tap on Go and the tap on Auto, each with a second tap on the same place`() {
        // The rule of `Moves.ready` (master): no move sooner than half a second after a touch that the app saw. So the place of Go and of Auto is the window of the bar for that time, and a
        // second tap there lands on the bar and delays the move again.
        var results = 0
        val preview: (Int, Request) -> Act = { _, r ->
            Act.Answer(200, when (r.call) { "session/start" -> rows[0].answer; "plan" -> rows[1].answer; "ticket" -> rows[2].answer; "confirm" -> rows[3].answer; "result" -> moved[results++ % 2]; else -> "{}" })
        }
        val turns: (Int, Request) -> Act = { i, r -> Act.Answer(200, if (r.call == "session/stop") "{}" else auto[minOf(i, auto.size - 1)].answer) }
        for ((key, act) in listOf("Go" to preview, "Auto" to turns)) {
            val rig = PaneRig(act)
            var step = 0
            var last = -1L // the time of the last real tap
            var landed: Boolean? = null
            fun tap(bar: Bar) { // a real finger: DOWN and UP on the window of the bar, and the click comes with the UP
                rig.fingers.down(Pane.BAR)
                rig.fingers.up(Pane.BAR)
                last = rig.clock.now()
                rig.key(bar, key)
                rig.clock.at(300) { // the second tap on the same place, while the app works
                    landed = Pane.BAR in rig.on
                    rig.fingers.down(Pane.BAR)
                    rig.fingers.up(Pane.BAR)
                    last = rig.clock.now()
                }
            }
            rig.user = { bar ->
                when {
                    rig.views > 60 -> rig.close()
                    step == 0 && bar.status.endsWith("Wave 1") -> {
                        step = 1
                        if (key == "Auto") tap(bar).also { step = 2 } else rig.key(bar, "Plan")
                    }
                    step == 1 && bar.keys[1].tap is Tap.Go -> {
                        step = 2
                        tap(bar)
                    }
                    step == 2 && rig.alive(bar).any { it != "Stop" } -> rig.close()
                }
            }
            rig.run()
            val away = rig.left.first { it.first == Pane.BAR }.second
            assertEquals("$key: the second tap landed on the window of the bar", true, landed)
            assertEquals("$key: the bar left ${Fingers.QUIET_MS} ms after the last tap (the second one), and not sooner", Fingers.QUIET_MS, away - last)
            assertTrue("$key: then the helper played (${rig.log})", rig.touches >= 1 && rig.log.indexOf("-BAR") < rig.log.indexOf("UP"))
            assertEquals("$key: the PC heard that the move was sent", "sent", rig.told().first())
        }
    }
}
