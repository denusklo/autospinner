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

    /**
     * The panel of the rules (work order 153): above the team row and the board, down to the bar. It takes each touch of its frame, so a finger there never reaches a portrait or a rune.
     * It does not ask for the touches outside of it: the bar is on the screen whenever the panel is, and the bar tells them.
     */
    RULES("autospinner rules", 0, Place.RULES_TOP, Place.WIDTH, Place.RULES_HEIGHT, touch = true, watch = false),

    /**
     * The pane "Board" (work order 162): the frame of the panel of the rules, and the same way with a touch. It has NO veil over the board, so a picture that showed it would look like a board:
     * each rule of the panel holds for it.
     */
    BOARD("autospinner board", 0, Place.RULES_TOP, Place.WIDTH, Place.RULES_HEIGHT, touch = true, watch = false),

    /**
     * The line of what the path clears, at the top of the screen (work order 172; [ResultLine]). It never takes a touch: each finger goes through it to the game. It is the ONE window of the app that stays on
     * the screen while the finger moves. The owner decided that (issue #165) after he knew the effect: Android marks each touch of the move as "partly covered" (0x2), as a finger of his own while the bar is on.
     */
    RESULT("autospinner result", ResultPlace.LEFT, ResultPlace.TOP, ResultPlace.WIDTH, ResultPlace.HEIGHT, touch = false, watch = false);

    companion object {
        /** The windows above the team and the board that take a tap: one of them shows something at a time. */
        val PANELS = listOf(RULES, BOARD)
    }
}

/** The window manager and the main thread, as [Panes] needs them. [add], [remove] and [blank] are done when they return. */
interface Glass {
    fun add(pane: Pane)
    fun remove(pane: Pane)

    /** [on]: the window of [pane] stays on the screen and draws nothing from now on. Not [on]: it draws again (a window that is not on the screen: when it comes again). */
    fun blank(pane: Pane, on: Boolean)

    /** Calls [then] on the main thread [ms] later, and not sooner. */
    fun later(ms: Long, then: () -> Unit)
}

/**
 * Which windows of the app are on the screen (work order 150). The main thread only. `Overlay` asks this class for each change and does the waiting for the display; this class has the rules,
 * so that a JVM test can prove them:
 * - Folded: the handle and the watcher. No path, and no bar that shows something or takes a tap for the app.
 * - Not folded: the bar and the watcher, and the path only while `Overlay` asks for it.
 * - **The place of a key that left (review 150, M1).** The tap on Fold sends the bar away, and the tap on the handle sends the handle away. A second tap on the same place ("did my tap
 *   count?") must not go to the game: under the place of Fold the game has 召喚 and a corner of 確定. So the window that took such a tap is not removed at once. It stays for
 *   [KeyRest.DEAD_MS] as a SHIELD of its place ([shields]): the same window, so there is no moment without it, with no key that takes a tap ([KeyRest.none]). Then it leaves. The shield of
 *   the bar draws nothing. The shield of the handle keeps its picture, because the square of the handle is what the check of a picture looks for.
 * - So for half a second after a fold or an unfold the bar and the handle are both on the screen, and one of them is a shield. Never two of them that take a tap for the app.
 * - A shield is never on a picture and never there during a move. The shield of the bar exists only while the bar is folded, and then [picture] is refused. The shield of the handle exists
 *   only while the bar is not folded, and [picture] removes it before it says yes. [away] removes every window but those of [DURING], shields too.
 * - A picture ([picture]) and a move ([away]) are refused while the bar is folded. This is the second lock: the state machine takes no tap but Unfold then, so nothing asks for them.
 * - For a move every window but those of [DURING] leaves the screen, whatever the state is, also when the move is then refused.
 * - The half second ([KeyRest]): the handle takes no tap in the first half second after it came on the screen, and no key of the bar does in the first half second after an unfold.
 * - A real finger (review 150, H1): [Fingers.gone] is called at ONE place, [take], and only when a window that was on the screen has been removed. A call that removes nothing (each view of
 *   the bar asks for [bar]) changes nothing for a finger that is down on the bar. A shield that becomes its window again did not leave the screen: a finger on it stays known.
 * - **The panel of the rules (work order 153)** is one more window of these rules ([Pane.RULES], [rules]). It is on the screen only while the bar is not folded and a view asks for it.
 *   It comes and goes only by a view, which only a key of the bar makes: no timer removes a panel that shows something, and no tap on the panel closes it. When a view sends it away
 *   (Back, Use), its window stays for [KeyRest.DEAD_MS] as the shield of its place, as the bar does after Fold: it draws nothing and none of its keys takes a tap, so a second tap on the
 *   place of a value does not reach a portrait or a rune. [picture] and [away] REMOVE the panel and its shield, in each state, before they say yes: a panel is never on a picture and
 *   never there during a move. When the window cannot be removed, the call ends with the exception of the window manager, and there is no picture and no move. [fold] and [close]
 *   remove it too. The keys of the panel begin their half second when the panel comes ([marks]).
 *   A finger that is still down on it when its window leaves is not forgotten (work order 178, [Fingers.rests]): the rest of its touch is for nobody, and no move begins before the next touch.
 * - **The pane "Board" (work order 162)** is a second window of the same rules ([Pane.BOARD], [board]), with keys of its own ([signs]): [Pane.PANELS] names the two, and no rule here has one of them alone.
 *   They have one frame. When one comes from the other (the key Board while the panel is open), the one that leaves is the shield of its place, and of the two only the one that came takes a tap.
 * - **The line at the top of the screen (work order 172, [Pane.RESULT], [result]) is the ONE exception of the rule for a move, by the word of the owner (issue #165).** [away] leaves it on the screen, and [DURING]
 *   names it: with any other window that is there after [away] no move follows. It takes no touch, so it needs no shield, no half second and no word to [Fingers]. It is never on a picture: from [picture]
 *   on it draws nothing, until [back], [away] or the next view. A fold and the end of the overlay remove it.
 */
