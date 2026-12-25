package dev.autospinner.client.ui

import dev.autospinner.client.net.Cell
import dev.autospinner.client.session.Rig
import dev.autospinner.client.session.Tap
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** Work order 150: which windows of the app are on the screen, where the handle of a folded bar is, and the half second of the handle and of an unfold. No Android: [Panes] and a list. */
class PanesTest {
    private val clock = Rig.FakeClock()
    private val fingers = Fingers(clock)
    private val keys = KeyRest(clock)
    private val grip = KeyRest(clock)
    private val log = ArrayList<String>()
    private val glass = object : Glass {
        val on = LinkedHashSet<Pane>()
        override fun add(pane: Pane) {
            assertTrue("$pane is added twice", on.add(pane))
            log += "+$pane"
        }

        override fun remove(pane: Pane) {
            assertTrue("$pane is removed, and it is not there", on.remove(pane))
            log += "-$pane"
        }
    }
    private val panes = Panes(glass, fingers, keys, grip)

    private fun on() = glass.on.toSet().also { assertEquals("the class knows what the screen has", it, panes.on) }

    // ---- the windows

    @Test
    fun `folded - only the handle and the watcher are on the screen, and the bar comes back as it was`() {
        panes.open()
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        panes.path(true)
        assertEquals(setOf(Pane.WATCHER, Pane.BAR, Pane.PATH), on())
        panes.fold()
        assertEquals("no bar and no path: a window that draws nothing would still take each touch of its frame", setOf(Pane.WATCHER, Pane.HANDLE), on())
        assertTrue(panes.folded)
        panes.path(true)
        assertEquals("nothing above the board while the bar is folded", setOf(Pane.WATCHER, Pane.HANDLE), on())
        panes.fold() // the same view again
        assertEquals(setOf(Pane.WATCHER, Pane.HANDLE), on())
        panes.bar()
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        assertFalse(panes.folded)
        panes.close()
        assertEquals(emptySet<Pane>(), on())
        assertEquals(listOf("+WATCHER", "+BAR", "+PATH", "-PATH", "-BAR", "+HANDLE", "-HANDLE", "+BAR", "-BAR", "-WATCHER"), log)
    }

    @Test
    fun `a picture and a move are refused while the bar is folded - the handle stays for a picture, and for a move every window but the watcher leaves all the same`() {
        panes.open()
        assertTrue("the bar is on the screen: a picture can be taken (the bar then draws nothing)", panes.picture())
        panes.fold()
        log.clear()
        assertFalse("folded: no picture", panes.picture())
        assertEquals("nothing was added or removed for it", emptyList<String>(), log)
        assertEquals(setOf(Pane.WATCHER, Pane.HANDLE), on())
        assertFalse("folded: no move", panes.away())
        assertEquals("and no window of the app but the watcher is on the screen after the call", setOf(Pane.WATCHER), on())
        panes.back()
        assertEquals("after it the handle is back, not the bar", setOf(Pane.WATCHER, Pane.HANDLE), on())
        // not folded: as before this order
        panes.bar()
        panes.path(true)
        assertTrue(panes.away())
        assertEquals("during a move no window of the app is on the screen: the watcher is outside of it", setOf(Pane.WATCHER), on())
        assertTrue("the picture after the move brings the bar back", panes.picture())
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        assertTrue(panes.away())
        panes.back()
        assertEquals(setOf(Pane.WATCHER, Pane.BAR), on())
        // a closed overlay: nothing comes, and nothing is permitted
        panes.close()
        for (call in listOf<() -> Any>({ panes.fold() }, { panes.bar() }, { panes.path(true) }, { panes.back() })) call()
        assertEquals(listOf(emptySet<Pane>(), false, false), listOf(on(), panes.picture(), panes.away()))
    }

