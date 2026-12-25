package dev.autospinner.client.ui

import dev.autospinner.client.session.Tap

/**
 * One window of the app above the game: its name for `dumpsys`, its place and size in pixels of the screen (1080x2340), and what it does with a touch. [touch]: a touch inside its frame is
 * for this window (else each touch goes through it). [watch]: Android tells it each touch that begins outside of it, one event without the place ([Fingers]).
 * A window never takes a touch outside of its frame: a tap beside it is for the game.
 */
enum class Pane(val title: String, val left: Int, val top: Int, val width: Int, val height: Int, val touch: Boolean, val watch: Boolean) {
    /** 1 x 1 pixel in the first column OUTSIDE the right edge of the screen. It stays from open to close, also during a move and while the bar is folded. */
    WATCHER("autospinner watcher", Place.WIDTH, 0, 1, 1, touch = false, watch = true),
    BAR("autospinner bar", 0, Place.BAR_TOP, Place.WIDTH, Place.BAR_HEIGHT, touch = true, watch = true),
    PATH("autospinner path", 0, Place.BOARD_TOP, Place.WIDTH, Place.BOARD_HEIGHT, touch = false, watch = false),
    HANDLE("autospinner handle", Handle.LEFT, Handle.TOP, Handle.WIDTH, Handle.HEIGHT, touch = true, watch = true),
}

/** The window manager, as [Panes] needs it. Both calls are done when they return. */
interface Glass {
    fun add(pane: Pane)
    fun remove(pane: Pane)
}

/**
 * Which windows of the app are on the screen (work order 150). The main thread only. `Overlay` asks this class for each change and does the waiting for the display; this class has the rules,
 * so that a JVM test can prove them:
 * - Folded: the handle and the watcher, and nothing else. No bar, no path.
 * - Not folded: the bar and the watcher, and the path only while `Overlay` asks for it.
 * - Never the bar and the handle together.
 * - A picture ([picture]) and a move ([away]) are refused while the bar is folded. This is the second lock: the state machine takes no tap but Unfold then, so nothing asks for them.
 * - For a move every window but the watcher leaves the screen, whatever the state is, also when the move is then refused.
 * - The half second ([KeyRest]): the handle takes no tap in the first half second after it came on the screen, and no key of the bar does in the first half second after an unfold.
 */
class Panes(private val glass: Glass, private val fingers: Fingers, private val keys: KeyRest, private val grip: KeyRest) {
    private val there = LinkedHashSet<Pane>()

    var open = false
        private set
    var folded = false
        private set

    /** The windows that are on the screen now. */
    val on: Set<Pane> get() = there.toSet()

    fun open() {
        if (open) return
        open = true
        folded = false
        put(Pane.WATCHER)
        put(Pane.BAR)
    }

    /** Every window leaves, the watcher too. */
    fun close() {
        if (!open) return
        open = false
        for (pane in listOf(Pane.PATH, Pane.BAR, Pane.HANDLE, Pane.WATCHER)) take(pane)
    }

    /** Only the handle (and the watcher). */
    fun fold() {
        if (!open) return
        folded = true
        take(Pane.PATH)
        take(Pane.BAR)
        put(Pane.HANDLE)
    }

    /** The bar is back, for the view that follows. After a fold each key of the bar begins its half second again. */
    fun bar() {
        if (!open) return
        if (folded) keys.forget()
        folded = false
        take(Pane.HANDLE)
        put(Pane.BAR)
    }

    /** The window above the board, while there is something to draw. Never while the bar is folded. */
    fun path(on: Boolean) {
        if (on && open && !folded) put(Pane.PATH) else take(Pane.PATH)
    }

    /** Before a picture. False: the bar is folded, the handle stays on the screen, and there is no picture. True: the bar is on the screen (it comes back here after a move). */
    fun picture(): Boolean {
        if (!open || folded) return false
        put(Pane.BAR)
        return true
    }

    /** For a move: no window of the app but the watcher is on the screen after this call. False: the bar was folded, and no move may follow. */
    fun away(): Boolean {
        val was = folded
        for (pane in listOf(Pane.PATH, Pane.BAR, Pane.HANDLE)) take(pane)
        return open && !was
    }

    /** After a picture or a move: the bar again, or the handle while the bar is folded. */
    fun back() {
        if (!open) return
        if (folded) put(Pane.HANDLE) else put(Pane.BAR)
    }

    /** True: it was not there and is there now. */
    private fun put(pane: Pane): Boolean {
        if (pane in there) return false
        glass.add(pane)
        there += pane
        if (pane == Pane.HANDLE) {
            grip.forget() // it came on the screen now: no tap in its first half second
            grip.set(listOf(Key(Handle.LABEL, Tap.Unfold)))
        }
        return true
    }

    private fun take(pane: Pane) {
        if (pane in there) glass.remove(pane)
        there -= pane
        if (pane == Pane.BAR || pane == Pane.HANDLE) fingers.barGone() // a finger that is on it has no window any more, and its UP never comes
    }
}
