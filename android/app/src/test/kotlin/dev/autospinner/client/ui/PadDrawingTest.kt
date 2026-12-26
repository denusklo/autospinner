package dev.autospinner.client.ui

import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.Fields
import dev.autospinner.client.net.HandBoard
import dev.autospinner.client.net.Json
import dev.autospinner.client.net.Reading
import dev.autospinner.client.net.SetCell
import dev.autospinner.client.session.BoardDraft
import dev.autospinner.client.session.BoardNow
import dev.autospinner.client.session.BoardTap
import dev.autospinner.client.session.Phase
import dev.autospinner.client.session.View
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.math.pow

/** Work order 162: what the pane "Board" draws and where a tap on it lands, as plain numbers. */
class PadDrawingTest {
    private val rows = listOf("wfgldh", "fhw?ll", "gdf?hl", "wwgfdl", "?ldgfw")

    private fun cell(c: SetCell) = HandBoard.cell("${c.cell.column},${c.cell.row}", c.base, c.touch)

    /** A pane with everything: a set rune, one that is not touched, two proposals, each of the six types, the words of marks, and a selected cell. */
    private fun full(): Pad {
        val set = listOf(SetCell(Cell(3, 1), 'h', true), SetCell(Cell(2, 3), 'g', false))
        val text = HandBoard.reading(rows = rows, marks = mapOf("3,1" to "?", "2,3" to "frozen", "5,0" to "electrified!", "0,4" to "?"), cells = set.map(::cell), known = listOf(HandBoard.cell("3,2", 'd', null)))
        return pad(BoardDraft.of(Reading.of(Fields.of(Json.parse(text), "reading")), listOf(Cell(0, 4)), set + SetCell(Cell(5, 1), 'l', true)))
    }

    private fun pad(d: BoardDraft) = Runes.pad(View(Phase.BOARD, "x", null, emptyList(), false, 1, false, null, board = BoardNow(d.reading, d)))!!

    /** The shapes of one cell of [pad]. */
    private fun of(pad: Pad, cell: Cell) = PadDrawing.pane(Pad(listOf(pad.signs.single { it.cell == cell }), pad.keys)).filter { top(it) >= PadPlace.BOARD_TOP }

    private fun light(color: Int): Double {
        fun part(shift: Int) = ((color shr shift and 255) / 255.0).let { if (it <= 0.03928) it / 12.92 else ((it + 0.055) / 1.055).pow(2.4) }
        return 0.2126 * part(16) + 0.7152 * part(8) + 0.0722 * part(0)
    }

    /** The contrast of two colours, 1 to 21 (WCAG 2.1): 4.5 is the limit for a small text. */
    private fun contrast(a: Int, b: Int) = listOf(light(a), light(b)).sorted().let { (low, high) -> (high + 0.05) / (low + 0.05) }

    // ---- readable on each rune, in bright light

    @Test
    fun `each sign stands out from its disc, and each disc from every ground - its edge is black and white, so one of the two always has a contrast of 4_5 or more`() {
        for (type in Runes.TYPES) assertTrue("${type.name}: ${contrast(type.color, type.ink)}", contrast(type.color, type.ink) >= 4.5)
        assertTrue("the red `?` on white", contrast(PadDrawing.RED, WHITE) >= 5)
        // every ground that a rune can have: 4,096 colours. In the worst case black and white are equally far from it, and that contrast is 4.58
        var worst = 21.0
        for (r in 0..15) for (g in 0..15) for (b in 0..15) (BLACK or (r * 17 shl 16) or (g * 17 shl 8) or b * 17).let { ground -> worst = minOf(worst, maxOf(contrast(ground, WHITE), contrast(ground, BLACK))) }
        assertTrue("$worst", worst >= 4.5)
        // no two types have the same colour, and the signs are those of the game, in the order of the protocol
        assertEquals(6, Runes.TYPES.map { it.color }.toSet().size)
        assertEquals("\u6C34\u706B\u6728\u5149\u6697\u5FC3", Runes.TYPES.joinToString("") { it.sign })
        assertEquals(Reading.TYPES, Runes.TYPES.joinToString("") { "${it.base}" })
        // each disc of the pane and of the rings has the two edges: black outside, white inside it, then the colour
        for (shapes in listOf(PadDrawing.pane(full()), PadDrawing.rings(listOf(SetCell(Cell(3, 1), 'h', true)), 0))) {
            val discs = shapes.filterIsInstance<Shape.Disc>()
            assertTrue(discs.isNotEmpty() && discs.size % 3 == 0)
            for ((a, b, c) in discs.chunked(3)) {
                assertEquals(listOf(BLACK, WHITE), listOf(a.color, b.color))
                assertTrue(a.radius >= b.radius + 3 && b.radius >= c.radius + 3 && listOf(b, c).all { it.x == a.x && it.y == a.y })
            }
        }
    }

