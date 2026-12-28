package dev.autospinner.client.ui

import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.Reading
import dev.autospinner.client.net.SetCell

/** One thing that is drawn, in pixels of its window. Plain numbers, so that a JVM test sees what the phone draws ([ShapePen] only puts them on the canvas). */
sealed class Shape {
    class Box(val left: Float, val top: Float, val right: Float, val bottom: Float, val color: Int) : Shape()
    class Disc(val x: Float, val y: Float, val radius: Float, val color: Int) : Shape()
    class Line(val x1: Float, val y1: Float, val x2: Float, val y2: Float, val width: Float, val color: Int) : Shape()

    /** One line of bold text with its middle at [x], [y]. It is made smaller until it has [most] pixels in width. */
    class Word(val text: String, val x: Float, val y: Float, val size: Float, val most: Float, val color: Int) : Shape()
}

/** A part of the pane or of the panel, for example one that takes a tap. */
data class Area(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    fun has(x: Float, y: Float) = x >= left && x < right && y >= top && y < bottom
}

/** Where the parts of the pane "Board" are, in pixels of its window: 1080 x 1175, with its upper left corner at 0,970 of the screen. */
object PadPlace {
    /** The first row of the board. Above it are the keys, on a dark ground; below it there is no ground: the game stays visible. */
    const val BOARD_TOP = Place.BOARD_TOP - Place.RULES_TOP

    /** The keys keep clear of the column of the square ([Lamp.RULES]). */
    private const val LEFT = Lamp.X + Lamp.SIZE + 12
    private const val RIGHT = Place.WIDTH - 6
    private const val GAP = 8

    fun cell(cell: Cell, boardTop: Int = BOARD_TOP) = Area(cell.column * Cell.SIZE, boardTop + cell.row * Cell.SIZE, (cell.column + 1) * Cell.SIZE, boardTop + (cell.row + 1) * Cell.SIZE)

    val types: List<Area> = ((RIGHT - LEFT - 5 * GAP) / 6).let { wide -> List(6) { Area(LEFT + it * (wide + GAP), 8, LEFT + it * (wide + GAP) + wide, 128) } }
    val hold = Area(LEFT, 138, 480, 258)
    val remove = Area(488, 138, 760, 258)

    /** The one free place, for the marks of a shape shield (#129). Nothing is there yet: no key, and a tap does nothing. */
    val free = Area(768, 138, RIGHT, 258)

    /** Each part that takes a tap, in the order of [Pad.keys]. */
    val keys: List<Area> = Reading.CELLS.map { cell(it) } + types + hold + remove

    /** The number of the part at this place of the window, or -1: between two keys. */
    fun at(x: Float, y: Float): Int = keys.indexOfFirst { it.has(x, y) }
}

/**
 * What the pane "Board" draws, and the rings of the runes that a plan counts (work order 162).
 *
 * The owner compares each sign with the rune below it, on each rune colour and in bright light. So no sign trusts the ground: each disc and each frame has a black AND a white edge, and one of the two
 * stands out from any colour (the lower one of the two contrasts is never below 4.5 to 1). The sign itself is on the disc, with a contrast of 4.5 to 1 or more.
 */
object PadDrawing {
    const val GROUND = 0xFF101820.toInt()
    private const val BLACK = 0xFF000000.toInt()
    private const val WHITE = 0xFFFFFFFF.toInt()

    /** The `?` on a white disc. */
    const val RED = 0xFFC40000.toInt()
    const val SELECTED = 0xFF00E5FF.toInt()
    private const val DEAD = 0xFF2A2F36.toInt()
    private const val DEAD_INK = 0xFF9E9E9E.toInt()
    private const val KEY = 0xFF1565C0.toInt()
    private const val MARKED = 0xFFFFD54F.toInt()

    /** The whole pane. The square of the lamp comes last: nothing is drawn over it. */
    fun pane(pad: Pad): List<Shape> = pad.signs.flatMap { sign(PadPlace.cell(it.cell), it) } +
        Shape.Box(0f, 0f, Place.WIDTH.toFloat(), PadPlace.BOARD_TOP.toFloat(), GROUND) + keys(pad) + square()

    private fun square(): Shape = (Lamp.RULES.x - Pane.BOARD.left).toFloat().let { x -> (Lamp.RULES.y - Pane.BOARD.top).toFloat().let { y -> Shape.Box(x, y, x + Lamp.SIZE, y + Lamp.SIZE, Lamp.COLOR) } }

    private fun keys(pad: Pad): List<Shape> {
        val first = Reading.CELLS.size
        val types = Runes.TYPES.flatMapIndexed { i, type ->
            val key = pad.keys[first + i]
            val at = PadPlace.types[i]
            listOf(box(at, if (key.tap == null) DEAD else type.color)) + (if (key.on) band(at, 0f, 10f, WHITE) else emptyList()) + word(type.sign, at, 84f, if (key.tap == null) DEAD_INK else type.ink)
        }
        val hold = pad.keys[first + 6].let { key ->
            val at = PadPlace.hold
            val ink = if (key.tap == null) DEAD_INK else if (key.on) BLACK else WHITE
            val tick = Area(at.left + 24, at.top + 32, at.left + 80, at.top + 88)
            listOf(box(at, if (key.on) MARKED else if (key.tap == null) DEAD else KEY)) + band(tick, 0f, 7f, ink) + (if (key.on) cross(tick, 12f, 9f, ink) else emptyList()) +
                word(Runes.HOLD, Area(tick.right, at.top, at.right, at.bottom), 50f, ink)
        }
        val remove = pad.keys[first + 7].let { key -> listOf(box(PadPlace.remove, if (key.tap == null) DEAD else KEY), word(Runes.REMOVE, PadPlace.remove, 50f, if (key.tap == null) DEAD_INK else WHITE)) }
        return types + hold + remove
    }