class Panes(private val glass: Glass, private val fingers: Fingers, private val keys: KeyRest, private val grip: KeyRest, private val marks: KeyRest, private val signs: KeyRest) {
    private val there = LinkedHashSet<Pane>()
    private val dead = HashMap<Pane, Int>() // the windows that are on the screen only as the shield of their place, each with the number of its shield
    private var made = 0

    var open = false
        private set
    var folded = false
        private set

    /** The windows that are on the screen now. */
    val on: Set<Pane> get() = there.toSet()

    /** Those of [on] that are only the shield of their place: no key of such a window takes a tap, and it leaves when its half second is over. */
    val shields: Set<Pane> get() = dead.keys.toSet()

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
        for (pane in Pane.PANELS + listOf(Pane.PATH, Pane.BAR, Pane.HANDLE, Pane.RESULT, Pane.WATCHER)) take(pane)
    }

    /** Only the handle (and the watcher); and for its half second the window of the bar, as the shield of its place. */
    fun fold() {
        if (!open) return
        folded = true
        take(Pane.PATH)
        take(Pane.RESULT)
        Pane.PANELS.forEach(::take) // the state machine folds no panel: if one is there all the same, it leaves at once
        leave(Pane.BAR)
        come(Pane.HANDLE)
    }

    /** The bar is back, for the view that follows. After a fold each key of the bar begins its half second again, and the window of the handle stays for its half second as the shield of its place. */
    fun bar() {
        if (!open) return
        if (folded) keys.forget()
        folded = false
        leave(Pane.HANDLE)
        come(Pane.BAR)
    }

    /** The window above the board, while there is something to draw. Never while the bar is folded. */
    fun path(on: Boolean) {
        if (on && open && !folded) put(Pane.PATH) else take(Pane.PATH)
    }

    /**
     * The panel of the rules: on the screen while a view has one ([on]), never while the bar is folded. Sent away by a view, its window stays for its half second as the shield of its
     * place; a panel that comes back in that time is that window again.
     */
    fun rules(on: Boolean) = panel(Pane.RULES, on)

    /** The pane "Board": as [rules]. */
    fun board(on: Boolean) = panel(Pane.BOARD, on)

    /** The line at the top of the screen: there exactly while a view has one ([on]), never while the bar is folded. It takes no touch, so it leaves at once. */
    fun result(on: Boolean) {
        if (!on || !open || folded) return take(Pane.RESULT)
        put(Pane.RESULT)
        draws(true)
    }

    /** The line at the top draws ([on]), or it is on the screen and draws nothing: only for a picture. */
    private fun draws(on: Boolean) {
        if (Pane.RESULT in there) glass.blank(Pane.RESULT, !on)
    }

    private fun panel(pane: Pane, on: Boolean) {
        if (on && open && !folded) come(pane) else leave(pane)
    }

    /**
     * Before a picture. False: the bar is folded, the handle stays on the screen, and there is no picture. True: the bar is on the screen (it comes back here after a move), and no window of the
     * handle is: a shield of the handle whose half second is not over leaves now. The panel of the rules, the pane "Board" and their shields leave first: a panel that cannot be removed ends this
     * call with an exception, and no other window has changed then. (Folded, no panel is on the screen: [fold] removed it.) The line at the top draws nothing from here on.
     */
    fun picture(): Boolean {
        if (!open || folded) return false
        Pane.PANELS.forEach(::take)
        take(Pane.HANDLE)
        put(Pane.BAR)
        draws(false)
        return true
    }

    /**
     * For a move: no window of the app but those of [DURING] is on the screen after this call, also no shield, no panel of the rules and no pane "Board". False: the bar was folded, or another window is there
     * all the same: no move may follow. The two panels leave first: when one cannot be removed, the exception comes before any other window changes.
     */
    fun away(): Boolean {
        val was = folded
        for (pane in Pane.PANELS + listOf(Pane.PATH, Pane.BAR, Pane.HANDLE)) take(pane)
        draws(true)
        return open && !was && DURING.containsAll(there)
    }

    /** After a picture or a move: the bar again, or the handle while the bar is folded. */
    fun back() {
        if (!open) return
        if (folded) put(Pane.HANDLE) else put(Pane.BAR)
        draws(true)
    }

    private fun rest(pane: Pane) = when (pane) {
        Pane.BAR -> keys
        Pane.RULES -> marks
        Pane.BOARD -> signs
        else -> grip
    }

    private fun put(pane: Pane) {
        if (pane in there) return
        glass.add(pane)
        there += pane
        if (pane == Pane.HANDLE || pane in Pane.PANELS) fresh(pane) // it came on the screen now: no tap in its first half second
    }

    /** The keys of [pane] come anew: none of them takes a tap in the next half second. */
    private fun fresh(pane: Pane) {
        rest(pane).forget()
        if (pane == Pane.HANDLE) grip.set(listOf(Key(Handle.LABEL, Tap.Unfold)))
    }

    /** [pane] comes on the screen. A window that is still there as a shield is that window again: it did not leave the screen, so a finger that is on it stays known. */
    private fun come(pane: Pane) {
        if (dead.remove(pane) == null) return put(pane)
        if (pane != Pane.HANDLE) glass.blank(pane, false)
        fresh(pane)
    }

    /**
     * The key that sends [pane] away was tapped (Fold for the bar, the handle itself). The window stays for [KeyRest.DEAD_MS] as the shield of its place and leaves then. A window that is a
     * shield already (the same view one more time) keeps its time.
     */
    private fun leave(pane: Pane) {
        if (pane !in there || pane in dead) return
        val number = ++made
        dead[pane] = number
        rest(pane).none()
        if (pane != Pane.HANDLE) glass.blank(pane, true) // the handle keeps its picture: its square is what the check of a picture looks for
        glass.later(KeyRest.DEAD_MS) { // not when the window came back or left in the meantime, and not for a later shield of the same window
            if (dead[pane] == number) try {
                take(pane)
            } catch (_: RuntimeException) {
                // Android did not remove it. An exception here would end the app on its main thread, perhaps in the middle of a move whose result the PC then never hears (issue #134). The window stays in
                // [on] as the shield that it is, so the next [picture] or [away] asks again and ends its turn when it cannot leave then
            }
        }
    }

    /** Removes [pane] from the screen, if it is there. The ONE place that tells [Fingers] that a window has gone. */
    private fun take(pane: Pane) {
        if (pane !in there) return // nothing leaves the screen: no finger loses its window (review 150, H1)
        glass.remove(pane)
        there -= pane
        if (dead.remove(pane) != null) { // a shield that has left: when this window comes again, it is a usual window
            if (pane != Pane.HANDLE) glass.blank(pane, false)
            rest(pane).forget()
        }
        if (pane.touch) fingers.gone(pane) // a finger that is on it has no window any more, and its UP never comes
        if (pane == Pane.RESULT) glass.blank(pane, false) // when it comes again, it draws
    }

    private companion object {
        /** The windows that can be on the screen while the finger moves: the watcher, which is outside of it, and the ONE exception of the owner, the line at the top (issue #165). */
        val DURING = setOf(Pane.WATCHER, Pane.RESULT)
    }
}
