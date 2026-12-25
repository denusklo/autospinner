package dev.autospinner.client.ui

import android.content.Context
import android.graphics.Color
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.widget.FrameLayout
import android.widget.TextView

/**
 * The handle of a folded bar (work order 150): the square of [Lamp] and one word. Its window has the size of [Handle] and nothing more, so each touch beside it is for the game.
 * A tap on it is [onTap], when the half second of [rest] is over. It tells [fingers] each touch, as the bar does.
 */
class HandleView(context: Context, private val fingers: Fingers, private val rest: KeyRest, private val onTap: () -> Unit) : FrameLayout(context) {
    init {
        setBackgroundColor(0xFF101820.toInt())
        addView(View(context).apply { setBackgroundColor(Lamp.COLOR) }, LayoutParams(Lamp.SIZE, Lamp.SIZE).apply { leftMargin = Lamp.HANDLE.x - Handle.LEFT; topMargin = Lamp.HANDLE.y - Handle.TOP })
        addView(TextView(context).apply {
            text = Handle.LABEL
            gravity = Gravity.CENTER
            maxLines = 1
            includeFontPadding = false
            setTextColor(Color.WHITE)
            setTextSize(TypedValue.COMPLEX_UNIT_PX, 26f)
        }, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT).apply { leftMargin = Lamp.HANDLE.x - Handle.LEFT + Lamp.SIZE })
        setOnClickListener { if (rest.takes(0)) onTap() }
    }

    /** As the bar: a DOWN outside the handle comes as `ACTION_OUTSIDE`, one time, without its place. */
    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> fingers.down(Pane.HANDLE)
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> fingers.up(Pane.HANDLE)
            MotionEvent.ACTION_OUTSIDE -> fingers.outside(e.deviceId)
        }
        return super.dispatchTouchEvent(e)
    }
}
