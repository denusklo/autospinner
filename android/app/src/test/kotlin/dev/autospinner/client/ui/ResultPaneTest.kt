package dev.autospinner.client.ui

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.Request
import dev.autospinner.client.net.Row
import dev.autospinner.client.net.recorded
import dev.autospinner.client.net.withClears
import dev.autospinner.client.session.Tap
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.concurrent.TimeUnit

/**
 * Work order 172, issue #165: the window of the line at the top of the screen, through the whole app with the real rules of the windows ([PaneRig]). It is the ONE window of the app that is on the screen
 * while the finger moves (the word of the owner), and it is on no picture. `PanesTest`, `whatever the order of the calls is - ...`, has the same rules for each order of the calls; `OutcomeTest` has the views.
 */
class ResultPaneTest {
    @get:Rule val hang: Timeout = Timeout(5, TimeUnit.MINUTES) // for a deadlock only

    private val real = recorded("clears") // the real service: start, plan, ticket, confirm (GO), result (the board still moves), result (the same wave), plan
    private val first = "首消: 水4+3 火3 光3+3 | 之後: 心4"

    private class Seen(val rig: PaneRig) {
        val pictures = ArrayList<List<Any>>()
        val moves = ArrayList<List<Any>>()
        val views = ArrayList<Pair<String, String?>>() // each view: its phase, and the text of the line that is on the screen
    }

    /** One overlay with the answers [rows] in their order (a call more gets the end). The user taps [key] at the first rest, then Go one time, and closes the overlay at the next rest or path. [finger]: a real finger touches the game during the move. */
    private fun play(rows: List<Row>, key: String, finger: Boolean = false, then: (PaneRig, Bar) -> Unit = { rig, _ -> rig.close() }): Seen {
        val act: (Int, Request) -> Act = { i, r -> Act.Answer(200, if (r.call == "session/stop" || i >= rows.size) "{}" else rows[i].answer.also { check(rows[i].call == r.call) { "call $i: ${r.call}, recorded ${rows[i].call}" } }) }
        val rig = PaneRig(act)
        val seen = Seen(rig)
        rig.onCapture = { seen.pictures += listOf(Pane.RESULT in rig.on, Pane.RESULT in rig.blank) }
        rig.onPlay = {
            seen.moves += listOf(rig.on.toSet(), Pane.RESULT in rig.blank)
            if (finger) rig.fingers.outside(4)
        }
        var step = 0
        rig.user = { bar ->
            seen.views += rig.phase to bar.result?.let(ResultLine::text)
            if ((bar.result != null) != (Pane.RESULT in rig.on) || Pane.RESULT in rig.blank) seen.views += "WRONG: the window and the bar do not agree" to null
            when {
                rig.views > 60 -> rig.close()
                step == 0 && bar.status.endsWith("Wave 1") -> {
                    step = 1
                    rig.key(bar, key)
                }
                step == 1 && key == "Plan" && bar.keys[1].tap is Tap.Go -> {
                    step = 2
                    rig.key(bar, "Go")
                }
                step >= 1 && (bar.folded || rig.alive(bar).any { it != "Stop" }) -> then(rig, bar)
            }
        }
        rig.run()
        return seen
    }

    @Test
    fun `preview with the real answers - the line comes with the path, is on no picture, stays alone on the screen while the finger moves, and the next plan has its own`() {
        val seen = play(real, "Plan")
        assertEquals("the finger moved one time, and the watcher and the line were the windows of the app then. The line was drawn", listOf(listOf(setOf(Pane.WATCHER, Pane.RESULT), false)), seen.moves)
        // the planning picture (no line yet), the live picture and the two pictures after the move
        assertEquals("on each picture the line draws nothing", listOf(listOf(false, false), listOf(true, true), listOf(true, true), listOf(true, true)), seen.pictures)
        val lines = seen.views.filterIndexed { i, one -> i == 0 || one != seen.views[i - 1] }
        val next = "首消: 水3 火3 光3+3 暗3 心3 | 之後: –"
        assertEquals(listOf("OFF" to null, "STARTING" to null, "IDLE" to null, "PLANNING" to null, "READY" to first, "CHECKING" to first, "WATCHING" to first, "PLANNING" to null, "READY" to next), lines.map { (phase, line) -> phase to line })
        seen.rig.panes.close()
        assertEquals("the end of the overlay", emptySet<Pane>(), seen.rig.on)
        // the bar, the path and each other window go before the move as before this order
        val log = seen.rig.log.filter { it[0] == '+' || it[0] == '-' || it == "UP" }.filterNot { it.startsWith("+line") }
        assertEquals(listOf("-BAR", "UP", "+BAR"), log.subList(log.indexOf("UP") - 1, log.indexOf("UP") + 2))
        assertTrue("the path was away before", log.indexOf("-PATH") in 0 until log.indexOf("-BAR"))
    }

