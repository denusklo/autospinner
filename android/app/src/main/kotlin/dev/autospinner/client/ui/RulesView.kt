package dev.autospinner.client.ui

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.InsetDrawable
import android.text.Layout
import android.text.SpannableString
import android.text.StaticLayout
import android.text.TextPaint
import android.text.TextUtils
import android.text.style.ForegroundColorSpan
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.animation.AnimationUtils
import android.widget.FrameLayout
import android.widget.TextView
import dev.autospinner.client.session.Tap

/**
 * The panel of the rules (work order 153): a window above the team row and the board ([Pane.RULES]). It draws a [Panel]: the head, the note, and one row for each entry of the list of the
 * service, in its order, with one line of keys for each part of a row. All sizes are pixels of the one screen, 1080x2340 ([PanelPlace], [PanelLines]).
 * The word of a part ("at least") has a line of its own below the title, so a long title never takes it away: without it two lines of keys of one rule look the same (issue #134). A title or a head that
 * does not fit in the smallest letters ends with a mark.
 *
 * **Only the rows move** (work order 178): the head, the note, the switch, the square of the lamp and the frame of the window stay where they are. [PanelHand] has the rules of the finger and says how far the list is up;
 * this class gives it each touch and draws the list there. Two signs in the column of the lamp say that there is more above or below ([PanelSigns]). The head names each mark, also in a row that cannot be seen
 * ([Panel.headline]).
 *
 * The window takes each touch of its frame, and this view tells [fingers] each of them, as the bar does: a finger beside a key is a touch of the app, never of a portrait or a rune.
 * No child of this view gets a touch. A tap on a value is [onTap] with the tap of that key, when the half second of [rest] is over. No tap on the panel closes it: Use and Back are keys of the bar.
 * The square of [Lamp.RULES] is at the left edge, above everything else of the panel: the check of a picture looks for it. Nothing of the rows is drawn under it.
 * At the right end of the head: the switch "no Go" ([NoGoKey], work order 172). It has the last number of [Panel.rests].
 */
class RulesView(context: Context, private val fingers: Fingers, private val rest: KeyRest, private val onTap: (Tap) -> Unit) : FrameLayout(context) {
    private val head = text(0f).apply {
        maxLines = 3
        ellipsize = TextUtils.TruncateAt.END
        gravity = Gravity.CENTER_VERTICAL
        breakStrategy = Layout.BREAK_STRATEGY_SIMPLE
        isFallbackLineSpacing = false // a line with a Chinese sign is as high as one without: three higher ones needed 87 of the 80 pixels, and the last one lost its foot (review 178, L2)
        setAutoSizeTextTypeUniformWithConfiguration(SMALLEST, 30, 1, TypedValue.COMPLEX_UNIT_PX)
    }
    private val note = text(28f).apply { maxLines = 2; gravity = Gravity.CENTER_VERTICAL; setTextColor(0xFFFFC107.toInt()) }
    private val noGo = NoGoKey(context)
    private val window = FrameLayout(context) // what is outside of its frame is not drawn
    private val list = FrameLayout(context) // all rows, as high as they are; [roll] moves it
    private val signs = Signs(context)
    private val hand = PanelHand()
    private var panel: Panel? = null
    private var keys = emptyList<TextView>()
    private var built: List<Any?>? = null // the texts for which [list] has its views
    private val step = Runnable {
        hand.pass(AnimationUtils.currentAnimationTimeMillis())
        roll()
    }

    init {
        setBackgroundColor(0xFF101820.toInt()) // not transparent: the board behind it has many colours, and nothing of the game must look like a part of the panel
        note.setAutoSizeTextTypeUniformWithConfiguration(SMALLEST, 28, 1, TypedValue.COMPLEX_UNIT_PX) // two lines of it have smaller letters
        window.addView(list, at(0, 0, PanelPlace.RIGHT - PanelPlace.LEFT, 0))
        addView(window, at(PanelPlace.LEFT, PanelPlace.HEAD, PanelPlace.RIGHT - PanelPlace.LEFT, 0))
        addView(head, at(PanelPlace.LEFT, 0, PanelPlace.HEAD_WIDTH, PanelPlace.HEAD))
        addView(noGo, PanelPlace.NO_GO.let { at(it.left, it.top, it.right - it.left, it.bottom - it.top) })
        addView(note, at(PanelPlace.LEFT, PanelPlace.HEAD, PanelPlace.RIGHT - PanelPlace.LEFT, PanelPlace.NOTE))
        addView(signs, at(0, 0, PanelPlace.LEFT, Place.RULES_HEIGHT))
        addView(View(context).apply { setBackgroundColor(Lamp.COLOR) }, at(Lamp.RULES.x, Lamp.RULES.y - Place.RULES_TOP, Lamp.SIZE, Lamp.SIZE)) // the last one: nothing is drawn over it
    }