    // ---- no veil, and nothing outside its cell

    @Test
    fun `over the board there is no veil - each cell has only its signs, inside its own frame, and a rune that the PC reads keeps all but its upper left corner`() {
        val quiet = pad(BoardDraft.of(Reading("f1", List(5) { "wfgldh" }, emptyMap(), emptyList(), emptyMap()), emptyList(), emptyList()))
        val shapes = PadDrawing.pane(quiet).filter { bottom(it) > PadPlace.BOARD_TOP }
        assertEquals("30 discs with their two edges and their sign, and nothing else", listOf(90, 30, 0, 0), listOf(shapes.count { it is Shape.Disc }, shapes.count { it is Shape.Word }, shapes.count { it is Shape.Box }, shapes.count { it is Shape.Line }))
        for (disc in shapes.filterIsInstance<Shape.Disc>()) assertTrue("65 of the 180 pixels at most", disc.x % 180 - disc.radius >= 0 && disc.x % 180 + disc.radius <= 65 && (disc.y - PadPlace.BOARD_TOP) % 180 + disc.radius <= 65)
        // with everything on it: each shape is inside its cell, so no sign can be read as the sign of a neighbour
        val pad = full()
        for (cell in Reading.CELLS) {
            val at = PadPlace.cell(cell)
            val alone = of(pad, cell)
            assertTrue(alone.isNotEmpty())
            for (s in alone) assertTrue("$cell: ${s.javaClass.simpleName} ${left(s)},${top(s)} to ${right(s)},${bottom(s)}", left(s) >= at.left && right(s) <= at.right && top(s) >= at.top && bottom(s) <= at.bottom)
        }
        // no box over the board is larger than the ground of a word: 37 pixels in its smaller direction
        for (s in PadDrawing.pane(pad)) if (s is Shape.Box && s.bottom > PadPlace.BOARD_TOP) assertTrue("a veil: ${s.right - s.left} x ${s.bottom - s.top}", minOf(s.right - s.left, s.bottom - s.top) <= 37)
    }

    @Test
    fun `what each cell shows - the sign of the PC or a red question mark, the word of a mark, a thick frame for a set rune, a dashed one for a proposal, a cross for Don't touch`() {
        val pad = full()
        fun words(cell: Cell) = of(pad, cell).filterIsInstance<Shape.Word>().map { it.text }
        fun boxes(cell: Cell, color: Int) = of(pad, cell).filterIsInstance<Shape.Box>().count { it.color == color }
        val color = Runes.TYPES.associate { it.base to it.color }
        assertEquals("a rune that the PC reads", listOf("\u6C34"), words(Cell(0, 0)))
        assertEquals("unknown to the PC, set to Heart: both signs, and the mark without a name", listOf("?", "?", "\u5FC3"), words(Cell(3, 1)))
        assertEquals("the red `?`", PadDrawing.RED, of(pad, Cell(3, 1)).filterIsInstance<Shape.Word>().first().color)
        assertEquals("the word of a mark", listOf("\u5FC3", "electrified!"), words(Cell(5, 0)))
        assertEquals("the frame of a set rune has four whole sides in the colour of its type", 4, boxes(Cell(3, 1), color.getValue('h')))
        assertTrue("the frame of a proposal is in pieces", boxes(Cell(3, 2), color.getValue('d')) >= 12 && boxes(Cell(5, 1), color.getValue('l')) >= 12)
        assertEquals("Don't touch: a cross of two lines, each with its edges, and only there", listOf(6, 0, 0), listOf(Cell(2, 3), Cell(3, 1), Cell(3, 2)).map { c -> of(pad, c).count { it is Shape.Line } })
        assertEquals("the selected cell, and only that one", listOf(Cell(0, 4)), Reading.CELLS.filter { boxes(it, PadDrawing.SELECTED) > 0 })
        // the rings over a path: the frame, the sign in the lower left corner, the cross. The middle of a rune that is touched, where the path runs, stays free
        val rings = PadDrawing.rings(listOf(SetCell(Cell(3, 1), 'h', true), SetCell(Cell(2, 3), 'g', false)), 0)
        assertEquals(listOf("\u5FC3", "\u6728"), rings.filterIsInstance<Shape.Word>().map { it.text })
        assertEquals(6, rings.count { it is Shape.Line })
        val at = PadPlace.cell(Cell(3, 1), 0)
        assertTrue(PadDrawing.rings(listOf(SetCell(Cell(3, 1), 'h', true)), 0).none { s -> left(s) < at.left + 104 && right(s) > at.left + 76 && top(s) < at.top + 104 && bottom(s) > at.top + 76 })
        assertTrue(rings.all { top(it) >= 0 && bottom(it) <= Place.BOARD_HEIGHT })
        // and the S and the E of the path (`PathView`: 36 pixels around the ends of the line) are not under the sign
        val ends = Lane.points(listOf(Cell(3, 1), Cell(3, 2))).let { listOf(it.first(), Lane.points(listOf(Cell(3, 2), Cell(3, 1))).last()) }
        for (disc in PadDrawing.rings(listOf(SetCell(Cell(3, 1), 'h', true)), 0).filterIsInstance<Shape.Disc>()) for (end in ends) assertTrue("${end.x},${end.y}", kotlin.math.hypot(disc.x - end.x, disc.y - end.y) > disc.radius + 36)
    }