    @Test
    fun `whatever the order of the calls is - never the bar and the handle together, never a bar or a path while folded, only the watcher after away, and the watcher from open to close`() {
        val calls = listOf<Pair<String, () -> Unit>>(
            "fold" to { panes.fold() }, "bar" to { panes.bar() }, "path on" to { panes.path(true) }, "path off" to { panes.path(false) }, "picture" to { panes.picture() }, "away" to { panes.away() }, "back" to { panes.back() },
        )
        var walked = 0
        fun walk(depth: Int, done: List<Int>) {
            if (depth == 0) return
            for (i in calls.indices) {
                // each walk begins at an open overlay and makes its calls again: `Panes` has no copy
                panes.close()
                panes.open()
                for (j in done + i) calls[j].second()
                val way = (done + i).joinToString(", ") { calls[it].first }
                val now = on()
                assertTrue(way, Pane.WATCHER in now)
                assertFalse(way, Pane.BAR in now && Pane.HANDLE in now)
                if (panes.folded) assertFalse(way, Pane.BAR in now || Pane.PATH in now)
                if (!panes.folded) assertFalse(way, Pane.HANDLE in now)
                if (calls[i].first == "away") assertEquals(way, setOf(Pane.WATCHER), now)
                if (calls[i].first == "fold") assertEquals(way, setOf(Pane.WATCHER, Pane.HANDLE), now)
                if (calls[i].first == "back" || calls[i].first == "bar") assertTrue(way, (if (panes.folded) Pane.HANDLE else Pane.BAR) in now)
                walked++
                walk(depth - 1, done + i)
            }
        }
        walk(4, emptyList())
        assertEquals(7 + 49 + 343 + 2401, walked)
    }

    @Test
    fun `a finger that is on the bar or on the handle when its window leaves is not on it any more`() {
        panes.open()
        fingers.down() // on the bar: its UP never comes when the window goes
        panes.fold()
        assertEquals("the fold took the bar away", 1L, fingers.quiet(Fingers.QUIET_MS)) // not null: no finger counts as on the bar
        fingers.down() // on the handle
        panes.bar()
        assertEquals(2L, fingers.quiet(Fingers.QUIET_MS))
        fingers.down()
        panes.away()
        assertEquals(3L, fingers.quiet(Fingers.QUIET_MS))
    }

    // ---- the half second

    private fun bar(vararg labels: String) = labels.map { Key(it, if (it == "Stop") Tap.Stop else Tap.Plan) }

    @Test
    fun `the handle takes no tap in its first half second on the screen, each time it comes`() {
        panes.open()
        assertFalse("no handle, no tap", grip.takes(0))
        panes.fold()
        assertFalse(grip.takes(0))
        clock.pass(KeyRest.DEAD_MS - 1)
        assertFalse(grip.takes(0))
        clock.pass(1)
        assertTrue(grip.takes(0))
        panes.fold() // the view of the fold again: the handle did not leave the screen, and its time goes on
        assertTrue(grip.takes(0))
        panes.bar()
        clock.pass(60_000)
        panes.fold() // the second fold
        assertFalse("the handle is new on the screen", grip.takes(0))
        clock.pass(KeyRest.DEAD_MS)
        assertTrue(grip.takes(0))
        // a move that was refused took the handle away: when it is back, it is new on the screen
        panes.away()
        panes.back()
        assertFalse(grip.takes(0))
    }

    @Test
    fun `after an unfold no key of the bar takes a tap for half a second, also a key with the same name as before the fold - Stop is free, as always`() {
        panes.open()
        keys.set(bar("Fold", "Plan", "Auto", "Stop"))
        clock.pass(KeyRest.DEAD_MS)
        assertEquals(listOf(true, true, true, true), (0..3).map(keys::takes))
        assertTrue(keys.awake())
        panes.fold()
        clock.pass(60_000) // the user walks through the game
        panes.bar()
        keys.set(bar("Fold", "Plan", "Auto", "Stop")) // the same keys: `Overlay` sets them directly after `bar()`
        assertEquals("the bar came on the screen now: nobody has read it", listOf(false, false, false, true), (0..3).map(keys::takes))
        assertFalse("the switch for the speed waits too", keys.awake())
        clock.pass(KeyRest.DEAD_MS - 1)
        assertEquals(listOf(false, false, false, true), (0..3).map(keys::takes))
        assertFalse(keys.awake())
        clock.pass(1)
        assertEquals(listOf(true, true, true, true), (0..3).map(keys::takes))
        assertTrue(keys.awake())
        // a bar that only comes back after a picture or a move is not an unfold: the rule of the keys is the one of before this order
        panes.away()
        panes.bar()
        keys.set(bar("Fold", "Plan", "Auto", "Stop"))
        assertEquals(listOf(true, true, true, true), (0..3).map(keys::takes))
    }

