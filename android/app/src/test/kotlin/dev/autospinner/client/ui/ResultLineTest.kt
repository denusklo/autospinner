package dev.autospinner.client.ui

import dev.autospinner.client.net.Cleared
import dev.autospinner.client.net.Clears
import dev.autospinner.client.net.Json
import dev.autospinner.client.net.Reading
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.math.pow

/** Work order 172, issue #165: what the line at the top of the screen says, that it fits in its window with each board, and that it can be read. Plain numbers: [ShapePen] only puts them on the canvas. */
class ResultLineTest {
    private fun part(text: String) = text.split(' ').filter { it.isNotEmpty() }.map { Cleared(it[0], it.drop(1).split('+').map(String::toInt)) }
    private fun clears(first: String, later: String) = Clears(part(first), part(later))
    private val example = clears("g4 f3", "d3 h2+5")

    /** 6 types with 5 groups of 2: more than a board of 30 runes can have in one batch (15 groups), so no real line is longer than a line of one of these parts. */
    private val most = listOf("w2+2+2 f2+2+2 g2+2+2 l2+2 d2+2 h2+2", "w2+2+2+2+2+2+2+2+2+2 f2 g2 l2 d2 h2", "w10 f10 g4 l2 d2 h2", "w3+3 f3+3 g3+3 l3+3 d3 h3")

    private fun words(c: Clears) = ResultLine.shapes(c).filterIsInstance<Shape.Word>()

    @Test
    fun `the words of the owner - one line when it fits, else one line for each part, never more than two`() {
        assertEquals("首消: 木4 火3 | 之後: 暗3 心2+5", ResultLine.text(example))
        assertEquals("what is drawn is this text, from the left to the right", listOf("首消:", "木", "4", "火", "3", "|", "之後:", "暗", "3", "心", "2+5"), words(example).sortedBy { it.x }.map { it.text })
        assertEquals("one line", 1, words(example).map { it.y }.toSet().size)
        assertEquals("at the full size", setOf(ResultLine.SIZE), words(example).filter { it.text !in Runes.TYPES.map { t -> t.sign } }.map { it.size }.toSet())
        val long = clears("w3+3 f3 g4 h3+3", "l3 d3+3")
        val lines = words(long).groupBy { it.y }.toSortedMap().values.map { line -> line.sortedBy { it.x }.joinToString(" ") { it.text } }
        assertEquals(listOf("首消: 水 3+3 火 3 木 4 心 3+3", "之後: 光 3 暗 3+3"), lines)
        assertEquals("nothing clears later", listOf("首消:", "木", "4", "|", "之後:", "–"), words(clears("g4", "")).map { it.text })
        for (first in most) for (later in most + "") assertTrue(words(clears(first, later)).map { it.y }.toSet().size <= 2)
    }

    /** The runes that a board of 30 can clear in its longest way. */
    @Test
    fun `each line fits in its window, nothing lies over another thing, and the letters are never smaller than 30 pixels`() {
        var least = ResultLine.SIZE
        for (first in most + listOf("", "g4", "g4 f3", "w3+3 f3 g4 h3+3")) for (later in most + listOf("", "d3", "d3 h2+5")) {
            val shapes = ResultLine.shapes(clears(first, later))
            val name = "$first | $later"
            for (s in shapes) assertTrue("$name: ${s.javaClass.simpleName} ${box(s).toList()}", box(s).let { (l, t, r, b) -> l >= 0 && t >= 0 && r <= ResultPlace.WIDTH && b <= ResultPlace.HEIGHT })
            // the ground is under everything, and it is only as large as the text needs
            val ground = shapes.first() as Shape.Box
            assertEquals(ResultLine.GROUND, ground.color)
            for (s in shapes.drop(1)) assertTrue("$name: on the ground", box(s).let { (l, t, r, b) -> l >= ground.left && t >= ground.top && r <= ground.right && b <= ground.bottom })
            assertTrue(name, ground.right <= shapes.drop(1).maxOf { box(it)[2] } + 16.5f)
            // the words, the discs (the largest of the three is the edge) and the square do not touch each other
            val parts = shapes.filter { it is Shape.Word && it.text !in signs || it is Shape.Disc && it.color == WHITE } + shapes.last()
            for ((i, a) in parts.withIndex()) for (b in parts.drop(i + 1)) assertTrue("$name: ${text(a)} and ${text(b)}", apart(box(a), box(b)))
            least = minOf(least, shapes.filterIsInstance<Shape.Word>().filter { it.text !in signs }.minOf { it.size })
        }
        assertTrue("$least", least >= ResultLine.SMALLEST)
    }

    @Test
    fun `each sign can be read - on its disc, and the white and the yellow words on the ground of the line`() {
        for (type in Runes.TYPES) assertTrue(type.name, contrast(type.color, type.ink) >= 4.5)
        for (word in words(example).filter { it.text !in signs }) assertTrue("${word.text}: ${contrast(word.color, ResultLine.GROUND)}", contrast(word.color, ResultLine.GROUND) >= 10)
        assertEquals("the ground covers the game", 0xFF, ResultLine.GROUND ushr 24)
        val sign = words(example).single { it.text == "木" }
        assertEquals("the signs are those of the pane `Board`", listOf(Runes.type('g').ink, Runes.type('g').color), listOf(sign.color, ResultLine.shapes(example).filterIsInstance<Shape.Disc>().last { it.x == sign.x }.color))
    }

