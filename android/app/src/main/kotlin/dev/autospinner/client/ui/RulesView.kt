package dev.autospinner.client.ui

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.InsetDrawable
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import dev.autospinner.client.session.Tap

/**
 * The panel of the rules (work order 153): a window above the team row and the board ([Pane.RULES]). It draws a [Panel]: the head, the note, and one row for each entry of the list of the
 * service, in its order, with one line of keys for each part of a row. All sizes are pixels of the one screen, 1080x2340. It has no scroll: the list has at most
 * `Options.MOST_LINES` lines of `Options.MOST_KEYS` keys, and the lines share the height.
 * The word of a part ("at least") has a line of its own below the title, so a long title never takes it away: without it two lines of keys of one rule look the same (issue #134). A title or a head that
 * does not fit in the smallest letters ends with a mark.
 *
 * The window takes each touch of its frame, and this view tells [fingers] each of them, as the bar does: a finger beside a key is a touch of the app, never of a portrait or a rune.
 * A tap on a value is [onTap] with the tap of that key, when the half second of [rest] is over. No tap on the panel closes it: Use and Back are keys of the bar.
 * The square of [Lamp.RULES] is at the left edge, above everything else of the panel: the check of a picture looks for it. Nothing of the rows is drawn under it.
 * At the right end of the head: the switch "no Go" ([NoGoKey], work order 172). It has the last number of [Panel.rests].
 */
class RulesView(context: Context, private val fingers: Fingers, private val rest: KeyRest, private val onTap: (Tap) -> Unit) : FrameLayout(context) {
    private val head = text(0f).apply { maxLines = 3; ellipsize = TextUtils.TruncateAt.END; gravity = Gravity.CENTER_VERTICAL; setAutoSizeTextTypeUniformWithConfiguration(SMALLEST, 30, 1, TypedValue.COMPLEX_UNIT_PX) }
    private val note = text(28f).apply { maxLines = 2; gravity = Gravity.CENTER_VERTICAL; setTextColor(0xFFFFC107.toInt()) }
    private val rows = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
    private val noGo = NoGoKey(context)

    init {
        setBackgroundColor(0xFF101820.toInt()) // not transparent: the board behind it has many colours, and nothing of the game must look like a part of the panel
        isClickable = true // a touch beside a key ends here
        note.setAutoSizeTextTypeUniformWithConfiguration(SMALLEST, 28, 1, TypedValue.COMPLEX_UNIT_PX) // two lines of it have smaller letters: the lines of keys need the height
        val content = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
        val top = LinearLayout(context)
        top.addView(head, LinearLayout.LayoutParams(0, LayoutParams.MATCH_PARENT, 1f))
        top.addView(noGo, LinearLayout.LayoutParams(NoGoKey.WIDTH, LayoutParams.MATCH_PARENT).apply { setMargins(8, 5, 4, 5) })
        content.addView(top, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, HEAD_HEIGHT))
        content.addView(note, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, NOTE_HEIGHT))
        content.addView(rows, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, 0, 1f))
        // The content keeps clear of the column of the lamp, so no text and no key is under the square.
        addView(content, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT).apply { leftMargin = Lamp.X + Lamp.SIZE + 12; rightMargin = 6; bottomMargin = PanelPlace.EDGE })
        addView(View(context).apply { setBackgroundColor(Lamp.COLOR) }, LayoutParams(Lamp.SIZE, Lamp.SIZE).apply { leftMargin = Lamp.RULES.x; topMargin = Lamp.RULES.y - Place.RULES_TOP })
    }

    /** Null: the panel is not on the screen; it keeps what it had. */
    fun set(panel: Panel?) {
        if (panel == null) return
        head.text = panel.head
        note.text = panel.note.orEmpty()
        note.visibility = if (panel.note == null) View.GONE else View.VISIBLE
        rest.set(panel.rests)
        noGo.set(panel.noGo) { if (rest.takes(panel.keys.size)) onTap(Tap.NoGo) }
        rows.removeAllViews()
        var number = 0
        for (row in panel.rows) for ((n, line) in row.lines.withIndex()) {
            val strip = LinearLayout(context)
            // the title in the first line of its row, and the word of a part ("at least") below it; a later line of the same row has only its part
            val names = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_VERTICAL }
            if (n == 0) names.addView(text(0f).apply {
                text = row.title
                maxLines = if (line.part == null) 3 else 2 // with 13 lines of keys a line has 81 pixels, and 77 below a note (`PanelPlace`): room for three lines of the smallest letters, or for two and a part
                ellipsize = TextUtils.TruncateAt.END
                gravity = Gravity.CENTER_VERTICAL
                setAutoSizeTextTypeUniformWithConfiguration(SMALLEST, 30, 1, TypedValue.COMPLEX_UNIT_PX)
            }, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, 0, 1f))
            line.part?.let { part -> names.addView(text(PART).apply { text = part; maxLines = 1; ellipsize = TextUtils.TruncateAt.END }, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT)) }
            strip.addView(names, LinearLayout.LayoutParams(TITLE_WIDTH, LayoutParams.MATCH_PARENT))
            for (key in line.keys) {
                val i = number++
                strip.addView(text(0f).apply {
                    text = key.label
                    maxLines = 2
                    gravity = Gravity.CENTER
                    setAutoSizeTextTypeUniformWithConfiguration(20, 34, 1, TypedValue.COMPLEX_UNIT_PX)
                    // marked: bright, with dark bold text; not marked: the blue of a key of the bar; grey: it cannot go with a marked value
                    setTextColor(if (key.tap == null) Color.GRAY else if (key.on) Color.BLACK else Color.WHITE)
                    // the view has the whole height of the line and its share of the width, so a tap between two boxes counts for the nearer key; only the box is drawn smaller
                    background = InsetDrawable(ColorDrawable(if (key.on) 0xFFFFD54F.toInt() else if (key.tap == null) 0xFF2A2F36.toInt() else 0xFF1565C0.toInt()), PanelPlace.SIDE, PanelPlace.GAP, PanelPlace.SIDE, PanelPlace.GAP)
                    setPadding(PanelPlace.SIDE + 6, PanelPlace.GAP, PanelPlace.SIDE + 6, PanelPlace.GAP) // behind the background, which sets a padding of its own
                    if (key.on) setTypeface(typeface, Typeface.BOLD)
                    key.tap?.let { tap -> setOnClickListener { if (rest.takes(i)) onTap(tap) } }
                    isClickable = key.tap != null
                }, LinearLayout.LayoutParams(0, LayoutParams.MATCH_PARENT, 1f))
            }
            rows.addView(strip, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, 0, 1f).apply { topMargin = if (n == 0) PanelPlace.ROW else 0 })
        }
    }

    /** As the bar: each touch of the window is told. The panel does not ask for the touches outside of it (the bar does). */
    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> fingers.down(Pane.RULES)
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> fingers.up(Pane.RULES)
        }
        return super.dispatchTouchEvent(e)
    }

    private fun text(px: Float) = TextView(context).apply {
        setTextColor(Color.WHITE)
        includeFontPadding = false
        if (px > 0) setTextSize(TypedValue.COMPLEX_UNIT_PX, px)
    }

    internal companion object {
        private const val HEAD_HEIGHT = PanelPlace.HEAD
        private const val NOTE_HEIGHT = PanelPlace.NOTE
        const val TITLE_WIDTH = 230

        /** The smallest letters of the head and of a title, and the letters of a part, in pixels. */
        const val SMALLEST = 20
        private const val PART = 22f
    }
}