    // ---- where the windows are

    private class Box(val left: Int, val top: Int, val right: Int, val bottom: Int) {
        fun meets(o: Box) = left < o.right && o.left < right && top < o.bottom && o.top < bottom

        /** The free pixels between two boxes that do not meet (the larger of the two directions). */
        fun gap(o: Box) = maxOf(o.left - right, left - o.right, o.top - bottom, top - o.bottom)
    }

    private fun box(pane: Pane) = Box(pane.left, pane.top, pane.left + pane.width, pane.top + pane.height)

    @Test
    fun `each window has exactly its frame - the handle is 240 x 40 at the top edge, the watcher is outside the screen, and the others are where they were`() {
        assertEquals(listOf(170, 0, 240, 40), Pane.HANDLE.let { listOf(it.left, it.top, it.width, it.height) })
        assertEquals(listOf(Handle.LEFT, Handle.TOP, Handle.WIDTH, Handle.HEIGHT), Pane.HANDLE.let { listOf(it.left, it.top, it.width, it.height) })
        assertEquals(listOf(0, 2145, 1080, 195), Pane.BAR.let { listOf(it.left, it.top, it.width, it.height) })
        assertEquals(listOf(0, 1240, 1080, 900), Pane.PATH.let { listOf(it.left, it.top, it.width, it.height) })
        assertEquals("the first column outside the right edge", listOf(1080, 0, 1, 1), Pane.WATCHER.let { listOf(it.left, it.top, it.width, it.height) })
        assertEquals(listOf("autospinner watcher", "autospinner bar", "autospinner path", "autospinner handle"), Pane.entries.map { it.title })
        // what takes a touch: the bar and the handle, inside their frames. The path and the watcher take none. The path does not ask for the touches of other windows
        assertEquals(listOf(false, true, false, true), Pane.entries.map { it.touch })
        assertEquals(listOf(true, true, false, true), Pane.entries.map { it.watch })
        val screen = Box(0, 0, 1080, 2340)
        for (pane in Pane.entries - Pane.WATCHER) box(pane).let { assertTrue("$pane", it.left >= 0 && it.top >= 0 && it.right <= screen.right && it.bottom <= screen.bottom) }
        assertFalse(box(Pane.WATCHER).meets(screen))
        // the handle is far from the board, from the place of the bar, and from each pixel that the helper may touch
        val board = Box(Cell(0, 0).x - Cell.SIZE / 2, Cell(0, 0).y - Cell.SIZE / 2, Cell(5, 4).x + Cell.SIZE / 2, Cell(5, 4).y + Cell.SIZE / 2)
        assertTrue(box(Pane.HANDLE).gap(board) >= 1200 && box(Pane.HANDLE).gap(box(Pane.BAR)) >= 2100)
        // `Overlay` makes each window from these numbers, and from nothing else
        fun source(name: String) = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "android/app/src/main/kotlin/dev/autospinner/client/ui/$name") }.first { it.isFile }.readText()
        val overlay = source("Overlay.kt")
        assertTrue("the frame of a window is the frame of its `Pane`", "pane.width, pane.height, pane.left, pane.top, LayoutParams.TYPE_APPLICATION_OVERLAY," in overlay)
        assertTrue("what a window does with a touch is what its `Pane` says", "(if (pane.touch) 0 else LayoutParams.FLAG_NOT_TOUCHABLE) or (if (pane.watch) LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH else 0)," in overlay)
        assertEquals("one place makes a window", 1, Regex("""LayoutParams\(\s""").findAll(overlay).count())
        assertEquals("one place adds a view", 1, Regex("""manager\.addView\(""").findAll(overlay).count())
        // the handle draws the square that the check of a picture looks for, at the place where the check looks
        val handle = source("HandleView.kt")
        assertTrue("the handle has the square of the lamp colour at the place of `Lamp.HANDLE`", "addView(View(context).apply { setBackgroundColor(Lamp.COLOR) }, LayoutParams(Lamp.SIZE, Lamp.SIZE).apply { leftMargin = Lamp.HANDLE.x - Handle.LEFT; topMargin = Lamp.HANDLE.y - Handle.TOP })" in handle)
        assertTrue("a tap on the handle counts only after its half second", "setOnClickListener { if (rest.takes(0)) onTap() }" in handle)
        // the keys of the bar ask the half second: Fold has the first place of the list, each other key the place after it, and the switch for the speed asks after an unfold
        val bar = source("BarView.kt")
        for (line in listOf("rest.set(first + all)", "if (rest.takes(first.size + i)) onTap(tap)", "bar.fold?.let { key -> set(fold, key.label, key.tap?.let { tap -> { if (rest.takes(0)) onTap(tap) } }) }", "({ if (rest.awake()) onSpeed() })")) assertTrue(line, line in bar)
        // an unfold begins the half second of each key before the keys of the new view are set
        val show = overlay.substringAfter("override fun show(").substringBefore("override fun")
        assertTrue("the half second begins before the keys are set", show.indexOf("panes.bar()") in 0 until show.indexOf("this.bar.set(bar)"))
        // and the two locks of a folded bar are in the calls for a picture and for a move
        assertTrue("`hide` gives no picture from a folded bar", "if (!panes.picture()) return@onMain done(false)" in overlay.substringAfter("override fun hide()").substringBefore("override fun"))
        assertTrue("`away` gives no move from a folded bar", Regex("""val free = panes\.away\(\).*\r?\n\s+afterFrames\(AWAY_FRAMES\) \{ done\(free\) }""").containsMatchIn(overlay.substringAfter("override fun away()").substringBefore("private fun")))
    }

    /** One key of the game on a recorded screen, as the builder read it from the capture (pixels of the screen, about 10 pixels exact). */
    private class GameKey(val screen: String, val name: String, val box: Box)

    private fun key(screen: String, name: String, left: Int, top: Int, right: Int, bottom: Int) = GameKey(screen, name, Box(left, top, right, bottom))

    /**
     * The keys of the game near the top edge and at the bottom edge of each screen of the walk to the free stage and of the battle (local captures of the phone session of 2026-12-25, folder
     * `1.3`: g01 to g14, and the board). The title screen is not in the list: its whole screen is one key ("tap to enter"), and no window can be beside it.
     */
    private val gameKeys = listOf(
        // the city, 古神遺跡 and 活動 (g02, g04, g05): the header, the map or the list, the row of five keys
        key("city", "name of the player", 35, 55, 400, 118), key("city", "level", 40, 128, 395, 178), key("city", "picture of the leader", 455, 40, 625, 200), key("city", "coins", 680, 58, 930, 118),
        key("city", "menu", 940, 45, 1052, 118), key("city", "map or list", 0, 250, 1080, 2100),
        key("city", "隊伍", 15, 2140, 185, 2340), key("city", "背包", 195, 2140, 360, 2340), key("city", "BATTLE", 395, 2100, 690, 2340), key("city", "商店", 735, 2140, 900, 2340), key("city", "召喚", 910, 2140, 1075, 2340),
        // 心動之約, 邂逅地點 (g03)
        key("venue", "?", 845, 40, 935, 135), key("venue", "X", 965, 40, 1055, 135), key("venue", "map", 0, 560, 1080, 2100),
        key("venue", "古神遺跡", 15, 2150, 190, 2340), key("venue", "任務", 200, 2150, 360, 2340), key("venue", "精靈觀測", 400, 2100, 680, 2340), key("venue", "活動技能", 700, 2150, 880, 2340), key("venue", "召喚", 900, 2150, 1075, 2340),
        // 召喚師自設關卡 and 創作者頁 (g06, g07): the other header
        key("creator", "name of the player", 22, 66, 400, 130), key("creator", "picture of the leader", 455, 12, 625, 165), key("creator", "menu", 945, 52, 1052, 112),
        key("creator", "隊伍", 15, 2140, 185, 2340), key("creator", "BATTLE", 395, 2100, 690, 2340), key("creator", "召喚", 910, 2140, 1075, 2340), key("creator", "row of a slot", 50, 2100, 1030, 2200),
        // the window of a slot (g08) and the editor (g09)
        key("slot", "開始編輯", 180, 1420, 480, 1530), key("slot", "取消", 600, 1420, 900, 1530),
        key("editor", "進入預覽", 0, 240, 260, 300), key("editor", "gear", 1000, 250, 1075, 310), key("editor", "發佈", 720, 2010, 1000, 2090),
        // 戰鬥準備 (g10, g11, g14)
        key("prepare", "name of the player", 22, 66, 400, 130), key("prepare", "picture of the leader", 455, 12, 625, 165), key("prepare", "menu", 945, 52, 1052, 112),
        key("prepare", "flag", 30, 2100, 130, 2290), key("prepare", "three items", 175, 2180, 560, 2280), key("prepare", "確定", 755, 2180, 1030, 2290),
        // 選擇戰友 (g12, g13)
        key("ally", "back", 62, 35, 155, 130), key("ally", "order", 670, 45, 935, 125), key("ally", "filter", 955, 45, 1040, 130), key("ally", "cards", 60, 2105, 1030, 2270),
        // the battle of the free stage (g14-end and each later capture)
        key("battle", "離開預覽", 0, 262, 320, 322), key("battle", "gear", 975, 250, 1075, 320), key("battle", "enemy", 0, 330, 1080, 1040), key("battle", "team", 0, 1050, 1080, 1215),
        key("battle", "board", 0, 1240, 1080, 2140), key("battle", "重置技能", 385, 2165, 695, 2225),
    )

    @Test
    fun `the handle covers no key of the game on the recorded screens of the walk and of the battle - the bar covers keys on six of the eight`() {
        val handle = box(Pane.HANDLE)
        val bar = box(Pane.BAR)
        assertEquals("keys under the handle", emptyList<String>(), gameKeys.filter { it.box.meets(handle) }.map { "${it.screen}: ${it.name}" })
        // The nearest key on each screen, in pixels: 15 at least (the name of the player below the handle, and the box of the round Back key of 選擇戰友 to its left).
        val nearest = gameKeys.groupBy { it.screen }.mapValues { (_, keys) -> keys.minOf { it.box.gap(handle) } }
        assertEquals(mapOf("city" to 15, "venue" to 435, "creator" to 26, "slot" to 1380, "editor" to 200, "prepare" to 26, "ally" to 15, "battle" to 222), nearest)
        // Before this order: what the bar covers. This is why the owner had to close the overlay before each battle.
        val under = gameKeys.filter { it.box.meets(bar) }.groupBy({ it.screen }, { it.name })
        assertEquals(
            mapOf(
                "city" to listOf("隊伍", "背包", "BATTLE", "商店", "召喚"), "venue" to listOf("古神遺跡", "任務", "精靈觀測", "活動技能", "召喚"), "creator" to listOf("隊伍", "BATTLE", "召喚", "row of a slot"),
                "prepare" to listOf("flag", "three items", "確定"), "ally" to listOf("cards"), "battle" to listOf("重置技能"),
            ),
            under,
        )
    }
}
