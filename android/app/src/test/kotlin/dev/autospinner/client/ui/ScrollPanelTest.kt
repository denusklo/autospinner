package dev.autospinner.client.ui

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.LongList
import dev.autospinner.client.net.Options
import dev.autospinner.client.net.Request
import dev.autospinner.client.session.Button
import dev.autospinner.client.session.Phase
import dev.autospinner.client.session.Tap
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.concurrent.TimeUnit

/**
 * Work order 178: a REAL finger on the panel whose rows scroll, through the whole app with the real rules of the windows ([PaneRig]: `Client`, the state machine, the HTTP client, `Moves`, `HiddenFrames`, `Fingers`,
 * `KeyRest`, `Panes`, `PanelHand`). The finger has places on the screen, and the rig gives its touch to the windows as Android does. NOTHING OF THE GAME GETS A TOUCH that began on a window of the app, and no path plays with a
 * finger on the panel. `PanelHandTest` has the finger alone, on each key and in each direction.
 */
class ScrollPanelTest {
    @get:Rule val hang: Timeout = Timeout(5, TimeUnit.MINUTES) // for a deadlock only

    /** What a step saw that is not as the rule says. No assertion inside of a step: the machine would go on after it. */
    private val wrong = ArrayList<String>()
    private fun same(what: String, expected: Any?, got: Any?) {
        if (expected != got) wrong += "$what: expected <$expected>, got <$got>"
    }

    /**
     * One overlay. The user does [steps] in their order, each one at the first bar at which it says true. A step that ends without a tap leaves the bar as it is, and the next one goes on there. After the last one he closes the
     * overlay.
     */
    private fun play(vararg steps: PaneRig.(Bar) -> Boolean, get: (String) -> Act = LongList.get(21), act: (Int, Request) -> Act = LongList.Service(), noGo: Boolean = false, most: Int = 80): PaneRig {
        val rig = PaneRig(act, get = get, noGo = noGo)
        var step = 0
        rig.user = { bar ->
            do {
                val waits = bar.folded || rig.phase in setOf("IDLE", "READY", "UNSURE", "ASKING", "RULES", "BOARD") || (rig.phase == "OFF" && rig.views > 1)
                val taps = rig.taps
                val done = step < steps.size && rig.views <= most && steps[step](rig, bar)
                if (done) step++ else if (waits || rig.views > most) rig.close()
            } while (done && waits && rig.taps == taps)
        }
        rig.run()
        assertEquals("steps that the user did, and what was wrong: ${rig.log}", listOf(steps.size, emptyList<String>()), listOf(step, wrong))
        return rig
    }

    /** At rest: a real tap on Strategy. */
    private val strategy: PaneRig.(Bar) -> Boolean = { phase in setOf("IDLE", "READY") && after(500) { finger("Strategy") } }

    /** The panel is there, and the half second of its keys is over: [what] happens on it. */
    private fun open(what: PaneRig.(Panel) -> Boolean): PaneRig.(Bar) -> Boolean = { bar -> bar.panel != null && after(500) { what(bar.panel) } }

    /** A drag from [x], [y] of the screen by [by] pixels in ten steps of 16 ms, and the finger rests before it leaves the glass. */
    private fun PaneRig.pull(by: Int, x: Int = 600, y: Int = 1700, rest: Long = 200) {
        down(x, y)
        for (i in 1..10) after(16) { drag(x, y + by * i / 10) }
        after(rest) { up(x, y + by) }
    }

    /** Drags until the whole line of the key number [i] can be seen, and taps the key. */
    private fun PaneRig.reach(panel: Panel, i: Int): Boolean {
        repeat(12) {
            val y = middle(panel, i).second - Pane.RULES.top
            if (y > PanelPlace.BOTTOM - 41) pull(-500) else if (y < roll.top + 41) pull(500)
        }
        return poke(panel, i)
    }
    private fun marked(panel: Panel) = panel.keys.indices.filter { panel.keys[it].on }

    // ---- the lists

