package dev.autospinner.client.ui

import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.Tap

/**
 * The real fingers that the windows of the app saw: each DOWN and UP on the bar and on the handle, and each DOWN somewhere else on the screen (Android tells a window that asks for it: one event
 * for each new touch, with the device that made it, without the place and without the UP). The main thread writes, the worker asks.
 *
 * A finger that is down on a window of the app is known until its UP, in each view of the bar and through each change of the view (review 150, H1). Only one thing ends it before the UP:
 * Android has removed that window from the screen ([gone]), because the UP of such a finger never comes. `Panes` alone says that, and only for a window that it really removed. The bar and the
 * handle are counted apart: for half a second after a fold or an unfold both windows are on the screen (the one that left is a shield of its place, `Panes`), and the end of one of them says
 * nothing about a finger on the other.
 *
 * **A finger that is on a panel when its window leaves (work order 178).** The list of a panel is dragged, so a finger stays there longer than for a tap, and it can still be down when Use, Back or an answer takes the
 * panel away. Android gives the rest of that touch to nobody, not to the game and not to the app, so its UP never comes. But the finger can still be on the glass, above the board. So it counts as down ([rests]) until the
 * next touch of a real finger: Android tells a window of this app a DOWN only when no other finger is on the glass (none of these windows takes a part of a touch: no FLAG_SPLIT_TOUCH). Until then no move begins.
 *
 * During a move the bar is away, and the small window outside the screen (`Overlay`) still gets these events. The finger of the root helper is device [HELPER_DEVICE], which no touch screen has:
 * its own DOWN is counted apart ([own]), and each other DOWN in that time is a real finger.
 *
 * [game] counts the real touches of the game alone (work order 172): a path is not played without Go when a finger was on the game since the tap on Plan. A touch of the bar is none: the watcher is below the
 * bar, and Android tells a window only the touches of the windows below it.
 */
class Fingers(private val clock: Clock) {
    private val on = HashSet<Pane>() // the windows of the app that have a real finger on them
    private var lastMs: Long? = null
    private var count = 0L
    private var game = 0L
    private var moving = false
    private var own = 0
    private var rests = false // see above: the window of a panel left under a finger, and no real finger has touched anything since then

    /** A touch began on the window [pane] (the bar, or the handle of a folded bar). */
    @Synchronized
    fun down(pane: Pane = Pane.BAR) {
        rests = false
        on += pane
        note()
    }

    /** The touch on [pane] ended. Also when Android takes the touch away from the window. */
    @Synchronized
    fun up(pane: Pane = Pane.BAR) {
        on -= pane
        note()
    }

    /** A touch began outside the window that tells it. [device]: `MotionEvent.getDeviceId`. */
    @Synchronized
    fun outside(device: Int) {
        if (moving && device == HELPER_DEVICE) own++ else {
            rests = false
            game++
            note()
        }
    }

    /** A number that is another one after each real touch outside of the windows of the app. */
    @Synchronized
    fun game() = game

    /** The helper plays from now on ([on]), or has played. */
    @Synchronized
    fun moving(on: Boolean) {
        moving = on
        if (on) own = 0
    }

    /** How many touches of the helper's device began in the last move. One is right; none: the app did not see that move at all. */
    @Synchronized
    fun own() = own

    /**
     * The window [pane] was removed from the screen: a finger that is on it has no window any more, and its UP never comes. Only `Panes` calls this, and only at the moment at which it has
     * removed a window that was on the screen. A view that is shown again, a picture, and a call for a window that is not there change nothing here. A finger on a panel is not forgotten: it [rests].
     */
    @Synchronized
    fun gone(pane: Pane) {
        if (on.remove(pane) && pane in Pane.PANELS) rests = true
    }

    /** The window of a panel left under a finger, and nobody knows if that finger is up. */
    @Synchronized
    fun rests() = rests

    private fun note() {
        lastMs = clock.now()
        count++
    }

    /** A number that is another one after each touch that was seen. */
    @Synchronized
    fun seen() = count

    /**
     * Waits until no finger is on a window of the app (the bar, the handle, a panel; also one that [rests]) and the last touch that was seen is [QUIET_MS] old: then it returns [seen] of that moment.
     * Null: that did not come in [limitMs], or cannot come in it.
     */
    fun quiet(limitMs: Long): Long? {
        val until = clock.now() + limitMs
        while (true) {
            val wait = synchronized(this) {
                val now = clock.now()
                val rest = lastMs?.let { it + QUIET_MS - now } ?: 0
                when {
                    on.isNotEmpty() || rests -> if (now >= until) return null else STEP_MS
                    rest <= 0 -> return count
                    now + rest > until -> return null
                    else -> minOf(rest, STEP_MS)
                }
            }
            clock.sleep(wait)
        }
    }

