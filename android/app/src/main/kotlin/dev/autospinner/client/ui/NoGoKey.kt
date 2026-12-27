package dev.autospinner.client.ui

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.util.TypedValue
import android.view.Gravity
import android.widget.TextView

/**
 * The switch "no Go" at the right end of the head of the panel (work order 172, issue #166). Its label says its state, and while it is ON it is bright, as a marked key. It takes no line of the list.
 * It only draws: [RulesView] takes the tap on its place (`PanelPlace.NO_GO`) and asks for its half second, and the state machine changes it (`session/NoGo.kt`).
 */
class NoGoKey(context: Context) : TextView(context) {
    init {
        gravity = Gravity.CENTER
        includeFontPadding = false
        maxLines = 1
        setPadding(6, 0, 6, 0)
        setAutoSizeTextTypeUniformWithConfiguration(20, 32, 1, TypedValue.COMPLEX_UNIT_PX)
    }

    fun set(on: Boolean) {
        text = label(on)
        setTextColor(if (on) Color.BLACK else Color.WHITE)
        setTypeface(null, if (on) Typeface.BOLD else Typeface.NORMAL)
        setBackgroundColor(if (on) 0xFFFFD54F.toInt() else 0xFF1565C0.toInt())
    }

    companion object {
        const val WIDTH = 200

        fun label(on: Boolean) = "${Presenter.NO_GO}: ${if (on) "ON" else "OFF"}"
    }
}