    @Test
    fun `lists of 13, 14, 21 and 40 lines, and those of a service of today - a real finger drags each line into view and marks a key of it, and Use would send exactly this row`() {
        for ((name, lines, get) in listOf(
            Triple("recorded", 13, ByHand.TURNED), Triple("of today", 13, LongList.before(13)), Triple("of order 177, part 1", 14, LongList.before(14)),
            Triple("long", 13, LongList.get(13)), Triple("long", 14, LongList.get(14)), Triple("long", 15, LongList.get(15)), Triple("long", 21, LongList.get(21)), Triple("long", 40, LongList.get(40)),
        )) {
            val rig = PaneRig(LongList.Service(), get = get)
            var keys: List<Pair<String, Int>>? = null // the last key of each line that takes a tap, with the title of its row
            var n = 0
            var done = 0
            rig.user = { bar ->
                val panel = bar.panel
                when {
                    rig.views > 3 * lines + 20 -> rig.close()
                    panel == null -> if (n == 0) strategy(rig, bar) else rig.close()
                    panel.keys.any { it.on } -> { // the view after a tap
                        val (title, key) = keys!![n - 1]
                        val at = if (panel.keys[key].tap is Tap.Count) key - 1 else key // more: the number has the mark
                        same("$name, $lines lines: the key $key", true, at in marked(panel))
                        same("$name, $lines lines: the row in the head", listOf(title), panel.marks.map { it.substringBefore(": ") })
                        same("$name, $lines lines: Use sends one row", 1, (bar.keys[1].tap as Tap.Use).flags.size)
                        done++
                        rig.tap(Tap.Clear) // no pair of the list makes the next key grey
                    }
                    else -> {
                        rig.clock.pass(500)
                        if (keys == null) {
                            var i = 0
                            keys = panel.rows.flatMap { row -> row.lines.mapNotNull { line -> line.keys.map { i++ }.lastOrNull { panel.keys[it].tap != null }?.let { row.title to it } } }
                            same("$name: the lines", lines, panel.rows.sumOf { it.lines.size })
                            same("$name, $lines lines: how many are not whole", lines - 13, rig.roll.below)
                        }
                        if (n == keys!!.size || !rig.reach(panel, keys!![n++].second)) rig.close()
                    }
                }
            }
            rig.run()
            assertEquals(emptyList<String>(), wrong)
            assertEquals("$name, $lines lines: each line but the one that waits for the head of its row", lines - (if (lines >= 15) 1 else 0) - (if (lines >= 21) 1 else 0), done)
            assertEquals("nothing for the game", emptyList<String>(), rig.game)
        }
    }

    @Test
    fun `the row of the shapes with a real finger - the head, the number, the type, and the way back from the rules of the service into marks`() {
        fun key(panel: Panel, label: String) = panel.keys.indexOf(panel.rows.single { it.title == "Shape alone, 1st batch" }.lines.flatMap { it.keys }.single { it.label == label })
        val service = LongList.Service()
        val rig = play(
            strategy,
            open { panel ->
                same("without a mark on the head no other key takes a tap", listOf("L", "T", "+"), panel.rows.single { it.title == "Shape alone, 1st batch" }.lines.flatMap { it.keys }.filter { it.tap != null }.map { it.label })
                same("a finger on a grey key", false, reach(panel, key(panel, "2")))
                reach(panel, key(panel, "T"))
            },
            { bar -> after(500) { bar.panel!!.marks == listOf("Shape alone, 1st batch: T, 1") && reach(bar.panel, key(bar.panel, "2")) } },
            { bar -> bar.panel!!.marks == listOf("Shape alone, 1st batch: T, 2") && reach(bar.panel, key(bar.panel, "\u6C34")) },
            { bar -> bar.panel!!.marks == listOf("Shape alone, 1st batch: T, 2, \u6C34") && finger("Use") },
            { bar -> phase == "IDLE" && bar.status == "W1 \u00B7 T,2,w | Strategy set. Tap Plan or Auto" && after(500) { finger("Strategy") } },
            open { panel ->
                same("the rules of the service are the marks", listOf("Shape alone, 1st batch: T, 2, \u6C34"), panel.marks)
                same("and they are marked in the row", listOf("T", "2", "\u6C34"), marked(panel).map { panel.keys[it].label })
                reach(panel, key(panel, "T")) // the head loses its mark: the row counts nothing
            },
            { bar -> bar.panel!!.marks.isEmpty() && finger("Use") },
            { bar -> phase == "IDLE" && bar.status == "W1 \u00B7 plain | Strategy set. Tap Plan or Auto" },
            act = service,
        )
        assertEquals(listOf<Any?>(mapOf(LongList.SHAPES to "T,2,w"), emptyMap<String, String>()), rig.service.seen.filter { it.call == "session/rules" }.map { it.fields["flags"] })
    }