    /** One cell: its frames, the cross of a rune that is not touched, the sign of the PC in the upper left corner, the word of a mark at the lower edge, and the large sign of the owner. */
    private fun sign(at: Area, s: Sign): List<Shape> {
        val rune = s.rune
        val out = ArrayList<Shape>()
        if (s.selected) out += band(at, 0f, 3f, BLACK) + band(at, 3f, 11f, SELECTED) + band(at, 11f, 13f, BLACK)
        if (rune != null) out += ring(at, rune, s.proposed)
        out += if (s.read == null) disc(at.left + 36f, at.top + 36f, 29f, WHITE, "?", 50f, RED) else Runes.type(s.read).let { disc(at.left + 36f, at.top + 36f, 29f, it.color, it.sign, 36f, it.ink) }
        if (s.mark != null) out += tag(s.mark, at)
        if (rune != null) out += Runes.type(rune.base).let { disc(at.left + 122f, at.top + 90f, 42f, it.color, it.sign, 54f, it.ink) }
        return out
    }

    /** A thick frame in the colour of the type, between a black and a white edge; dashed for a proposal. Not touched: a cross under the signs. */
    private fun ring(at: Area, rune: SetCell, dashed: Boolean): List<Shape> {
        val color = Runes.type(rune.base).color
        val frame = listOf(band(at, 14f, 17f, WHITE), band(at, 17f, 27f, color), band(at, 27f, 30f, BLACK)).flatten()
        val cross = if (rune.touch) emptyList() else cross(at, 20f, 28f, BLACK) + cross(at, 20f, 22f, WHITE) + cross(at, 20f, 14f, RED)
        return (if (dashed) frame.flatMap(::dashes) else frame) + cross
    }

    /**
     * The runes of the owner that a plan counts, over its path: the frame, the sign in the lower left corner, and the cross. The path runs through the middle of a cell, its S is a little above and to
     * the left of the middle, and its E below and to the right ([Lane]): this corner covers none of them. [top]: the first row of the board in the window.
     */
    fun rings(runes: List<SetCell>, top: Int): List<Shape> = runes.flatMap { rune ->
        val at = PadPlace.cell(rune.cell, top)
        ring(at, rune, dashed = false) + Runes.type(rune.base).let { disc(at.left + 40f, at.bottom - 40f, 32f, it.color, it.sign, 40f, it.ink) }
    }

    private fun box(a: Area, color: Int) = Shape.Box(a.left.toFloat(), a.top.toFloat(), a.right.toFloat(), a.bottom.toFloat(), color)

    /** The part of [a] between [from] and [to] pixels from its edge: four boxes. */
    private fun band(a: Area, from: Float, to: Float, color: Int): List<Shape> = listOf(
        Shape.Box(a.left + from, a.top + from, a.right - from, a.top + to, color), Shape.Box(a.left + from, a.bottom - to, a.right - from, a.bottom - from, color),
        Shape.Box(a.left + from, a.top + to, a.left + to, a.bottom - to, color), Shape.Box(a.right - to, a.top + to, a.right - from, a.bottom - to, color),
    )

    /** One side of a frame in pieces of 24 pixels with 16 pixels between them. */
    private fun dashes(shape: Shape): List<Shape> {
        val b = shape as Shape.Box
        val flat = b.right - b.left > b.bottom - b.top
        val (from, to) = if (flat) b.left to b.right else b.top to b.bottom
        return generateSequence(from) { it + 40f }.takeWhile { it < to }.map { at -> minOf(at + 24f, to).let { end -> if (flat) Shape.Box(at, b.top, end, b.bottom, b.color) else Shape.Box(b.left, at, b.right, end, b.color) } }.toList()
    }

    private fun cross(a: Area, inset: Float, width: Float, color: Int): List<Shape> = listOf(
        Shape.Line(a.left + inset, a.top + inset, a.right - inset, a.bottom - inset, width, color), Shape.Line(a.right - inset, a.top + inset, a.left + inset, a.bottom - inset, width, color),
    )

    private fun word(text: String, a: Area, size: Float, color: Int) = Shape.Word(text, (a.left + a.right) / 2f, (a.top + a.bottom) / 2f, size, a.right - a.left - 12f, color)

    private fun disc(x: Float, y: Float, radius: Float, color: Int, text: String, size: Float, ink: Int): List<Shape> =
        listOf(Shape.Disc(x, y, radius, BLACK), Shape.Disc(x, y, radius - 3, WHITE), Shape.Disc(x, y, radius - 6, color), Shape.Word(text, x, y, size, 2 * radius - 14, ink))

    /** The word of a mark on a dark ground at the lower edge of the cell. The ground is as wide as the text can be: 15 pixels for each character, and never wider than the cell. */
    private fun tag(text: String, at: Area): List<Shape> {
        val wide = minOf(166f, 20f + 15f * text.length)
        val a = Area(at.left + 7, at.bottom - 40, (at.left + 7 + wide).toInt(), at.bottom - 7)
        return listOf(Shape.Box(a.left - 2f, a.top - 2f, a.right + 2f, a.bottom + 2f, WHITE), box(a, BLACK), word(text, a, 27f, MARKED))
    }
}
