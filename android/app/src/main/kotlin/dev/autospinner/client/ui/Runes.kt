package dev.autospinner.client.ui

import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.Reading
import dev.autospinner.client.net.SetCell
import dev.autospinner.client.session.BoardTap
import dev.autospinner.client.session.Button
import dev.autospinner.client.session.Phase
import dev.autospinner.client.session.STRATEGY
import dev.autospinner.client.session.Tap
import dev.autospinner.client.session.View

/** One key of the pane "Board". [name]: what the key means now, for its half second (`KeyRest`): another name is another key. [tap] null: grey. [on]: the selected cell has this type, or the box is marked. */
class PadKey(val name: String, val tap: Tap?, val on: Boolean = false)

/** One cell of the pane: the colour that the PC reads ([read]; null: none) and its word for a mark, then the rune of the owner, if there is one: set, or only [proposed]. */
class Sign(val cell: Cell, val read: Char?, val mark: String?, val rune: SetCell?, val proposed: Boolean, val selected: Boolean)

/**
 * The pane "Board" as the overlay draws it (work order 162). [signs]: the 30 cells in the order of the board. [keys]: each part that takes a tap, in the order of [PadPlace.keys]: the 30 cells, the six
 * types, the box "Don't touch", Remove. The place of a key in this list is its number for the half second.
 */
class Pad(val signs: List<Sign>, val keys: List<PadKey>)

/** A rune type: the letter of the protocol, its name, the sign of the game, the colour of its disc and the colour of the sign on it. */
class RuneType(val base: Char, val name: String, val sign: String, val color: Int, val ink: Int)

/** From the [View] of the state machine to the pane "Board" and to the words of the bar about the runes of the owner (work order 162). No Android class. */
object Runes {
    private const val WHITE = 0xFFFFFFFF.toInt()
    private const val BLACK = 0xFF000000.toInt()

    /** In the order of the keys. The signs are those of the game. */
    val TYPES = listOf(
        RuneType('w', "Water", "\u6C34", 0xFF1565C0.toInt(), WHITE), RuneType('f', "Fire", "\u706B", 0xFFC62828.toInt(), WHITE), RuneType('g', "Wood", "\u6728", 0xFF2E7D32.toInt(), WHITE),
        RuneType('l', "Light", "\u5149", 0xFFFFD600.toInt(), BLACK), RuneType('d', "Dark", "\u6697", 0xFF6A1B9A.toInt(), WHITE), RuneType('h', "Heart", "\u5FC3", 0xFFC2185B.toInt(), WHITE),
    )

    fun type(base: Char) = TYPES.first { it.base == base }

    /** The label of the key that opens the pane, in the eighth place of the bar while "Enemy read" is not there. */
    const val BOARD = "Board"
    const val HOLD = "Don't touch"
    const val REMOVE = "Remove"

    /** The key Board: only in a session whose service takes the runes of the owner, and alive only when the state machine takes its tap ([View.takes]). */
    fun key(v: View): Key? = if (v.board == null) null else Key(BOARD, BoardTap.Open.takeIf { v.phase != Phase.MOVING && v.takes(it.button) })

    /** The keys of the bar while the pane is open, in the places of the panel of the rules: Use, Clear, Back. No key is in the place of Plan, Auto, Next wave, Strategy or Board. */
    fun keys(v: View): List<Key> {
        val draft = v.pane
        fun key(label: String, tap: Tap?) = Key(label, tap?.takeIf { v.takes(it.button) })
        return listOf(
            Key("", null), key(Presenter.USE, draft?.let { BoardTap.Use(it.cells) }), key(Presenter.CLEAR, Tap.Clear.takeIf { draft?.cells?.isNotEmpty() == true }), Key("", null), Key("", null),
            key(Presenter.BACK, Tap.Back),
        )
    }