    @Test
    fun `quick taps on the shape, the number and the type give what he tapped, and a double tap on the shape is one tap`() {
        // Review 178, L4: the numbers come alive with the shape. Before, a tap on 2 in the half second after T did not count, and the path had one T in the place of two
        fun key(panel: Panel, label: String) = panel.keys.indexOf(panel.rows.single { it.title == "Shape alone, 1st batch" }.lines.flatMap { it.keys }.single { it.label == label })
        fun marks(bar: Bar) = bar.panel!!.marks.single().substringAfter(": ")
        val rig = play(
            strategy,
            open { panel -> reach(panel, key(panel, "T")) },
            { bar ->
                same("the shape brings its number", "T, 1", marks(bar))
                clock.pass(80)
                same("the second tap of a double tap on T: nothing, and no other key", false, poke(bar.panel!!, key(bar.panel, "T")))
                clock.pass(40)
                poke(bar.panel, key(bar.panel, "2"))
            },
            { bar -> same("T, 2", "T, 2", marks(bar)); clock.pass(80); poke(bar.panel!!, key(bar.panel, "\u6C34")) },
            { bar ->
                same("T, 2, and the type", "T, 2, \u6C34", marks(bar))
                clock.pass(80)
                same("a double tap on the type", false, poke(bar.panel!!, key(bar.panel, "\u6C34")))
                same("nor on the number: its mark is new", false, poke(bar.panel, key(bar.panel, "2")))
                after(500) { finger("Clear") }
            },
            // the row is empty again, and its other keys are grey. T, and then the key that got its mark by itself: nothing changes
            { bar -> bar.panel!!.marks.isEmpty() && after(500) { poke(bar.panel, key(bar.panel, "+")) } },
            { bar -> same("begins with 1", "+, 1", marks(bar)); same("1 has its mark only now", false, poke(bar.panel!!, key(bar.panel, "1"))); clock.pass(499); same("499 ms", false, poke(bar.panel, key(bar.panel, "+"))); true },
        )
        assertEquals(emptyList<String>(), rig.game)
    }

    @Test
    fun `a service of today - the app asks for the list of today and says nothing more, and all of it is on the screen, without a sign`() {
        val rig = play(strategy, open { panel ->
            same("the rows", 12, panel.rows.size)
            pull(-600)
            same("nothing moves, and nothing is hidden", listOf(0, 0, 0), listOf(roll.offset, roll.above, roll.below))
            true
        }, get = LongList.before(13))
        assertEquals(listOf("health", "options?twos_stay&turned_runes"), rig.service.asked)
        fun words(rig: PaneRig) = listOf("twos_stay", "turned_runes", "long_list").map { rig.service.seen[0].fields[it] }
        assertEquals("the word is not said", listOf(true, true, null), words(rig))
        val new = play(strategy, open { true })
        assertEquals(listOf("health", LongList.QUERY), new.service.asked)
        assertEquals(listOf<Any?>(true, true, true), words(new))
    }

    // ---- point 2: a tap and a drag are two things

