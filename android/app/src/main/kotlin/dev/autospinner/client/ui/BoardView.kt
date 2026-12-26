package dev.autospinner.client.ui

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.view.MotionEvent
import android.view.View
import dev.autospinner.client.session.Tap

/**
 * The pane "Board" (work order 162): a window above the team row and the board ([Pane.BOARD]) in which the owner says what a rune is. It draws a [Pad] ([PadDrawing]): the keys on a dark ground above
 * the board, and over the board only the signs. There is NO veil: he compares each sign with the rune below it. So a picture that showed this pane would look like a board: each guard of the panel of
 * the rules holds here too (`Panes`, the square of [Lamp.RULES], which [PadDrawing] draws last).
 *
 * The window takes each touch of its frame, also between two keys, and this view tells [fingers] each of them, as the bar does: a finger here never reaches a portrait or a rune. A tap is a DOWN and an UP
 * on the same part ([PadPlace.at]); it is [onTap] with the tap of that part when the half second of [rest] is over. No tap on the pane closes it: Use and Back are keys of the bar.
 */
class BoardView(context: Context, private val fingers: Fingers, private val rest: KeyRest, private val onTap: (Tap) -> Unit) : View(context) {
    private var pad: Pad? = null
    private val pen = ShapePen()
    private var down = -1

    /** Null: the pane is not on the screen; it keeps what it had. */
    fun set(pad: Pad?) {
        if (pad == null) return
        this.pad = pad
        rest.set(pad.keys.map { Key(it.name, it.tap) })
        invalidate()
    }

    /** [on]: the window is only the shield of its place from now on: it draws nothing, and it takes each touch of its frame. */
    fun blank(on: Boolean) {
        alpha = if (on) 0f else 1f
    }

    override fun onDraw(canvas: Canvas) {
        pad?.let { pen.draw(canvas, PadDrawing.pane(it)) }
    }

    /** As the bar: each touch of the window is told. The pane does not ask for the touches outside of it (the bar does). */
    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> fingers.down(Pane.BOARD)
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> fingers.up(Pane.BOARD)
        }
        return super.dispatchTouchEvent(e)
    }

    @SuppressLint("ClickableViewAccessibility") // no service reads this pane: its parts are drawn, and only a finger uses them
    override fun onTouchEvent(e: MotionEvent): Boolean {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> down = PadPlace.at(e.x, e.y)
            MotionEvent.ACTION_UP -> {
                val i = PadPlace.at(e.x, e.y)
                if (i >= 0 && i == down && rest.takes(i)) pad?.keys?.get(i)?.tap?.let(onTap)
                down = -1
            }
            MotionEvent.ACTION_CANCEL -> down = -1
        }
        return true // also between two keys: no touch of this window goes anywhere else
    }
}