    // ---- the square

    @Test
    fun `the square that the check of a picture looks for is drawn last, whole and in its colour, and no other part of the pane is on it`() {
        val shapes = PadDrawing.pane(full())
        assertEquals("the last shape is the square: nothing is drawn over it", Lamp.COLOR, color(shapes.last()))
        val square = shapes.last() as Shape.Box
        assertEquals("the place of `Lamp.RULES`, in pixels of the screen", listOf(Lamp.RULES.x, Lamp.RULES.y, Lamp.SIZE, Lamp.SIZE, Lamp.COLOR), listOf(square.left.toInt() + Pane.BOARD.left, square.top.toInt() + Pane.BOARD.top, (square.right - square.left).toInt(), (square.bottom - square.top).toInt(), square.color))
        for ((x, y) in Lamp.points(Lamp.RULES)) assertTrue("the check reads inside it: $x,$y", 2 * x - Pane.BOARD.left in square.left.toInt() + 2 until square.right.toInt() - 2 && 2 * y - Pane.BOARD.top in square.top.toInt() + 2 until square.bottom.toInt() - 2)
        val under = shapes.dropLast(1).filter { right(it) > square.left && left(it) < square.right && bottom(it) > square.top && top(it) < square.bottom }
        assertEquals("only the dark ground is under it", listOf(PadDrawing.GROUND), under.map { (it as Shape.Box).color })
        assertEquals("no other part has its colour", listOf(square), shapes.filter { color(it) == Lamp.COLOR })
        // the same place as the square of the panel of the rules: `HiddenFrames` finds both with one look
        assertEquals(listOf(Pane.RULES.left, Pane.RULES.top, Pane.RULES.width, Pane.RULES.height), listOf(Pane.BOARD.left, Pane.BOARD.top, Pane.BOARD.width, Pane.BOARD.height))
        assertTrue("if (Lamp.isOn(frame, Lamp.RULES)) throw IOException(" in PaneRig.source("HiddenFrames.kt"))
    }

    // ---- where a tap lands