    @Test
    fun `a drag never marks a key, a tap never moves the list, and after a mark each row is where it was`() {
        var at = 0
        var key = 0
        var places = emptyList<Pair<Int, Int>>()
        val rig = play(
            strategy,
            open { panel ->
                for (by in listOf(-300, 300, -40, 40, -26, 700, -700)) pull(by) // slow drags over the keys, up and down
                for (x in listOf(320, 700, 1000)) { // to the side, over keys
                    down(x, 1500)
                    after(30) { drag(x - 200, 1500) }
                    after(30) { up(x - 200, 1500) }
                }
                same("no drag marks a key", 1, taken) // the tap on Strategy
                pull(-424)
                at = roll.offset
                same("the drags have moved the list", true, at > 300)
                key = panel.keys.indices.first { middle(panel, it).second > 1500 }
                places = panel.keys.indices.map { middle(panel, it) }
                val (x, y) = places[key]
                down(x, y)
                after(20) { drag(x + 20, y - 24) } // the finger trembles
                after(20) { up(x + 5, y + 24) }
                same("the tap counts", 2, taken)
                same("a tap never moves the list", at, roll.offset)
                true
            },
            { bar ->
                val panel = bar.panel!!
                same("the key under the finger has the mark", listOf(key), marked(panel))
                same("no row moved", listOf(at, places), listOf(roll.offset, panel.keys.indices.map { middle(panel, it) }))
                // `KeyRest`: the second tap of a double tap takes nothing back, and each other key takes the next tap at once
                same("the second tap of a double tap", false, poke(panel, key))
                poke(panel, key + 1)
            },
            { bar ->
                same("two marks", listOf(key, key + 1), marked(bar.panel!!))
                same("no row moved", at, roll.offset)
                after(500) { flip(bar) } // the switch "no Go": the same panel one more time
            },
            { bar -> true.also { same("no row moved", listOf(true, at), listOf(bar.panel!!.noGo, roll.offset)) } },
        )
        assertEquals(emptyList<String>(), rig.game)
    }

    @Test
    fun `a touch that stops a list that runs marks nothing - the next one does`() {
        play(
            strategy,
            open { panel ->
                pull(-240, rest = 0)
                same("the list runs", true, roll.runs)
                clock.pass(100)
                down(600, 1600)
                same("the finger stops it", false, roll.runs)
                val at = roll.offset
                after(50) { up(600, 1600) }
                clock.pass(1_000)
                same("it stands, and nothing has a mark", listOf(at, 1), listOf(roll.offset, taken))
                poke(panel, panel.keys.indices.first { middle(panel, it).second > 1500 })
            },
            { bar -> marked(bar.panel!!).size == 1 },
        )
    }

    /** What is true for the panel that a view has just sent away, up to the end of its shield. */
    private fun PaneRig.closed(way: String) {
        val at = clock.now()
        same("$way: the window is the shield of its place, and its list stands", listOf(true, 0, false), listOf(Pane.RULES in panes.shields, roll.offset, roll.runs))
        clock.pass(499)
        same("$way: 499 ms", true, Pane.RULES in on)
        clock.pass(1)
        same("$way: 500 ms", listOf(false, at + 500), listOf(Pane.RULES in on, left.last { it.first == Pane.RULES }.second))
    }

    @Test
    fun `the panel opens at the top of its list each time - also after Back and after Use while the list runs, and the shield holds its half second`() {
        fun top(what: PaneRig.(Panel) -> Boolean) = open { panel ->
            same("at the top", listOf(0, 0, false), listOf(roll.offset, roll.above, roll.runs))
            pull(-500, rest = 0)
            same("then it runs", true, roll.runs)
            what(panel)
        }
        val rig = play(
            strategy, top { finger("Back") }, { phase == "IDLE" && true.also { closed("Back") } },
            strategy, top { finger("Use") }, { phase == "SENDING" && true.also { closed("Use") } },
            strategy, top { true },
        )
        assertEquals(emptyList<String>(), rig.game)
    }

    // ---- point 3: nothing of the game gets a touch

