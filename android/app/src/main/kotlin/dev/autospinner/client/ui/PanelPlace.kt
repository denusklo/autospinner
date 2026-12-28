package dev.autospinner.client.ui

/**
 * Where the parts of the panel of the rules are, in pixels of its window, which is 1080 x 1175 with its upper left corner at 0,970 of the screen. The head, the note and the window of the rows share its height
 * (work order 173), and [RulesView] lays all of them out with these numbers.
 *
 * Work order 178: only the rows move. Each line of keys has the height [LINE], for each number of lines and also below a note: the owner taps with a finger, and a line more must not make the keys lower. (81 pixels are what
 * the 13 lines of the list of 2026-12-27 had.) What does not fit is above or below the window of the rows, and he drags it there ([PanelHand]).
 *
 * A tap counts in the WHOLE height of a line. The box that is drawn is smaller, so that two keys are not one, but the space between two boxes is no dead place. Only the gap between two groups of keys of one line is
 * ([APART]): nobody can say which group was meant there.
 */
internal object PanelPlace {
    const val HEAD = 80
    const val NOTE = 56
    const val LINE = 81

    /** The space above the first line of each row. */
    const val ROW = 2

    /** The lower end of the window of the rows. */
    const val BOTTOM = Place.RULES_HEIGHT - 6

    /** The content keeps clear of the column of the lamp, so no text and no key is under the square. The signs of [PanelSigns] are in that column. */
    const val LEFT = Lamp.X + Lamp.SIZE + 12
    const val RIGHT = Place.WIDTH - 6
    const val TITLE = 230

    /** The part of a key that is not drawn: beside it, and above and below it. */
    const val SIDE = 4
    const val GAP = 3

    /** Between two groups of keys in one line (`PanelLine.groups`). */
    const val APART = 40

    /** The switch "no Go" at the right end of the head, and the width that is left for the text of the head. */
    val NO_GO = Area(RIGHT - 4 - NoGoKey.WIDTH, 5, RIGHT - 4, HEAD - 5)
    const val HEAD_WIDTH = RIGHT - 4 - NoGoKey.WIDTH - 8 - LEFT

    /** The first row of pixels of the window of the rows. [note]: a note has its place above it. */
    fun top(note: Boolean) = HEAD + if (note) NOTE else 0
}

/** Where the keys of a panel are: from the left edge of the window, and from the top of the whole list, as if all of it could be seen. */
class PanelLines(panel: Panel) {
    /** The first row of pixels of each line of keys. */
    val tops: List<Int>

    /** The place in which a tap on a key counts, for each key in the order of [Panel.keys]. */
    val keys: List<Area>

    /** The height of the whole list. */
    val height: Int

    init {
        val tops = ArrayList<Int>()
        val keys = ArrayList<Area>()
        var y = 0
        for (row in panel.rows) {
            y += PanelPlace.ROW
            for (line in row.lines) {
                tops += y
                val left = PanelPlace.LEFT + PanelPlace.TITLE
                val wide = PanelPlace.RIGHT - left - line.groups.size * PanelPlace.APART
                for (i in line.keys.indices) {
                    val from = left + line.groups.count { it <= i } * PanelPlace.APART
                    keys += Area(from + wide * i / line.keys.size, y, from + wide * (i + 1) / line.keys.size, y + PanelPlace.LINE)
                }
                y += PanelPlace.LINE
            }
        }
        this.tops = tops
        this.keys = keys
        height = y
    }
}

/**
 * The two signs in the column of the lamp (work order 178): there is more above the window of the rows, there is more below it. Each one is there exactly while something is hidden on its side, and it says how many
 * lines of keys are not whole there. It is no key: a tap on it does nothing. The square of the lamp is between the two, and no sign comes near it.
 */
object PanelSigns {
    const val HEIGHT = 88
    private const val WHITE = 0xFFFFFFFF.toInt()
    private const val BLACK = 0xFF000000.toInt()

    /** [top]: the first row of pixels of the window of the rows. [above], [below]: how many lines are not whole on that side. */
    fun shapes(top: Int, above: Int, below: Int): List<Shape> =
        (if (above == 0) emptyList() else sign(top + 4f, above, up = true)) + if (below == 0) emptyList() else sign(PanelPlace.BOTTOM - HEIGHT.toFloat(), below, up = false)

    /** A white box with an arrow head and the number, the arrow at the end to which it points. */
    private fun sign(y: Float, lines: Int, up: Boolean): List<Shape> {
        val tip = y + if (up) 14f else HEIGHT - 14f
        val foot = y + if (up) 34f else HEIGHT - 34f
        return listOf(
            Shape.Box(2f, y, 40f, y + HEIGHT, WHITE),
            Shape.Line(6f, foot, 21f, tip, 8f, BLACK), Shape.Line(36f, foot, 21f, tip, 8f, BLACK),
            Shape.Word("$lines", 21f, y + if (up) 62f else HEIGHT - 62f, 34f, 34f, BLACK),
        )
    }
}