    /** Null: the panel is not on the screen, or only as the shield of its place; it keeps what it had, and its list stands still. */
    fun set(panel: Panel?) {
        hand.set(panel)
        this.panel = panel
        if (panel == null) return
        rest.set(panel.rests)
        val text = panel.headline(::fits)
        head.text = SpannableString(text).apply { setSpan(ForegroundColorSpan(MARK), text.indexOf('\n') + 1, text.length, 0) } // the marks have the colour of a marked key: they are no word of the PC
        note.text = panel.note.orEmpty()
        noGo.set(panel.noGo)
        build(panel)
        for ((view, key) in keys.zip(panel.keys)) dress(view, key)
        place(window, PanelPlace.LEFT, hand.top, PanelPlace.BOTTOM - hand.top)
        roll()
    }

    /** The views of the rows, one time for a list: a mark changes only how a key looks. (40 lines have 400 views, and to make them again at each tap would take longer than a frame.) */
    private fun build(panel: Panel) {
        val texts = panel.rows.flatMap { row -> listOf(row.title) + row.lines.flatMap { line -> listOf(line.part, line.groups, line.keys.size) } }
        if (texts == built) return
        built = texts
        list.removeAllViews()
        val lines = PanelLines(panel)
        place(list, 0, 0, lines.height)
        var number = 0
        for (row in panel.rows) for ((n, line) in row.lines.withIndex()) {
            val y = lines.tops[number++]
            // the title in the first line of its row, and the word of a part ("at least") below it; a later line of the same row has only its part
            val part = if (line.part == null) 0 else PART_HEIGHT
            if (n == 0) list.addView(text(0f).apply {
                text = row.title
                maxLines = if (line.part == null) 3 else 2 // room for three lines of the smallest letters, or for two and a part
                ellipsize = TextUtils.TruncateAt.END
                gravity = Gravity.CENTER_VERTICAL
                setAutoSizeTextTypeUniformWithConfiguration(SMALLEST, 30, 1, TypedValue.COMPLEX_UNIT_PX)
            }, at(0, y, TITLE_WIDTH, PanelPlace.LINE - part))
            if (line.part != null) list.addView(
                text(PART).apply { text = line.part; maxLines = 1; ellipsize = TextUtils.TruncateAt.END; gravity = Gravity.CENTER_VERTICAL },
                if (n == 0) at(0, y + PanelPlace.LINE - part, TITLE_WIDTH, part) else at(0, y, TITLE_WIDTH, PanelPlace.LINE),
            )
        }
        keys = lines.keys.map { a ->
            text(0f).apply {
                maxLines = 2
                gravity = Gravity.CENTER
                setAutoSizeTextTypeUniformWithConfiguration(20, 34, 1, TypedValue.COMPLEX_UNIT_PX)
            }.also { list.addView(it, at(a.left - PanelPlace.LEFT, a.top, a.right - a.left, a.bottom - a.top)) }
        }
    }

    /** Marked: bright, with dark bold text; not marked: the blue of a key of the bar; grey: it cannot go with a marked value. */
    private fun dress(view: TextView, key: PanelKey) {
        val look = Triple(key.label, key.on, key.tap == null)
        if (view.tag == look) return
        view.tag = look
        view.text = key.label
        view.setTextColor(if (key.tap == null) Color.GRAY else if (key.on) Color.BLACK else Color.WHITE)
        view.setTypeface(null, if (key.on) Typeface.BOLD else Typeface.NORMAL)
        // the view has the whole height of the line and its share of the width, and a tap counts in all of it ([PanelLines]); only the box is drawn smaller
        view.background = InsetDrawable(ColorDrawable(if (key.on) MARK else if (key.tap == null) 0xFF2A2F36.toInt() else 0xFF1565C0.toInt()), PanelPlace.SIDE, PanelPlace.GAP, PanelPlace.SIDE, PanelPlace.GAP)
        view.setPadding(PanelPlace.SIDE + 6, PanelPlace.GAP, PanelPlace.SIDE + 6, PanelPlace.GAP) // behind the background, which sets a padding of its own
    }