    @Test
    fun `a drag that begins on the panel and ends on the bar, above the panel or at an edge - no key of the bar, nothing for the game, and no finger is left`() {
        val ends = listOf(540 to 2300, 200 to 2290, 1000 to 2180, 540 to 500, 540 to 969, 0 to 1500, 1079 to 1500, -40 to 1500, 1120 to 1700, 540 to 0, 540 to 2339, 300 to 20)
        val rig = play(strategy, open { panel ->
            for ((x, y) in ends) for ((fromX, fromY) in listOf(600 to 1500, 970 to 1010, 100 to 1700, 1070 to 2140)) {
                val name = "from $fromX,$fromY to $x,$y"
                down(fromX, fromY)
                after(16) { drag((fromX + x) / 2, (fromY + y) / 2) }
                after(16) { drag(x, y) }
                same("$name: a finger is on the panel", null, fingers.quiet(0))
                after(16) { up(x, y) }
                same("$name: no tap, no mark, the panel is there, and no finger", listOf(1, 0, true, true), listOf(taken, marked(panel).size, Pane.RULES in on, after(600) { fingers.quiet(0) != null }))
            }
            // the other way round: a drag that begins on the bar and ends on the panel
            val at = roll.offset
            down(200, 2290)
            after(16) { drag(600, 1700) }
            after(16) { drag(600, 1500) }
            after(16) { up(600, 1500) }
            same("from the bar to the panel", listOf(at, 1), listOf(roll.offset, taken))
            true
        })
        assertEquals("nothing for the game", listOf(emptyList<String>(), 0L), listOf(rig.game, rig.fingers.game()))
    }

    @Test
    fun `a second finger on the panel, on the bar or on the game, whichever leaves first - no mark, no tap, nothing for the game, and a finger is known until the last one is up`() {
        val rig = play(strategy, open { panel ->
            for ((x, y) in listOf(700 to 1200, 200 to 2290, 540 to 600, 1070 to 1010)) for (moved in listOf(0, -200)) {
                val name = "the second finger at $x,$y, the first one moved by $moved"
                down(600, 1700)
                after(16) { drag(600, 1700 + moved) }
                val at = roll.offset
                after(16) { down(x, y) }
                after(16) { drag(600, 1200) }
                after(100) { up(x, y) } // one of the two leaves
                same("$name: a finger is still there", null, fingers.quiet(0))
                after(700) { drag(600, 1900) }
                same("$name: and also a while later", null, fingers.quiet(0))
                after(16) { up(600, 1900) }
                same("$name: the list stands, no tap", listOf(at, false, 1), listOf(roll.offset, roll.runs, taken))
                same("$name: all are up", true, after(600) { fingers.quiet(0) != null })
            }
            same("no mark", 0, marked(panel).size)
            true
        })
        assertEquals(emptyList<String>(), rig.game)
    }

    @Test
    fun `a finger that is still down when Use, Back, Board, Stop or an answer takes the panel away - for nobody from then on, and it counts as down until the next touch`() {
        // Android gives no window of the app a second finger while the first one is on the panel. So the finger comes down after the tap that sends the panel away: before the display shows the next view, or on the shield
        for (way in listOf("Use", "Back", "Board", "Stop")) for (moves in listOf(false, true)) {
            val rig = play(
                { phase == "IDLE" && after(500) { finger("Plan") } }, // the pane "Board" needs a reading of the board
                strategy,
                open {
                    val sent = finger(if (way == "Stop") "Use" else way)
                    if (way != "Stop") down(600, 1500)
                    if (moves) after(16) { drag(600, 1300) }
                    sent
                },
                { bar -> // the next view: SENDING (the answer of the PC comes behind it), the path after Back, the pane "Board"
                    val name = "$way, the finger moves: $moves"
                    val at = clock.now()
                    if (way == "Stop") { // the bar takes it while the PC answers
                        same("$name: Stop counts", true, tap(Tap.Stop))
                        down(600, 1500)
                    }
                    same("$name: the panel is the shield of its place", listOf(null, true), listOf(bar.panel, Pane.RULES in panes.shields))
                    drag(600, 1000)
                    same("$name: its list stands", listOf(0, false), listOf(roll.offset, roll.runs))
                    same("$name: the finger is known", null, fingers.quiet(0))
                    clock.pass(499)
                    same("$name: 499 ms", true, Pane.RULES in on)
                    drag(600, 1100)
                    clock.pass(1)
                    same("$name: the shield has left after half a second", listOf(false, at + 500), listOf(Pane.RULES in on, left.last { it.first == Pane.RULES }.second))
                    drag(600, 1700) // over the board of the game
                    clock.pass(2_000)
                    same("$name: it is still down, as far as anybody knows", listOf(true, null), listOf(fingers.rests(), fingers.quiet(1_000)))
                    up(600, 1800)
                    same("$name: nobody hears its UP", null, fingers.quiet(0))
                    same("$name: no mark and no tap of it", 3, taken)
                    down(400, 2180).also { up(400, 2180) } // the next touch, on the status line of the bar: no other finger is on the glass
                    same("$name: it is up", listOf(false, true), listOf(fingers.rests(), after(500) { fingers.quiet(0) != null }))
                    true
                },
            )
            assertEquals("$way: nothing for the game", emptyList<String>(), rig.game)
            assertEquals("$way: one picture, for the plan, and no move", listOf(1, 0), listOf(rig.log.count { it == "capture" }, rig.touches))
        }
    }

