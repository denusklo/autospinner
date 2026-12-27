package dev.autospinner.client.ui

import android.content.Context
import android.graphics.Canvas
import android.view.View
import dev.autospinner.client.net.Clears

/**
 * The line at the top of the screen (work order 172): it draws the shapes of [ResultLine] and takes no touch. Its window ([Pane.RESULT]) is the ONE window of the app that stays on the screen while the finger
 * moves. It has no key and no listener.
 */
class ResultView(context: Context) : View(context) {
    private var clears: Clears? = null
    private var blank = false
    private val pen = ShapePen()

    /** Null: the window is not on the screen; it keeps what it had. */
    fun set(clears: Clears?) {
        if (clears == null) return
        this.clears = clears
        invalidate()
    }

    /** [on]: it draws nothing from now on, for a picture. The window itself stays: nothing below it changes, because it takes no touch. */
    fun blank(on: Boolean) {
        blank = on
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        if (!blank) clears?.let { pen.draw(canvas, ResultLine.shapes(it)) }
    }
}
