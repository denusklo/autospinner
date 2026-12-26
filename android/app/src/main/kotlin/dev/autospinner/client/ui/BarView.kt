package dev.autospinner.client.ui

import android.content.Context
import android.graphics.Color
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import dev.autospinner.client.session.Tap

/**
 * The bar: the lamp and the status line, and below them the keys. All sizes are pixels of the one screen, 1080x2340. It tells [fingers] each touch that its window gets.
 * The row has eight places of 135 pixels (work order 153; [Bar.places]): the six keys, Rules, and Enemy read or Board. Each key has its place in each view; a place without a key is grey and
 * empty. The bar has no key for the speed any more.
 * At the right end of the status line: the key Fold (work order 150), when the bar has one. [rest] is the half second of each key; `Panes` begins it again after an unfold, and takes each key away while the window is only the shield of its place (the half second after the tap on Fold).
 */
class BarView(context: Context, private val fingers: Fingers, private val rest: KeyRest, private val onTap: (Tap) -> Unit) : FrameLayout(context) {
    val content = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
    private val status = text(0f).apply {
        gravity = Gravity.CENTER_VERTICAL
        maxLines = 2
        setAutoSizeTextTypeUniformWithConfiguration(20, 36, 1, TypedValue.COMPLEX_UNIT_PX)
    }
    private val keys = List(PLACES) {
        text(0f).apply {
            gravity = Gravity.CENTER
            maxLines = 1
            setAutoSizeTextTypeUniformWithConfiguration(20, 28, 1, TypedValue.COMPLEX_UNIT_PX) // "Enemy read" and "Next wave" fill a key of 135 pixels: a font that is wider must not cut them
        }
    }
    private val fold = text(0f).apply {
        gravity = Gravity.CENTER
        maxLines = 1
        setAutoSizeTextTypeUniformWithConfiguration(20, 28, 1, TypedValue.COMPLEX_UNIT_PX)
        visibility = View.GONE
    }
    private val row = LinearLayout(context)

    init {
        val line = FrameLayout(context)
        line.addView(status, LayoutParams(LayoutParams.MATCH_PARENT, STATUS_HEIGHT).apply { leftMargin = Lamp.X + Lamp.SIZE + 12; rightMargin = 8 })
        line.addView(View(context).apply { setBackgroundColor(Lamp.COLOR) }, LayoutParams(Lamp.SIZE, Lamp.SIZE).apply { leftMargin = Lamp.X; topMargin = Lamp.Y - Place.BAR_TOP })
        line.addView(fold, LayoutParams(FOLD_WIDTH, STATUS_HEIGHT - 10).apply { gravity = Gravity.END or Gravity.TOP; topMargin = 5; rightMargin = 3 })
        content.addView(line, LayoutParams.MATCH_PARENT, STATUS_HEIGHT)
        for (key in keys) row.addView(key, LinearLayout.LayoutParams(0, LayoutParams.MATCH_PARENT, 1f).apply { setMargins(3, 2, 3, 4) })
        content.addView(row, LayoutParams.MATCH_PARENT, Place.BAR_HEIGHT - STATUS_HEIGHT)
        addView(content, LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT)
    }

    fun set(bar: Bar) {
        content.setBackgroundColor(when (bar.tone) { Tone.NORMAL -> 0xFF101820.toInt(); Tone.LOOK -> 0xFF7A3E00.toInt(); Tone.MOVING -> 0xFF8E0000.toInt() })
        status.text = bar.status
        row.visibility = if (bar.keys.isEmpty()) View.INVISIBLE else View.VISIBLE // a bar without keys (the test screen, work order 129): only the status line. The overlay always gives six keys
        val all = bar.places.take(PLACES) // the eight places: the six keys, Rules, Enemy read or Board. A place without a key is dead and has no label
        val first = listOfNotNull(bar.fold) // the key Fold has the first place of the list, so that the place of each other key in it never changes
        rest.set(first + all)
        all.forEachIndexed { i, key ->
            keys[i].maxLines = if (key.live) 2 else 1
            set(keys[i], if (key.live) "${key.label}\n${Key.LIVE}" else key.label, key.tap?.let { tap -> { if (rest.takes(first.size + i)) onTap(tap) } })
        }
        // A bar without the key (the test screen) keeps the whole line for its text.
        val wide = bar.fold == null
        fold.visibility = if (wide) View.GONE else View.VISIBLE
        (status.layoutParams as LayoutParams).let { if ((it.rightMargin == 8) != wide) { it.rightMargin = if (wide) 8 else FOLD_WIDTH + 11; status.layoutParams = it } }
        bar.fold?.let { key -> set(fold, key.label, key.tap?.let { tap -> { if (rest.takes(0)) onTap(tap) } }) }
    }

    /** Before a key gets it. A DOWN outside the bar comes as `ACTION_OUTSIDE`, one time, without its place. */
    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> fingers.down(Pane.BAR)
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> fingers.up(Pane.BAR)
            MotionEvent.ACTION_OUTSIDE -> fingers.outside(e.deviceId)
        }
        return super.dispatchTouchEvent(e)
    }

    private fun set(view: TextView, label: String, click: (() -> Unit)?) {
        view.text = label
        view.setTextColor(if (click == null) Color.GRAY else Color.WHITE)
        view.setBackgroundColor(if (click == null) 0xFF2A2F36.toInt() else 0xFF1565C0.toInt())
        view.setOnClickListener(click?.let { { _ -> it() } })
        view.isClickable = click != null
    }

    private fun text(px: Float) = TextView(context).apply {
        setTextColor(Color.WHITE)
        includeFontPadding = false
        if (px > 0) setTextSize(TypedValue.COMPLEX_UNIT_PX, px)
    }

    private companion object {
        const val PLACES = 8
        const val STATUS_HEIGHT = 77
        const val FOLD_WIDTH = 120
    }
}