    @Test
    fun `a tap and a drag on the shield are for nobody, and a touch after its half second is for the game`() {
        for (way in listOf("Use", "Back")) {
            val rig = play(strategy, open { finger(way) }, {
                for (ms in listOf(0L, 200L, 299L)) {
                    clock.pass(ms)
                    down(600, 1500).also { up(600, 1500) }
                    down(600, 1500).also { drag(600, 1300) }.also { up(600, 1200) }
                }
                same("$way: no tap of the shield", 2, taken)
                same("$way: nothing in the half second", emptyList<String>(), game.toList())
                clock.pass(1)
                down(600, 1500).also { up(600, 1500) }
                true
            })
            assertEquals("$way: the control, 500 ms: the game has its place again", listOf("0 600,1500", "1 600,1500"), rig.game)
        }
    }

    @Test
    fun `no path plays with a finger on the panel - after Go, after Plan with no Go and after Auto the PC hears not_sent, and the next tap plays`() {
        // The keys wait half a second after the panel has left, and so long lasts its shield: no real tap is so soon. These taps go to the state machine directly, and the rule holds without that half second
        val go = arrayOf<PaneRig.(Bar) -> Boolean>({ phase == "IDLE" && after(500) { finger("Plan") } }, strategy, open { finger("Back") }, { bar -> phase == "READY" && key(bar, "Go") })
        val rig = play(
            *go,
            { phase == "CHECKING" && true.also { down(600, 1500) } }, // on the shield: the picture of the check removes it under the finger
            { bar ->
                phase == "IDLE" && Moves.PANEL in bar.status && true.also {
                    same("Go: nothing was played", listOf(0, listOf("not_sent")), listOf(touches, told()))
                    same("Go: the panel left for the picture", true, log.indexOf("-RULES") in 0 until log.lastIndexOf("capture"))
                    up(600, 1500)
                } && after(500) { finger("Plan") }
            },
            { phase == "READY" && after(500) { finger("Go") } },
            { phase == "READY" && touches == 1 },
        )
        assertEquals("Go: nothing for the game", emptyList<String>(), rig.game)
        assertEquals("the control: the same Go without a finger", 1, play(*go, { phase == "READY" && touches == 1 }).touches)
        for ((label, noGo) in listOf("Plan" to true, "Auto" to false)) for (finger in listOf(true, false)) {
            val other = play(
                strategy, open { finger("Back") },
                { bar -> phase == "IDLE" && key(bar, label) },
                { phase in setOf("PLANNING", "STEPPING") && true.also { if (finger) down(600, 1500) } },
                { bar -> if (finger) phase == "IDLE" && Moves.PANEL in bar.status else touches == 1 && true.also { close() } },
                noGo = noGo,
            )
            assertEquals("$label, a finger: $finger", listOf(if (finger) 0 else 1, emptyList<String>()), listOf(other.touches, other.game))
            if (finger) assertEquals("$label: the PC hears it", listOf("not_sent"), other.told())
        }
        // a finger on the OPEN panel: Android gives a second finger to the panel, so no key of the bar takes a tap, and nothing can begin
        play(strategy, open {
            down(600, 1500)
            for (label in listOf("Use", "Back", "Board", "Strategy")) same("$label with a finger on the panel", false, finger(label))
            up(600, 1500)
            same("and all are up", true, after(500) { fingers.quiet(0) != null })
            true
        })
    }