    @Test
    fun `each place of the window belongs to one part at most - the 30 cells touch each other, the keys above the board do not, and the free place and the square take no tap`() {
        for ((i, area) in PadPlace.keys.withIndex()) {
            assertEquals("the middle of part $i", i, PadPlace.at((area.left + area.right) / 2f, (area.top + area.bottom) / 2f))
            assertTrue("part $i is inside the window", area.left >= 0 && area.top >= 0 && area.right <= Pane.BOARD.width && area.bottom <= Pane.BOARD.height)
            for ((j, other) in PadPlace.keys.withIndex()) if (i < j) assertTrue("$i and $j", area.right <= other.left || other.right <= area.left || area.bottom <= other.top || other.bottom <= area.top)
        }
        for (y in 0 until 900 step 5) for (x in 0 until 1080 step 5) assertEquals("no gap in the board", x / 180 + 6 * (y / 180), PadPlace.at(x + 0.5f, PadPlace.BOARD_TOP + y + 0.5f))
        for (key in PadPlace.types) assertTrue("a type is a large key: ${key.right - key.left} x ${key.bottom - key.top}", key.right - key.left >= 160 && key.bottom - key.top >= 120)
        val free = PadPlace.free
        assertEquals("the free place for the marks of a shape shield (#129): nothing is there", -1, PadPlace.at((free.left + free.right) / 2f, (free.top + free.bottom) / 2f))
        assertEquals("the square", -1, PadPlace.at(Lamp.RULES.x + 12f, Lamp.RULES.y - Pane.BOARD.top + 12f))
        assertEquals("between the board and the bar", -1, PadPlace.at(500f, Pane.BOARD.height - 2f))
        // the parts and the taps have one order
        val pad = full()
        assertEquals(Cell(3, 1), (pad.keys[PadPlace.at(3 * 180 + 90f, PadPlace.BOARD_TOP + 180 + 90f)].tap as BoardTap.Pick).cell)
        assertEquals('h', (pad.keys[PadPlace.at(PadPlace.types[5].left + 5f, 20f)].tap as BoardTap.Type).base)
        val picked = pad(BoardDraft.of(Reading("f1", rows, emptyMap(), emptyList(), emptyMap()), listOf(Cell(0, 0)), emptyList()))
        assertEquals(BoardTap.Hold, picked.keys[PadPlace.at((PadPlace.hold.left + PadPlace.hold.right) / 2f, 200f)].tap)
    }

    /**
     * No rule: the shapes of a pane and of the rings over a path, as JSON lines, for a picture of them over a recorded board. Only when the environment names a file with a reading (`BOARD_SHAPES=FILE`);
     * the shapes replace it.
     */
    @Test
    fun `the shapes for a picture`() {
        val file = File(System.getenv("BOARD_SHAPES") ?: return)
        fun line(on: String, s: Shape) = Json.write(
            when (s) {
                is Shape.Box -> mapOf("on" to on, "box" to listOf(s.left, s.top, s.right, s.bottom).map { "$it" })
                is Shape.Disc -> mapOf("on" to on, "disc" to listOf(s.x, s.y, s.radius).map { "$it" })
                is Shape.Line -> mapOf("on" to on, "line" to listOf(s.x1, s.y1, s.x2, s.y2, s.width).map { "$it" })
                is Shape.Word -> mapOf("on" to on, "word" to s.text, "at" to listOf(s.x, s.y, s.size, s.most).map { "$it" })
            } + ("color" to Integer.toHexString(color(s))),
        )
        val all = Fields.of(Json.parse(file.readText()), "file")
        val reading = Reading.of(all.fields("reading"))
        val last = Reading.of(all.fields("last")).cells
        file.writeText((PadDrawing.pane(pad(BoardDraft.of(reading, all.texts("named").map(Cell::of), last))).map { line("pane", it) } + PadDrawing.rings(last, 0).map { line("path", it) }).joinToString("\n"))
    }

    private fun color(s: Shape) = when (s) { is Shape.Box -> s.color; is Shape.Disc -> s.color; is Shape.Line -> s.color; is Shape.Word -> s.color }
    private fun left(s: Shape) = when (s) { is Shape.Box -> s.left; is Shape.Disc -> s.x - s.radius; is Shape.Line -> minOf(s.x1, s.x2) - s.width / 2; is Shape.Word -> s.x - s.most / 2 }
    private fun right(s: Shape) = when (s) { is Shape.Box -> s.right; is Shape.Disc -> s.x + s.radius; is Shape.Line -> maxOf(s.x1, s.x2) + s.width / 2; is Shape.Word -> s.x + s.most / 2 }
    private fun top(s: Shape) = when (s) { is Shape.Box -> s.top; is Shape.Disc -> s.y - s.radius; is Shape.Line -> minOf(s.y1, s.y2) - s.width / 2; is Shape.Word -> s.y - s.size / 2 }
    private fun bottom(s: Shape) = when (s) { is Shape.Box -> s.bottom; is Shape.Disc -> s.y + s.radius; is Shape.Line -> maxOf(s.y1, s.y2) + s.width / 2; is Shape.Word -> s.y + s.size / 2 }

    private companion object {
        const val WHITE = 0xFFFFFFFF.toInt()
        const val BLACK = 0xFF000000.toInt()
    }
}
