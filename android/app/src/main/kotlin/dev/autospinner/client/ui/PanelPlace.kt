package dev.autospinner.client.ui

/**
 * The heights in the panel of the rules, in pixels of the one screen (work order 173). The window has [Place.RULES_HEIGHT]; the head, the note and the lines of keys share it, and [RulesView] lays them out with these
 * numbers. The owner taps with a finger: a line of keys must stay easy to hit when the list gets a line more.
 *
 * A tap counts in the WHOLE height of a line. The box that is drawn is smaller, so that two keys are not one, but the space between two boxes is no dead place any more. (Before, a line of the 12 had 85 pixels, and a
 * tap counted in the 75 of its box only.)
 */
internal object PanelPlace {
    const val HEAD = 80
    const val NOTE = 56

    /** The space above the first line of each row, and at the lower edge of the panel. */
    const val ROW = 2
    const val EDGE = 6

    /** The part of a key that is not drawn: beside it, and above and below it. */
    const val SIDE = 4
    const val GAP = 3

    /** The height in which a tap on a key counts, in a panel with [lines] lines of keys in [rows] rows: the lines share what is left. */
    fun line(lines: Int, rows: Int, note: Boolean) = (Place.RULES_HEIGHT - EDGE - HEAD - (if (note) NOTE else 0) - rows * ROW) / lines
}
