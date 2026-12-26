package dev.autospinner.client.net

/**
 * One rune that the owner set on a picture (work order 162; PROTOCOL-NOTES-BOARD, section 3): his word about its colour. [base] is one of [Reading.TYPES]. Not [touch]: the box "Don't touch".
 * The path then never starts on this cell, never passes it and never ends on it; the rune can still clear in a group.
 */
data class SetCell(val cell: Cell, val base: Char, val touch: Boolean)

/**
 * How the PC reads the 30 runes of one planning picture: the field `reading` of an answer of `plan` (section 2 of the notes). The app draws it and decides nothing from it.
 * - [frame]: the ID of that picture. Only the next `plan` with set cells names it.
 * - [rows]: five rows of six letters, a letter of [TYPES] or [UNREAD]: what the PC reads by itself. The set cells never change it.
 * - [marks]: the cells with something that is no plain rune, each with one short word for the screen ([UNNAMED]: the PC cannot name it). A cell can have a colour and a mark.
 * - [cells]: the runes that the owner set, as THIS answer counted them.
 * - [known]: what the PC remembers from earlier words of the owner, for cells without a colour of its own. Proposals: they change no plan.
 */
class Reading(val frame: String, val rows: List<String>, val marks: Map<Cell, String>, val cells: List<SetCell>, val known: Map<Cell, Char>) {
    /** The colour that the PC reads on [cell], or null: none. */
    fun base(cell: Cell): Char? = rows[cell.row][cell.column].takeIf { it != UNREAD }

    /** True when the PC cannot say what is on [cell]: it reads no colour there, or it sees a mark that it cannot name. The pane shows a `?` on such a cell. */
    fun asks(cell: Cell) = base(cell) == null || marks[cell] == UNNAMED

    /**
     * True when [other] can be a picture of the same board: no cell has one colour here and another one there. A cell that one of the two pictures cannot read says nothing.
     * A move of the hand changes the board, and the app sees no such move: this is its one sign.
     */
    fun sameBoard(other: Reading) = CELLS.all { cell -> base(cell).let { a -> other.base(cell).let { b -> a == null || b == null || a == b } } }

    companion object {
        /** The letters of the protocol: Water, Fire, Wood, Light, Dark, Heart. */
        const val TYPES = "wfgldh"
        const val UNREAD = '?'

        /** The word of a mark that the PC cannot name. */
        const val UNNAMED = "?"

        /** The longest word of a mark (section 2 of the notes). A longer one is cut: it is for the eyes only. */
        const val MOST_MARK = 12
        private const val COLUMNS = 6
        private const val ROWS = 5

        /** The 30 cells in the order of the board: row by row, from the left. */
        val CELLS: List<Cell> = List(ROWS * COLUMNS) { Cell(it % COLUMNS, it / COLUMNS) }

        /** The object `reading`. Everything that is not as the notes say is [Broken]: the app and the service do not agree about the board then. */
        fun of(a: Fields): Reading {
            val rows = a.texts("rows")
            if (rows.size != ROWS || rows.any { row -> row.length != COLUMNS || row.any { it != UNREAD && it !in TYPES } }) throw Broken("`rows` is no board of 30 cells")
            val marks = LinkedHashMap<Cell, String>()
            for ((name, word) in a.fields("marks").all()) marks[Cell.of(name)] = Answers.word(word, MOST_MARK).ifEmpty { UNNAMED }
            val cells = a.list("cells").map { Fields.of(it, "cells").let { c -> SetCell(Cell.of(c.text("cell")), type(c), c.flag("touch")) } }
            val known = a.list("known").map { Fields.of(it, "known").let { c -> Cell.of(c.text("cell")) to type(c) } }
            if (cells.map { it.cell }.toSet().size != cells.size || known.map { it.first }.toSet().size != known.size) throw Broken("a cell comes twice in the reading")
            val reading = Reading(a.text("frame").ifBlank { throw Broken("the reading names no picture") }, rows, marks, cells, emptyMap())
            // A proposal is for a cell without a colour of the PC. For another cell the PC contradicts itself: that one is not proposed.
            return Reading(reading.frame, rows, marks, cells, known.toMap().filterKeys { reading.base(it) == null })
        }

        private fun type(c: Fields): Char = c.text("base").singleOrNull()?.takeIf { it in TYPES } ?: throw Broken("`base` is no rune type")

        /** The field `cells` of a request: the WHOLE set, in the order of the board. */
        fun wire(cells: List<SetCell>): List<Map<String, Any?>> = cells.sortedBy { CELLS.indexOf(it.cell) }.map { mapOf("cell" to "${it.cell.column},${it.cell.row}", "base" to it.base.toString(), "touch" to it.touch) }
    }
}
