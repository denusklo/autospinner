package dev.autospinner.client.ui

/**
 * One text of the rows of the panel, as it is drawn (review 178, L5). [at]: its place, from the left edge of the window and from the top of the whole list ([PanelLines]). The view takes the largest letters from [high]
 * down to [low] pixels with which the text has room in [lines] lines. [ink]: its colour. [ground]: the colour of its box; null: a title or a part, which has none.
 */
data class Face(val text: String, val at: Area, val lines: Int, val low: Int, val high: Int, val ink: Int, val ground: Int? = null, val bold: Boolean = false)

/**
 * What the rows of the panel show, as plain values: so a JVM test sees the label and the colour at the place of each key, and the title of each row. [RulesView] makes one view of each [Face] and decides nothing.
 */
object PanelDrawing {
    /** The smallest letters of the head, of a title and of a key, and the letters of a part, in pixels. */
    const val SMALLEST = 20
    private const val PART = 22

    /** The height of a part below the title of its row. */
    private const val PART_HEIGHT = 27
    private const val WHITE = 0xFFFFFFFF.toInt()
    private const val BLACK = 0xFF000000.toInt()

    /** The colour of a mark: on its key, on the switch "no Go", and of its words in the head. */
    const val MARK = 0xFFFFD54F.toInt()

    /** A value that takes a tap has the blue of a key of the bar; one that cannot go with a marked value is grey. */
    const val KEY = 0xFF1565C0.toInt()
    const val DEAD = 0xFF2A2F36.toInt()
    const val DEAD_INK = 0xFF888888.toInt()

    /** Each text, in the order of the rows: the title in the first line of its row, the word of a part ("at least") below it, and the keys of the line. A later line of the same row has only its part. */
    fun faces(panel: Panel): List<Face> {
        val places = PanelLines(panel)
        val right = PanelPlace.LEFT + PanelPlace.TITLE
        val out = ArrayList<Face>()
        var line = 0
        var number = 0
        for (row in panel.rows) for ((n, keys) in row.lines.withIndex()) {
            val y = places.tops[line++]
            val end = y + PanelPlace.LINE
            val foot = if (n > 0) y else if (keys.part == null) end else end - PART_HEIGHT // of the title: room for three lines of the smallest letters, or for two and a part
            if (n == 0) out += Face(row.title, Area(PanelPlace.LEFT, y, right, foot), if (keys.part == null) 3 else 2, SMALLEST, 30, WHITE)
            if (keys.part != null) out += Face(keys.part, Area(PanelPlace.LEFT, foot, right, end), 1, PART, PART, WHITE)
            for (key in keys.keys) out += key(key, places.keys[number++])
        }
        return out
    }

    /** Marked: bright, with dark bold text. */
    private fun key(key: PanelKey, at: Area) =
        Face(key.label, at, 2, SMALLEST, 34, if (key.tap == null) DEAD_INK else if (key.on) BLACK else WHITE, if (key.on) MARK else if (key.tap == null) DEAD else KEY, key.on)
}