    companion object {
        /** No move begins sooner than this after a touch that the bar saw: a tap whose finger is still near the glass, a second tap, a touch of the game whose UP the bar cannot see. */
        const val QUIET_MS = 500L

        /** The device of the events that the root helper injects (`root/Helper.kt`, as the touch tool of the PC). Android gives 0 to no touch screen. */
        const val HELPER_DEVICE = 0
        private const val STEP_MS = 10L
    }
}

/**
 * A key takes no tap in the first [DEAD_MS] after it came alive or got another label: a second tap on the same place ("did my tap count?") must not answer a key that the user did not read,
 * such as Go in the place of Yes. Stop is free of this rule: it starts nothing, and it must always count. Main thread only.
 * One Stop waits (issue #134; review 153, L4): the one that came in the place of Back. Nothing is under way then, and the second tap of a double tap on Back would drop the path that Back gave back.
 * The panel of the rules (review 178, L4): a mark there makes other keys alive, as the shape does with its numbers. The user has seen such a key at its place before, with the same label, and when he taps it he means it. So
 * it keeps its time ([Key.grey]). The second tap of a double tap lands on the key that got the mark, and that one waits, as does each key whose label or mark is another one now.
 * Two keys wait longer, by their own [Key.restMs]: Go in front of a path that is the answer to Use of the pane "Board" or to Yes (`Presenter`; review 162, L6), and Auto in front of the question
 * "Another enemy?" (review 159 round 2, R2-L3).
 *
 * What "free" means for Stop at rest (review 137, N1; work order 150, point 6). The key Stop keeps its name and its place from a busy phase to the rest that follows, and at rest it is alive while
 * the user has a "no rule" about the enemy. So a tap that was aimed at a running auto and lands in the first half second after auto has stopped by itself counts at rest: it takes the "no rule"
 * away, and nothing else happens (no picture, no call, no touch). The reason of the stop stays on the bar behind "Enemy read is gone: ...". The rule is not made stricter for Stop: a Stop that
 * waits half a second in a busy phase would be a Stop that the user cannot trust.
 *
 * After an unfold ([forget]) each key begins its half second again, also a key with the same name as before the fold, and the handle of a folded bar begins it when it comes on the screen.
 *
 * The place of a key that LEFT (review 150, M1). The rule above protects a key that came. After the tap on Fold the bar is gone, and after the tap on the handle the handle is gone: a second
 * tap on the same place would go to the game (召喚 or 確定 are under the place of Fold). So the window whose key was tapped stays on the screen for [DEAD_MS] as a shield of its place
 * (`Panes`), and in that time none of its keys takes a tap, also not Stop ([none]): the tap is for nobody.
 */
class KeyRest(private val clock: Clock) {
    private var shown = emptyList<Key>()
    private var since = emptyList<Long>()
    private var late = emptySet<Int>() // the places of a Stop that came in the place of Back
    private var shield = false

    fun set(keys: List<Key>) {
        val now = clock.now()
        since = keys.mapIndexed { i, key ->
            val old = shown.getOrNull(i)
            if (old != null && (old.tap != null || key.grey) && old.label == key.label) since[i] else now
        }
        late = keys.indices.filterTo(HashSet()) { i -> keys[i].tap == Tap.Stop && shown.getOrNull(i)?.tap.let { it == Tap.Back || (it == Tap.Stop && i in late) } }
        shown = keys
    }

    fun takes(i: Int): Boolean {
        if (shield) return false
        val key = shown.getOrNull(i) ?: return false
        return key.tap != null && ((key.tap == Tap.Stop && i !in late) || clock.now() - since[i] >= key.restMs)
    }

    /** The keys come on the screen anew (the bar after an unfold, the handle after a fold): the next [set] counts each key as one that came alive now. */
    fun forget() {
        shown = emptyList()
        since = emptyList()
        late = emptySet()
        shield = false
    }

    /** The window of these keys is only a shield of its place from now on: no key takes a tap, also not Stop, until the next [forget]. */
    fun none() {
        shield = true
    }

    companion object {
        const val DEAD_MS = 500L
    }
}
