package dev.autospinner.client.ui

import dev.autospinner.client.net.Cleared
import dev.autospinner.client.net.Clears

/**
 * Where the line of what a path clears stands, in pixels of the screen (work order 172, issue #165; the owner: "top of the screen").
 *
 * On each battle screen the game draws a black ornament from row 0 to row 199, without a key and without an enemy. In 3,183 recorded pictures these rows are the same to the last pixel in 3,112 of them (two ornaments
 * and a dimmed one), and no key of the game is in one of the others in a battle. ONE kind of battle has more there: a stage of a player ("關卡編號") has a QR sign (columns 670 to 722) and its number (columns 740 to
 * 1055) at rows 128 to 178, and a line of two rows covers the sign and a part of the number (4 of these pictures; review 172, A-L2). A finger still reaches them. The chest and the coins begin at row 202, the key of
 * the settings at row 202 and "離開預覽" at row 200, so the window ends 36 rows above them. 60 columns at each side stay free: the glass of the phone has round corners.
 */
object ResultPlace {
    const val LEFT = 60
    const val TOP = 16
    const val WIDTH = 960
    const val HEIGHT = 148
}

/**
 * The line itself: `首消: 木4 火3 | 之後: 暗3 心2+5` (work order 172). "2+5" are two groups of one rune type. One line when it fits at the full size, else two, broken at the `|`; when one of the two is too wide, both have
 * smaller letters. The sign of a rune type is the one of the pane "Board": white or black on a disc in the colour of the type, with a white edge. All of it stands on a dark ground of its own, which is
 * only as large as the text needs. Plain numbers, so that a JVM test sees what the phone draws.
 */
object ResultLine {
    const val FIRST = "\u9996\u6D88:"
    const val LATER = "\u4E4B\u5F8C:"

    /** Nothing clears in this part. */
    const val NONE = "\u2013"
    const val GROUND = PadDrawing.GROUND
    private const val WHITE = 0xFFFFFFFF.toInt()
    private const val LABEL = 0xFFFFD54F.toInt()

    /** The height of the letters, and the smallest one that a line can come to: the longest line that a board can give (`ResultLineTest`). */
    const val SIZE = 50f
    const val SMALLEST = 30f

    /** The text starts beside the column of the square ([Lamp.RESULT]). */
    private const val LEFT = 48f
    private const val ROOM = ResultPlace.WIDTH - LEFT - 16
    private const val ROW = 68f

    // the widths, in parts of the height of the letters: an upper bound for the fonts of Android (a digit has 0.58 there). The pen makes a text smaller that is wider all the same ([Shape.Word])
    private const val DIGIT = 0.62f
    private const val WORD = 2.4f
    private const val DISC = 1.16f
    private const val GAP = 0.36f
    private const val BAR = 0.4f

    /** The words of the line, for the tests and the log of a test. */
    fun text(c: Clears) = "$FIRST ${words(c.first)} | $LATER ${words(c.later)}"

    private fun words(part: List<Cleared>) = part.joinToString(" ") { Runes.type(it.base).sign + number(it) }.ifEmpty { NONE }

    private fun number(c: Cleared) = c.groups.joinToString("+")

    /** The width of one part at letters of the height 1. */
    private fun wide(part: List<Cleared>): Float = WORD + if (part.isEmpty()) GAP + DIGIT else part.sumOf { (GAP + DISC + DIGIT * number(it).length).toDouble() }.toFloat()

    fun shapes(c: Clears): List<Shape> {
        val whole = wide(c.first) + 2 * GAP + BAR + wide(c.later)
        val out = ArrayList<Shape>()
        val end: Float
        if (whole * SIZE <= ROOM) {
            val y = ROW / 2 + 8
            var x = part(out, FIRST, c.first, LEFT, y, SIZE) + GAP * SIZE
            out += Shape.Word("|", x + BAR * SIZE / 2, y, SIZE, BAR * SIZE, WHITE)
            x += (BAR + GAP) * SIZE
            end = part(out, LATER, c.later, x, y, SIZE)
        } else {
            val size = minOf(SIZE, ROOM / maxOf(wide(c.first), wide(c.later)))
            end = maxOf(part(out, FIRST, c.first, LEFT, ROW / 2 + 6, size), part(out, LATER, c.later, LEFT, ROW * 3 / 2 + 6, size))
        }
        val ground = Shape.Box(0f, 0f, minOf(end + 16, ResultPlace.WIDTH.toFloat()), if (whole * SIZE <= ROOM) ROW + 16 else ResultPlace.HEIGHT.toFloat(), GROUND)
        return listOf(ground) + out + square()
    }

    /** One part from [x] on, with its middle in the row [y]. Returns where it ends. */
    private fun part(out: MutableList<Shape>, label: String, part: List<Cleared>, x: Float, y: Float, size: Float): Float {
        out += Shape.Word(label, x + WORD * size / 2, y, size, WORD * size, LABEL)
        var at = x + (WORD + GAP) * size
        if (part.isEmpty()) {
            out += Shape.Word(NONE, at + DIGIT * size / 2, y, size, DIGIT * size, WHITE)
            return at + DIGIT * size
        }
        for (one in part) {
            val type = Runes.type(one.base)
            val radius = DISC * size / 2
            out += listOf(Shape.Disc(at + radius, y, radius, WHITE), Shape.Disc(at + radius, y, radius - 3, type.color), Shape.Word(type.sign, at + radius, y, size * 0.8f, 2 * radius - 10, type.ink))
            at += DISC * size
            val text = number(one)
            out += Shape.Word(text, at + DIGIT * text.length * size / 2, y, size, DIGIT * text.length * size, WHITE)
            at += (DIGIT * text.length + GAP) * size
        }
        return at - GAP * size
    }

    /** The square that the check of a picture looks for. It comes last: nothing is drawn over it. */
    private fun square(): Shape = (Lamp.RESULT.x - ResultPlace.LEFT).toFloat().let { x -> (Lamp.RESULT.y - ResultPlace.TOP).toFloat().let { y -> Shape.Box(x, y, x + Lamp.SIZE, y + Lamp.SIZE, Lamp.COLOR) } }
}