    @Test
    fun `the window is in the ornament at the top of the battle screen - above each key and number of the game, at no other window, and it takes no touch`() {
        val pane = Pane.RESULT
        assertEquals(listOf(60, 16, 960, 148), listOf(pane.left, pane.top, pane.width, pane.height))
        assertTrue("it lets each touch through, and asks for none", !pane.touch && !pane.watch)
        assertTrue("the ornament ends at row 199: 36 rows are free below the window", pane.top + pane.height + 36 <= 200)
        assertTrue("both sides are free: round corners", pane.left == 60 && pane.left + pane.width == Place.WIDTH - 60)
        for (other in Pane.entries - pane - Pane.HANDLE) assertTrue("$other", pane.top + pane.height < other.top || other.left >= Place.WIDTH || other.width == 0)
        // the handle has a part of this place. The two are never there together: `Panes`, `ResultPaneTest`
        assertTrue(Handle.TOP + Handle.HEIGHT > pane.top)
        // no pixel of it is near the board that the helper touches, so the mark of Android for the touch is `partly covered` (0x2) and never `covered` (0x1)
        assertTrue(Place.BOARD_TOP - (pane.top + pane.height) > 1000)
    }

    @Test
    fun `the square that the check of a picture looks for comes last, whole and in its colour, at the place of the check`() {
        for (c in listOf(example, clears("w3+3 f3 g4 h3+3", "l3 d3+3"), clears("", ""))) {
            val shapes = ResultLine.shapes(c)
            val square = shapes.last() as Shape.Box
            assertEquals(listOf(Lamp.RESULT.x, Lamp.RESULT.y, Lamp.SIZE, Lamp.SIZE, Lamp.COLOR), listOf(square.left.toInt() + Pane.RESULT.left, square.top.toInt() + Pane.RESULT.top, (square.right - square.left).toInt(), (square.bottom - square.top).toInt(), square.color))
            assertEquals("no other part has its colour", 1, shapes.count { color(it) == Lamp.COLOR })
            for ((x, y) in Lamp.points(Lamp.RESULT)) assertTrue("the check reads inside it: $x,$y", 2 * x - Pane.RESULT.left in square.left.toInt() + 2 until square.right.toInt() - 2 && 2 * y - Pane.RESULT.top in square.top.toInt() + 2 until square.bottom.toInt() - 2)
        }
    }

    /** No rule: the shapes of lines as JSON, for a picture of them over a recorded screen. Only when the environment names a file with one line for each picture (`g4 f3|d3 h2+5`; `RESULT_SHAPES=FILE`). */
    @Test
    fun `the shapes for a picture`() {
        val file = File(System.getenv("RESULT_SHAPES") ?: return)
        file.writeText(file.readLines().filter { it.isNotBlank() }.joinToString("\n") { line ->
            val (first, later) = line.split('|')
            Json.write(mapOf("text" to ResultLine.text(clears(first, later)), "shapes" to ResultLine.shapes(clears(first, later)).map { s ->
                when (s) {
                    is Shape.Box -> mapOf("box" to listOf(s.left, s.top, s.right, s.bottom).map { "$it" })
                    is Shape.Disc -> mapOf("disc" to listOf(s.x, s.y, s.radius).map { "$it" })
                    is Shape.Line -> mapOf("line" to listOf(s.x1, s.y1, s.x2, s.y2, s.width).map { "$it" })
                    is Shape.Word -> mapOf("word" to s.text, "at" to listOf(s.x, s.y, s.size, s.most).map { "$it" })
                } + ("color" to Integer.toHexString(color(s)))
            }))
        })
    }

    private val signs = Runes.TYPES.map { it.sign }.also { assertEquals(Reading.TYPES.length, it.size) }
    private fun text(s: Shape) = (s as? Shape.Word)?.text ?: s.javaClass.simpleName
    private fun color(s: Shape) = when (s) { is Shape.Box -> s.color; is Shape.Disc -> s.color; is Shape.Line -> s.color; is Shape.Word -> s.color }
    private fun box(s: Shape) = when (s) {
        is Shape.Box -> floatArrayOf(s.left, s.top, s.right, s.bottom)
        is Shape.Disc -> floatArrayOf(s.x - s.radius, s.y - s.radius, s.x + s.radius, s.y + s.radius)
        is Shape.Line -> floatArrayOf(minOf(s.x1, s.x2), minOf(s.y1, s.y2), maxOf(s.x1, s.x2), maxOf(s.y1, s.y2))
        is Shape.Word -> floatArrayOf(s.x - s.most / 2, s.y - s.size / 2, s.x + s.most / 2, s.y + s.size / 2)
    }

    private fun apart(a: FloatArray, b: FloatArray) = a[2] <= b[0] + 0.01f || b[2] <= a[0] + 0.01f || a[3] <= b[1] + 0.01f || b[3] <= a[1] + 0.01f

    private fun light(color: Int): Double {
        fun part(shift: Int) = ((color shr shift and 255) / 255.0).let { if (it <= 0.03928) it / 12.92 else ((it + 0.055) / 1.055).pow(2.4) }
        return 0.2126 * part(16) + 0.7152 * part(8) + 0.0722 * part(0)
    }

    /** The contrast of two colours, 1 to 21 (WCAG 2.1): 4.5 is the limit for a small text. */
    private fun contrast(a: Int, b: Int) = listOf(light(a), light(b)).sorted().let { (low, high) -> (high + 0.05) / (low + 0.05) }

    private companion object {
        const val WHITE = 0xFFFFFFFF.toInt()
    }
}
