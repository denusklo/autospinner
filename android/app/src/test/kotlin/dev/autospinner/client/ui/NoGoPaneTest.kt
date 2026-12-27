package dev.autospinner.client.ui

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.AnyOrder
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.Request
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.concurrent.TimeUnit

/**
 * Work order 172, issue #166: the switch "no Go" through the whole app, with the real rules of the windows, the real fingers and the half second of each key ([PaneRig]): `Client`, the state machine, `Moves`, `Fingers`,
 * `KeyRest`, `Panes`. `NoGoTest` has the state machine alone, and each reason for which a path waits.
 */
class NoGoPaneTest {
    @get:Rule val hang: Timeout = Timeout(5, TimeUnit.MINUTES) // for a deadlock only

    private val front = "no Go | W1 \u00B7 plain"

    /** One overlay. The user does [steps] in their order, each one at the first bar at which it says true. After the last one he closes the overlay at the next bar that waits for him. */
    private fun play(act: (Int, Request) -> Act, vararg steps: PaneRig.(Bar) -> Boolean, noGo: Boolean = true, noTouch: Boolean = false, set: (PaneRig) -> Unit = {}): PaneRig {
        val rig = PaneRig(act, noTouch = noTouch, get = ByHand.STAYS, noGo = noGo)
        set(rig)
        var step = 0
        rig.user = { bar ->
            val waits = bar.folded || rig.phase in setOf("IDLE", "READY", "UNSURE") || (rig.phase == "OFF" && rig.views > 1) // a bar that waits for the user, and he does nothing: nothing more would come
            if (rig.views > 80) rig.close() else if (step < steps.size && steps[step](rig, bar)) step++ else if (waits) rig.close()
        }
        rig.run()
        assertEquals("steps that the user could not do: ${rig.log}", steps.size, step)
        return rig
    }

    @Test
    fun `the switch in the panel, a double tap on it, two taps on Plan and a double tap on it - one move for each tap that counts, and no window but the watcher and the line at each move`() {
        val moves = ArrayList<Set<Pane>>()
        val rig = play(
            AnyOrder(),
            { bar -> phase == "IDLE" && !press(bar, "Strategy") && after(500) { press(bar, "Strategy") } },
            { bar -> bar.panel?.noGo == false && !flip(bar) && after(500) { flip(bar) } },
            { bar -> bar.panel?.noGo == true && !flip(bar) && bar.status.startsWith("$front | no Go is ON") && after(500) { press(bar, "Back") } }, // the second tap of a double tap takes nothing back
            { bar -> phase == "IDLE" && bar.status == front && after(500) { press(bar, "Plan") } },
            { bar -> phase == "PLANNING" && !press(bar, "Plan") && !tap(dev.autospinner.client.session.Tap.Plan).also { fingers.down(); fingers.up() } }, // the second tap: its finger is on the bar, and that is no touch of the game
            { bar -> phase == "READY" && bar.keys[0].live && !press(bar, "Plan") && touches == 1 && after(500) { press(bar, "Plan") } }, // the next path has just come: his half second to see it
            noGo = false,
        ) { it.onPlay = { moves += it.on.toSet() } }
        assertEquals(listOf(true), rig.kept)
        assertEquals(2, rig.touches)
        assertEquals(List(4) { "sent" }, rig.told())
        assertEquals(List(2) { setOf(Pane.WATCHER, Pane.RESULT) }, moves)
        assertEquals("the log of the phone names each turn without Go", listOf("PLANNING", "CHECKING", "MOVING", "CHECKING", "MOVING"), rig.lines.filter { it.endsWith(" NO GO") }.map { it.substringBefore(' ') })
        assertEquals("the path that came by itself is on the screen, and the first one never was", 1, rig.log.takeWhile { it != "helper closed" }.count { it == "+PATH" }.coerceAtMost(1))
        assertTrue("${rig.log}", rig.log.indexOf("+PATH") > rig.log.indexOf("UP"))
    }

    @Test
    fun `a real finger on the game while the PC plans or checks - the helper is never asked, and a new tap on Plan plays`() {
        for (at in listOf("plan", "ticket", "confirm")) {
            lateinit var here: PaneRig
            val rig = play(
                AnyOrder(comes = { call, n -> false.also { if (call == at && n == 1) here.fingers.outside(4) } }),
                { bar -> phase == "IDLE" && after(500) { fingers.outside(4); press(bar, "Plan") } }, // the finger that was there before the tap says nothing
                { bar ->
                    val words = "You touched the game: nothing was played."
                    (if (at == "plan") phase == "READY" && bar.status.startsWith("$front | $words 6 combos, first 5") else phase == "IDLE" && bar.status == "$front | $words Tap Plan again.") &&
                        touches == 0 && lines.none { it.startsWith("move: helper") || it.startsWith("move: sent") } && after(500) { press(bar, "Plan") }
                },
            ) { here = it }
            assertEquals(at, 1, rig.touches)
            assertEquals("$at: the PC hears of each GO that was not used", if (at == "plan") listOf("sent", "sent") else listOf("not_sent", "sent", "sent"), rig.told())
        }
    }

    @Test
    fun `Fold in the same time is a Stop, its second tap folds the bar at once, and nothing is played`() {
        for (at in listOf("PLANNING", "CHECKING")) {
            val rig = play(
                AnyOrder(),
                { bar -> phase == "IDLE" && after(500) { press(bar, "Plan") } },
                { bar -> phase == at && press(bar, "Fold") },
                { bar -> phase == "IDLE" && bar.status == "$front | Stopped [stopped]" && !bar.folded && press(bar, "Fold") },
                { bar -> bar.folded && Pane.HANDLE in on && after(500) { pressHandle() } },
            )
            assertEquals(at, 0, rig.touches)
        }
    }

    @Test
    fun `NO TOUCH - nothing moves, the bar has the words of a Go, and no key says LIVE`() {
        val statuses = listOf(true, false).map { noGo ->
            var end = ""
            val taps = listOfNotNull<PaneRig.(Bar) -> Boolean>(
                { bar -> phase == "IDLE" && after(500) { press(bar, "Plan") } },
                if (noGo) null else { bar -> phase == "READY" && after(500) { press(bar, "Go") } },
                { bar -> (phase == "IDLE" && bar.places.none { it.live }).also { end = bar.status; if (it) close() } }, // a step that only looks: nothing comes after it
            )
            val rig = play(AnyOrder(), *taps.toTypedArray(), noGo = noGo, noTouch = true)
            assertEquals(listOf<Any>(0, listOf("not_sent")), listOf(rig.touches, rig.told()))
            end
        }
        assertEquals("NO TOUCH | $front | ${Moves.NO_TOUCH} [not_sent]", statuses[0])
        assertEquals(statuses[1], statuses[0].replace("no Go | ", ""))
    }
}