    /** The pane, in BOARD only and never on a folded bar. */
    fun pad(v: View): Pad? {
        val draft = v.pane?.takeIf { v.phase == Phase.BOARD && !v.folded } ?: return null
        val at = draft.selected
        val rune = at?.let(draft::on)
        val held = rune?.touch == false
        fun key(name: String, tap: BoardTap, on: Boolean = false) = PadKey(name, tap.takeIf(draft::takes), on)
        return Pad(
            Reading.CELLS.map { Sign(it, draft.reading.base(it), draft.reading.marks[it], draft.on(it), it in draft.proposed, it == at) },
            Reading.CELLS.map { key(name(it), BoardTap.Pick(it)) } +
                // The name of a type has the number of the taps that moved the selection: after such a tap the six keys mean another cell, and each of them waits its half second again. So a double
                // tap on a type never sets a second rune. The box waits when its mark changes.
                TYPES.map { key("${it.name} ${draft.moved}", BoardTap.Type(it.base), rune?.base == it.base) } + key("$HOLD $held", BoardTap.Hold, held) + key(REMOVE, BoardTap.Remove),
        )
    }

    private fun name(cell: Cell) = "${cell.column},${cell.row}"

    // ---- the words of the bar

    /** The first words of the line about the runes that a plan counts. */
    const val YOURS = "Your runes: "
    const val TO_SET = "Tap Board to set it."
    const val TO_SET_BEHIND = "Tap $STRATEGY, then Board, to set it."

    /**
     * The runes of the owner that the PLAN counts, for the first words of the status line: "Your runes: 3,1 Heart; 0,4 Water (not touched)". Longer than [room]: how many they are, and how many of
     * them are not touched; else only how many, in the shortest words ("Runes: 2") when the front of the line, another kind of first live use and the combos leave no more. The board has a ring on each of
     * them in every case.
     */
    fun line(runes: List<SetCell>, room: Int): String {
        val held = runes.count { !it.touch }
        val all = runes.joinToString("; ") { "${name(it.cell)} ${type(it.base).name}${if (it.touch) "" else " (not touched)"}" }
        val some = "${runes.size}" + if (held > 0) ", $held not touched" else ""
        return listOf(YOURS + all, YOURS + some, "$YOURS${runes.size}").firstOrNull { it.length <= room } ?: "Runes: ${runes.size}"
    }

    /**
     * The [text] of the bar with this line in front, in READY with runes of the owner only. The line takes only the room that is left beside the text up to the combos of the plan: "First live use", the
     * path and the combos are never cut away for it (review 153, M1). [most]: the longest text.
     */
    fun first(v: View, text: String, most: Int): String {
        val plan = v.plan?.takeIf { v.path != null && it.runes.isNotEmpty() } ?: return text
        val least = text.indexOf(plan.brief).let { if (it < 0) text.length else it + plan.brief.length }
        val mark = if (text.length > least) 1 else 0 // what stands behind the combos can be cut, and the mark of a cut takes one place
        return "${line(plan.runes, most - least - mark - 2)}. $text"
    }

    /**
     * Behind the text of a refusal that names cells: the key with which the owner says what the rune is. Only where that key is alive, and only where his word about a rune can help: a text of [OTHER]
     * asks for something else, and for a rune that he set to "Don't touch" already there is nothing more to say (`owner_cell_mark` for a mark that the PC does not play at all). While the eighth place has
     * "Enemy read" the key is one tap further, beside the panel of the rules.
     */
    fun hint(v: View): String = when {
        v.phase != Phase.IDLE || v.cells.isEmpty() || v.code in OTHER || !v.takes(Button.BOARD) -> ""
        v.board!!.reading!!.cells.filter { !it.touch }.map { it.cell }.containsAll(v.cells) -> ""
        v.said?.contains(BY_HAND) == true -> "" // the PC says that no word about this rune helps (review 161B, N1: a frozen rune, for example, also before he taps Don't touch)
        v.read == null -> " $TO_SET"
        v.takes(Button.RULES) -> " $TO_SET_BEHIND"
        else -> ""
    }

    /** The refusals with cells that no word about a rune opens: a decision about the shield, a shape, a skill that waits, locked runes, no path, another board, the green grid (PROTOCOL-NOTES-BOARD, the last rows of section 4). */
    private val OTHER = setOf("shield_decision", "shape_outline", "selection_prompt", "selection_prompt_maybe", "locked_runes_cleared", "no_plan", "board_changed", "same_move", "grid_with_mark")

    /** The end of a text of the PC for which the pane has no answer. "Tap Don't touch, or play this turn by hand." is no such text. */
    private const val BY_HAND = "Play this turn by hand."
}