    /** The list is where [hand] says, with its signs. While it runs by itself, the next frame of the display asks again. */
    private fun roll() {
        list.translationY = -hand.offset.toFloat()
        signs.show(PanelSigns.shapes(hand.top, hand.above, hand.below))
        removeCallbacks(step)
        if (hand.runs) postOnAnimation(step)
    }

    /** The head has the room for this text in its smallest letters. It measures as [head] draws: the same way to break a line, and the same height of a line with Chinese signs. */
    private fun fits(text: String): Boolean {
        val paint = TextPaint(head.paint).apply { textSize = SMALLEST.toFloat() }
        return StaticLayout.Builder.obtain(text, 0, text.length, paint, PanelPlace.HEAD_WIDTH).setIncludePad(false).setBreakStrategy(Layout.BREAK_STRATEGY_SIMPLE).setUseLineSpacingFromFallbacks(false).build().let { it.lineCount <= 3 && it.height <= PanelPlace.HEAD }
    }

    /** As the bar: each touch of the window is told. The panel does not ask for the touches outside of it (the bar does). */
    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> fingers.down(Pane.RULES)
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> fingers.up(Pane.RULES)
        }
        return super.dispatchTouchEvent(e)
    }

    /** No child gets a touch: a key and a drag begin at the same place, and [PanelHand] alone says which of them it is. */
    override fun onInterceptTouchEvent(e: MotionEvent) = true

    @SuppressLint("ClickableViewAccessibility") // no service reads this panel: only a finger uses it
    override fun onTouchEvent(e: MotionEvent): Boolean {
        for (i in 0 until e.historySize) hand.touch(e.actionMasked, e.getHistoricalX(i), e.getHistoricalY(i), e.getHistoricalEventTime(i)) // the places of the finger between two frames of the display
        val key = hand.touch(e.actionMasked, e.x, e.y, e.eventTime)
        roll()
        if (rest.takes(key)) panel?.tap(key)?.let(onTap)
        return true // also beside a key: no touch of this window goes anywhere else
    }

    /** The window has left the screen, also for a picture or a move: its list does not run on. */
    override fun onDetachedFromWindow() {
        super.onDetachedFromWindow()
        set(null)
        removeCallbacks(step)
    }

    private fun at(left: Int, top: Int, width: Int, height: Int) = LayoutParams(width, height).apply { leftMargin = left; topMargin = top }

    private fun place(view: View, left: Int, top: Int, height: Int) {
        val now = view.layoutParams as LayoutParams
        if (now.topMargin != top || now.height != height) view.layoutParams = at(left, top, now.width, height)
    }

    private fun text(px: Float) = TextView(context).apply {
        setTextColor(Color.WHITE)
        includeFontPadding = false
        if (px > 0) setTextSize(TypedValue.COMPLEX_UNIT_PX, px)
    }

    /** The two signs, drawn as they are in [PanelSigns]. */
    private class Signs(context: Context) : View(context) {
        private val pen = ShapePen()
        private var shapes = emptyList<Shape>()

        fun show(shapes: List<Shape>) {
            this.shapes = shapes
            invalidate()
        }

        override fun onDraw(canvas: Canvas) = pen.draw(canvas, shapes)
    }

    internal companion object {
        const val TITLE_WIDTH = PanelPlace.TITLE

        /** The smallest letters of the head and of a title, and the letters of a part, in pixels. */
        const val SMALLEST = 20
        private const val PART = 22f
        private const val PART_HEIGHT = 27

        /** The colour of a mark: on its key, and its words in the head. */
        private const val MARK = 0xFFFFD54F.toInt()
    }
}