    @Test
    fun `the view of the app does with a touch what this test does`() {
        // `PaneRig.tell` and `PaneRig.set` are written for these lines of `RulesView`: each touch of the window goes to the one hand, no child gets one, and a key asks its half second
        val view = PaneRig.source("RulesView.kt").replace("\r\n", "\n")
        for (line in listOf(
            "override fun onInterceptTouchEvent(e: MotionEvent) = true",
            "for (i in 0 until e.historySize) hand.touch(e.actionMasked, e.getHistoricalX(i), e.getHistoricalY(i), e.getHistoricalEventTime(i))",
            "val key = hand.touch(e.actionMasked, e.x, e.y, e.eventTime)\n        roll()\n        if (rest.takes(key)) panel?.tap(key)?.let(onTap)\n        return true",
            "hand.set(panel)\n        this.panel = panel\n        if (panel == null) return\n        rest.set(panel.rests)",
            "super.onDetachedFromWindow()\n        set(null)",
            "list.translationY = -hand.offset.toFloat()",
            "signs.show(PanelSigns.shapes(hand.top, hand.above, hand.below))",
            "if (hand.runs) postOnAnimation(step)",
            // where the parts are: the numbers of `PanelPlace` and `PanelLines`, and no other ones
            // what it draws: one view for each face, with the text and the colours of THAT face, also when the list of before had another text there (review 178, L5)
            "draw(PanelDrawing.faces(panel))",
            "        if (now.map { it.at } != faces.map { it.at }) {\n            faces = emptyList()\n            list.removeAllViews()\n            for (face in now) list.addView(TextView(context), at(face.at.left - PanelPlace.LEFT, face.at.top, face.at.right - face.at.left, face.at.bottom - face.at.top))",
            "        for ((i, face) in now.withIndex()) if (face != faces.getOrNull(i)) dress(list.getChildAt(i) as TextView, face)\n        faces = now\n",
            "view.text = face.text\n        view.setTextColor(face.ink)\n        view.setTypeface(null, if (face.bold) Typeface.BOLD else Typeface.NORMAL)",
            "InsetDrawable(ColorDrawable(face.ground), PanelPlace.SIDE, PanelPlace.GAP, PanelPlace.SIDE, PanelPlace.GAP)",
            "place(window, PanelPlace.LEFT, hand.top, PanelPlace.BOTTOM - hand.top)",
            "addView(head, at(PanelPlace.LEFT, 0, PanelPlace.HEAD_WIDTH, PanelPlace.HEAD))",
            // the head measures as it draws (review 178, L2): else the last of three lines with Chinese signs loses its foot
            "isFallbackLineSpacing = false", "breakStrategy = Layout.BREAK_STRATEGY_SIMPLE", ".setIncludePad(false).setBreakStrategy(Layout.BREAK_STRATEGY_SIMPLE).setUseLineSpacingFromFallbacks(false)",
            "addView(noGo, PanelPlace.NO_GO.let { at(it.left, it.top, it.right - it.left, it.bottom - it.top) })",
            "addView(note, at(PanelPlace.LEFT, PanelPlace.HEAD, PanelPlace.RIGHT - PanelPlace.LEFT, PanelPlace.NOTE))",
        )) assertEquals(line, 1, view.split(line).size - 1)
        assertTrue("no part of the panel takes a click of its own", "OnClickListener" !in view && "OnClickListener" !in PaneRig.source("NoGoKey.kt") && "isClickable" !in view)
        assertEquals("the places of the finger between two frames, and the one of now", 2, Regex("hand\\.touch\\(").findAll(view).count())
        // the overlay tells the view of each bar, also of one without a panel and of a folded one, and no window of the app shares a touch with another window
        val overlay = PaneRig.source("Overlay.kt")
        assertTrue("rules.set(bar.panel)" in overlay.substringAfter("panes.rules(bar.panel != null)") && "rules.set(null)" in overlay.substringBefore("panes.fold()"))
        assertTrue("FLAG_SPLIT_TOUCH" !in overlay)
        assertEquals(listOf<Any>(40, 8, false), listOf(Options.MOST_LINES, Options.MOST_KEYS, Button.STOP in Phase.RULES.buttons))
    }
}
