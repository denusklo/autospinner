package dev.autospinner.client.ui

import android.content.Context
import android.graphics.PixelFormat
import android.os.Handler
import android.os.Looper
import android.view.Choreographer
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.view.WindowManager.LayoutParams
import dev.autospinner.client.net.Fault
import dev.autospinner.client.session.PhoneClock
import dev.autospinner.client.session.Tap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * The windows above the game: the bar below the board, and the path above it, which takes no touch and exists only while there is something to draw.
 *
 * How the worker knows that the display shows a change: Android calls back when the frame with the change has gone to the display queue (`registerFrameCommitCallback`), and then [FRAMES] frames of the display pass
 * (`Choreographer`), so the queue has been read. No callback in [LIMIT_MS] is an exception, and then there is no picture and no touch.
 * To hide for a picture, the bar draws nothing (alpha 0). The window itself stays, and Stop takes taps also while the bar cannot be seen.
 *
 * For a move ([away]) the bar and the path are removed (and each other window but the watcher and the line at the top, below). A window that is there, also one that draws nothing, makes Android mark each touch of the game as "a window covers a part of this one"; the touch of
 * the tools has no such mark. Android removes the window during the call, without an animation, but it tells the input system on the way of the next frames of the display, and it has no call that
 * says when this is done. So [away] waits [AWAY_FRAMES] frames of the display after the removal. Emulator, Android 10: with 0 or 1 frame 9 of 24 touches still had the mark, with 2 frames 0 of 12,
 * with 3 frames 0 of 72. The phone can need more: when the number is too small, the touch has the mark of a covered window, as each touch had while the bar stayed.
 *
 * Real fingers ([Fingers]): the bar asks Android for each touch that begins outside of it (`FLAG_WATCH_OUTSIDE_TOUCH`). During a move the bar is away, so a third window does the same: the
 * watcher, 1 x 1 pixel, at the first column OUTSIDE the screen. It draws nothing and takes no touch. Android marks a touch as covered only for a window whose frame overlaps the touched window,
 * and this one does not (emulator, Android 10: no mark in 36 of 36 moves, and the watcher saw the DOWN of each of them). It stays from [open] to [close].
 *
 * The fold (work order 150): a bar that is folded ([Bar.folded]) is removed, with the path, and a fourth window comes, the handle ([Handle], [HandleView]): 240 x 40 pixels at the top edge.
 * A window that only draws nothing would still take each touch of its frame, so the bar must go. Which windows are on the screen in which state is the rule of [Panes], which a JVM test
 * proves; this class adds and removes the views that [Panes] names, and waits for the display. Folded, [hide] and [away] end with the exception: no picture and no move.
 *
 * The place of a key that left (review 150, M1): the bar goes half a second AFTER the tap on Fold, and the handle half a second after the tap on it. In that time the window is the shield of
 * its place ([Panes]): it takes each touch of its frame, so a second tap there is not for the game, and no key of it counts. The bar draws nothing then (alpha 0, as for a picture); the
 * handle keeps its picture. [Panes] asks for the end of that time with [Glass.later], which is `postDelayed` of the main looper here.
 *
 * The panel of the rules (work order 153) is a fifth window ([Pane.RULES], [RulesView]): above the team row and the board, and it takes each touch of its frame. It is on the screen exactly
 * while the bar that is shown has a panel ([Bar.panel]); [Panes] has the rules. [hide] and [away] remove it before the picture and before the move, and the lamp of the panel is the last
 * check of a picture (`HiddenFrames`). A window that cannot be removed is an exception of the window manager: [onMain] turns it into the fault of a display that does not follow, so
 * there is no picture and no touch, and the app lives.
 *
 * The pane "Board" (work order 162) is a sixth window ([Pane.BOARD], [BoardView]) with the frame and with each rule of the panel of the rules. It is on the screen exactly while the bar that is shown has
 * a pane ([Bar.pad]). It draws no veil over the board, so the waits below hold for it as for the panel: [show] ends when the display has its first frame, or the first empty frame of its shield.
 *
 * The line at the top of the screen (work order 172) is a seventh window ([Pane.RESULT], [ResultView]), on the screen exactly while the bar that is shown has one ([Bar.result]). It takes no touch, and it is the ONE
 * window that [away] leaves there, by the word of the owner (issue #165): Android then marks each touch of the move as "partly covered" (0x2). For a picture it draws nothing, as the bar: [hide] waits until the
 * display has an empty frame of both. It comes back with [unhide], beside the bar, and nobody waits for that: so it takes no time from the 3.0 s between the picture and the touch.
 */
class Overlay(context: Context, private val fingers: Fingers, onTap: (Tap) -> Unit) : Windows {
    private val main = Handler(Looper.getMainLooper())
    private val manager = context.getSystemService(WindowManager::class.java)
    private val keys = KeyRest(PhoneClock)
    private val grip = KeyRest(PhoneClock)
    private val marks = KeyRest(PhoneClock)
    private val signs = KeyRest(PhoneClock)
    private val bar = BarView(context, fingers, keys, onTap)
    private val handle = HandleView(context, fingers, grip) { onTap(Tap.Unfold) }
    private val rules = RulesView(context, fingers, marks, onTap)
    private val board = BoardView(context, fingers, signs, onTap)
    private val path = PathView(context)
    private val result = ResultView(context)
    private val watcher = object : View(context) {
        override fun dispatchTouchEvent(e: MotionEvent): Boolean {
            if (e.actionMasked == MotionEvent.ACTION_OUTSIDE) fingers.outside(e.deviceId)
            return false
        }
    }

    /** Which windows are on the screen, and the rules of the fold. The main thread only. */
    private val panes = Panes(object : Glass {
        override fun add(pane: Pane) = manager.addView(view(pane), place(pane))
        override fun remove(pane: Pane) = manager.removeViewImmediate(view(pane))

        /** The bar, the panel of the rules and the pane "Board" are asked to draw nothing while they are the shield of their place: the window stays and takes each touch of its frame. */
        override fun blank(pane: Pane, on: Boolean) {
            if (pane == Pane.BAR) bar.content.alpha = if (on) 0f else 1f
            if (pane == Pane.RULES) rules.alpha = if (on) 0f else 1f
            if (pane == Pane.BOARD) board.blank(on)
            if (pane == Pane.RESULT) result.blank(on)
        }

        override fun later(ms: Long, then: () -> Unit) {
            main.postDelayed(then, ms) // the main looper never runs it sooner
        }
    }, fingers, keys, grip, marks, signs)

    /** Main thread. [ready]: the window is there. */
    fun open(ready: () -> Unit) {
        panes.open()
        attached(bar, ready)
    }

    /** Main thread. Every later [show], [hide] and [away] is an exception. */
    fun close() = panes.close()

    override fun show(bar: Bar, drawing: Drawing?) = onMain { done ->
        if (bar.folded) {
            path.set(null)
            rules.set(null) // no panel is there (the state machine folds none), and its list does not run on
            panes.fold() // the path leaves, the handle comes, and the bar is the shield of its place for half a second: then it leaves too
            attached(handle) { committed(listOf(handle)) { afterFrames(FRAMES) { done(true) } } }
        } else {
            panes.bar() // after a move, and after a fold (then each key begins its half second again, before the keys are set)
            this.bar.set(bar)
            path.set(drawing)
            val before = panes.on - panes.shields // the windows that show something now
            panes.rules(bar.panel != null) // the panel comes (its keys begin their half second, before they are set), or it is the shield of its place from now on
            panes.board(bar.pad != null) // the pane "Board", in the same way
            rules.set(bar.panel)
            board.set(bar.pad)
            panes.result(bar.result != null)
            result.set(bar.result)
            // The display is waited for when a panel changes what it shows, or stops to show it (the first frame of its shield). A shield of an earlier view is not waited for: its
            // timer can remove the window in the middle of the wait, and its empty frame was on the display before. A panel that was added now has no window yet, as a new path.
            display(done, listOf(Pane.RULES to (bar.panel != null), Pane.BOARD to (bar.pad != null)).filter { (pane, on) -> (on || pane in before) && pane in panes.on }.map { view(it.first) }.filter { it.isAttachedToWindow })
        }
    }

    override fun hide() = onMain { done ->
        if (!panes.picture()) return@onMain done(false) // folded: the handle stays, and there is no picture
        bar.content.alpha = 0f
        path.set(null)
        display(done, listOfNotNull(result.takeIf { Pane.RESULT in panes.on })) // it draws nothing now (`picture`). The panel of the rules and the pane "Board" are not on the screen any more: `picture` removed them
    }

    override fun unhide() {
        main.post {
            if (Pane.BAR !in panes.shields) bar.content.alpha = 1f // the shield of a folded bar draws nothing until it leaves or the bar is unfolded
            panes.back()
        }
    }

    override fun away() = onMain { done ->
        path.set(null)
        val free = panes.away() // every window but the watcher and the line at the top leaves; false: the bar was folded, and no move follows
        afterFrames(AWAY_FRAMES) { done(free) }
    }

    /** The bar is on the screen and has what it must show: calls [done] when the display has it. [panels]: the panel of the rules, the pane "Board" and the line at the top, when the display must also have their next frame. */
    private fun display(done: (Boolean) -> Unit, panels: List<View>) {
        attached(bar) {
            // A path that has just gone must be off the display too. A new path has nobody who waits for it.
            committed(listOf(bar) + listOfNotNull(path.takeIf { Pane.PATH in panes.on }) + panels) {
                afterFrames(FRAMES) {
                    if (path.isEmpty) panes.path(false) // also: a window above the board marks each touch of the game as covered
                    done(true)
                }
            }
        }
        if (!path.isEmpty) panes.path(true)
    }

    /** Calls [then] one time, when Android has sent a frame of each of [views] to the display queue. */
    private fun committed(views: List<View>, then: () -> Unit) {
        var left = views.size
        for (view in views) {
            view.viewTreeObserver.registerFrameCommitCallback { main.post { if (--left == 0) then() } }
            view.invalidate() // a frame comes also when nothing changed
        }
    }

    /**
     * Does [work] on the main thread and returns when it has called its parameter with true. No call in [LIMIT_MS], a call with false (the bar is folded: no picture, no move), or a closed
     * overlay: an exception.
     */
    private fun onMain(work: (done: (Boolean) -> Unit) -> Unit) {
        val done = CountDownLatch(1)
        var good = false
        main.post {
            if (!panes.open) return@post done.countDown()
            try {
                work { right ->
                    good = right && panes.open
                    done.countDown()
                }
            } catch (_: RuntimeException) { // the window manager refused a window (one that cannot be removed, or added): nobody knows what is on the screen
                good = false
                done.countDown()
            }
        }
        if (!done.await(LIMIT_MS, TimeUnit.MILLISECONDS) || !good) throw Fault(Fault.Kind.PHONE, "display", "The display does not follow the overlay")
    }

    private fun afterFrames(count: Int, then: () -> Unit) {
        if (count == 0) then() else Choreographer.getInstance().postFrameCallback { afterFrames(count - 1, then) }
    }

    /** One time, when the view has its window. A window that was just added has none yet. */
    private fun attached(view: View, then: () -> Unit) {
        if (view.isAttachedToWindow) return then()
        view.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) {
                v.removeOnAttachStateChangeListener(this)
                then()
            }

            override fun onViewDetachedFromWindow(v: View) = Unit
        })
    }

    private fun view(pane: Pane): View = when (pane) {
        Pane.WATCHER -> watcher
        Pane.BAR -> bar
        Pane.PATH -> path
        Pane.HANDLE -> handle
        Pane.RULES -> rules
        Pane.BOARD -> board
        Pane.RESULT -> result
    }

    /** The window of [pane]: exactly its frame. Not focusable, so each touch outside the frame goes to the window below (the game). */
    private fun place(pane: Pane) = LayoutParams(
        pane.width, pane.height, pane.left, pane.top, LayoutParams.TYPE_APPLICATION_OVERLAY,
        LayoutParams.FLAG_NOT_FOCUSABLE or LayoutParams.FLAG_LAYOUT_IN_SCREEN or LayoutParams.FLAG_LAYOUT_NO_LIMITS or
            (if (pane.touch) 0 else LayoutParams.FLAG_NOT_TOUCHABLE) or (if (pane.watch) LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH else 0),
        PixelFormat.TRANSLUCENT,
    ).apply {
        gravity = Gravity.TOP or Gravity.START
        title = pane.title
        windowAnimations = 0 // a window that leaves with an animation stays on the screen for its time
    }

    private companion object {
        const val FRAMES = 2
        const val AWAY_FRAMES = 3
        const val LIMIT_MS = 1_000L
    }
}