    @Test
    fun `auto - the line comes with the check of each plan and is there at each move`() {
        var plans = 0
        val rows = recorded("auto").filterIndexed { i, _ -> i != 1 && i != 2 }.map { if (it.call == "plan") it.withClears(plans++) else it } // start, the step to auto, two turns
        val seen = play(rows, "Auto")
        assertEquals(List(2) { listOf(setOf(Pane.WATCHER, Pane.RESULT), false) }, seen.moves)
        assertTrue("no picture has it: ${seen.pictures}", seen.pictures.size == 7 && seen.pictures.all { (there, blank) -> there == blank })
        assertEquals(listOf(true, true), listOf("水", "火").map { type -> seen.views.any { it.first == "CHECKING" && type in it.second.orEmpty().substringBefore('|') } })
        assertFalse(seen.views.any { it.first.startsWith("WRONG") })
    }

    @Test
    fun `a fold takes the line away at once, and it does not come back with the bar`() {
        val rows = recorded("uncertain").map { if (it.call == "plan") it.withClears(0) else it }
        var step = 0
        val on = ArrayList<Set<Pane>>()
        val seen = play(rows, "Plan", finger = true) { rig, bar -> // the touch is not sure, so the app rests after this move
            on += rig.on.toSet()
            when (step++) {
                0 -> rig.tap(Tap.Fold)
                1 -> rig.tap(Tap.Unfold)
                else -> rig.close()
            }
            if (bar.folded) on += rig.on.toSet()
        }
        assertEquals("at rest after the move, on the folded bar (its window is a shield for half a second), and on the bar that is back", listOf(true, false, false, false), on.map { Pane.RESULT in it }.let { it + List(4 - it.size) { false } })
        assertTrue(seen.rig.log.toString(), "-RESULT" in seen.rig.log && seen.rig.log.indexOf("-RESULT") < seen.rig.log.indexOf("HANDLE"))
        assertEquals("it came one time", 1, seen.rig.log.count { it == "+RESULT" })
    }

    @Test
    fun `the line takes no time - each picture and each move is as long after the step before it as without the line`() {
        val without = real.map { row -> if (row.call == "plan") row.replace("\"clears\"", "\"nothing\"") else row }
        val (a, b) = listOf(real, without).map { rows -> play(rows, "Plan").rig }
        assertTrue(a.lines.any { it.startsWith("move: sent, DOWN ") } && "+RESULT" in a.log && "+RESULT" !in b.log)
        assertEquals("the log of the phone: each hide, each picture, the wait for the fingers, the windows that are away, the DOWN after MOVING", b.lines.toList(), a.lines.toList())
        assertEquals("the moments at which the windows left", b.left.filter { it.first != Pane.RESULT }, a.left.filter { it.first != Pane.RESULT })
        // On the phone `Overlay` waits for the display. The number of frames is the one of before: the line is one view more in the SAME wait
        val overlay = PaneRig.source("Overlay.kt")
        assertTrue("const val FRAMES = 2" in overlay && "const val AWAY_FRAMES = 3" in overlay)
        val hide = overlay.substringAfter("override fun hide()").substringBefore("override fun")
        assertEquals("one wait for a picture", listOf(1, 0), listOf(Regex("""display\(done, """).findAll(hide).count(), Regex("afterFrames|sleep").findAll(hide).count()))
        assertTrue("and it waits for the empty frame of the line too", "display(done, listOfNotNull(result.takeIf { Pane.RESULT in panes.on }))" in hide)
        assertEquals("one wait for a move", 1, Regex("""afterFrames\(AWAY_FRAMES\)""").findAll(overlay.substringAfter("override fun away()").substringBefore("private fun")).count())
    }

    @Test
    fun `the one exception has its name at one place - each other window leaves for a move, and with another one that is there no move follows`() {
        val panes = PaneRig.source("Panes.kt")
        assertTrue("val DURING = setOf(Pane.WATCHER, Pane.RESULT)" in panes)
        assertTrue("return open && !was && DURING.containsAll(there)" in panes.substringAfter("fun away(): Boolean {").substringBefore("\n    }"))
        // the window itself: it takes no touch and no focus, its view has no listener, and it draws nothing while it is blank
        val overlay = PaneRig.source("Overlay.kt")
        assertTrue("LayoutParams.FLAG_NOT_FOCUSABLE or" in overlay && "(if (pane.touch) 0 else LayoutParams.FLAG_NOT_TOUCHABLE)" in overlay && !Pane.RESULT.touch)
        assertTrue("if (pane == Pane.RESULT) result.blank(on)" in overlay)
        val view = PaneRig.source("ResultView.kt")
        assertFalse(Regex("setOn|onTouchEvent|dispatchTouchEvent|isClickable|isFocusable").containsMatchIn(view))
        assertTrue("if (!blank) clears?.let { pen.draw(canvas, ResultLine.shapes(it)) }" in view)
    }
}
