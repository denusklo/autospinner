package dev.autospinner.client.session

import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.Fault
import dev.autospinner.client.net.Reading
import dev.autospinner.client.net.SetCell

/**
 * The taps of the pane "Board" (work order 162; PROTOCOL-NOTES-BOARD, section 9). [Open] is the key of the bar; each other one counts only while the pane is on the screen ([Phase.BOARD]) and only
 * for what the pane shows ([BoardDraft.takes]). The pane also takes [Tap.Clear] (each mark away) and [Tap.Back] (leave it, nothing was sent), as the panel of the rules does.
 */
sealed class BoardTap(button: Button) : Tap(button) {
    /** Opens the pane. It counts at rest with a known wave (IDLE, READY) and in the panel of the rules, and only while the app has a reading of this wave. Nothing is sent. */
    object Open : BoardTap(Button.BOARD)

    /** Selects this cell. */
    class Pick(val cell: Cell) : BoardTap(Button.CELL)

    /** Sets the selected cell to this rune type; the selection then goes to the next cell with a `?`. */
    class Type(val base: Char) : BoardTap(Button.TYPE)

    /** The box "Don't touch" for the selected cell: a second tap takes it away. */
    object Hold : BoardTap(Button.HOLD)

    /** Takes the mark of the selected cell away: what the PC reads there counts again. */
    object Remove : BoardTap(Button.REMOVE)

    /**
     * Sends the runes and plans at once: the ONE way to a `plan` with set cells but Re-plan, which says the set of the plan on the screen again. [cells] is the set that the pane showed with the key;
     * a tap for another set than the one of now is dropped.
     */
    class Use(val cells: List<SetCell>) : BoardTap(Button.USE_RUNES)
}

/**
 * What the pane shows: the signs of the PC ([reading]), and over them the runes of the owner. It never changes: each tap makes a new one. Nothing of it counts before [BoardTap.Use].
 * - [set]: the cells that the owner set: by a tap in this opening, or with the last Use, when the answer that brought [reading] counted them.
 * - [proposed]: runes that he did not say for THIS picture: his set of the last picture of the same board, and what the PC remembers ([Reading.known]). The pane draws them with a dashed frame.
 *   They count only after Use, as a set cell. A tap on a type, on the box or on Remove settles the one of its cell.
 * - [selected]: the cell of the next type. [moved]: how often a tap on a type has moved the selection to another cell: the keys of the types then wait half a second, so that a double tap does not
 *   set a second rune.
 */
class BoardDraft private constructor(val reading: Reading, val selected: Cell?, val set: Map<Cell, SetCell>, val proposed: Map<Cell, SetCell>, val moved: Int) {
    /** The rune of the owner on this cell, set or proposed; null: what the PC reads counts. */
    fun on(cell: Cell): SetCell? = set[cell] ?: proposed[cell]

    /** The WHOLE set that Use sends, in the order of the board. */
    val cells: List<SetCell> get() = Reading.CELLS.mapNotNull(::on)

    /** A `?` that nobody has answered. */
    private fun open(cell: Cell) = reading.asks(cell) && on(cell) == null

    /** True when this tap counts now. [Turns.tap] drops each other one. */
    fun takes(tap: BoardTap): Boolean = when (tap) {
        BoardTap.Open -> false
        is BoardTap.Pick -> tap.cell in Reading.CELLS
        is BoardTap.Type -> selected != null && tap.base in Reading.TYPES
        BoardTap.Hold -> selected != null && colour(selected) != null
        BoardTap.Remove -> selected != null && on(selected) != null
        is BoardTap.Use -> tap.cells == cells
    }

    /** After a tap that [takes] permits. Open and Use change no mark. */
    fun after(tap: BoardTap): BoardDraft = if (!takes(tap)) this else when (tap) {
        BoardTap.Open, is BoardTap.Use -> this
        is BoardTap.Pick -> with(tap.cell)
        is BoardTap.Type -> put(SetCell(selected!!, tap.base, on(selected)?.touch ?: true)).let { next -> next.nextOpen(selected)?.let { next.with(it, moved + 1) } ?: next }
        BoardTap.Hold -> put((on(selected!!) ?: SetCell(selected, colour(selected)!!, true)).let { it.copy(touch = !it.touch) })
        BoardTap.Remove -> BoardDraft(reading, selected, set - selected!!, proposed - selected, moved)
    }

    /** No mark, also no proposal: Use then plans with what the PC reads. */
    fun cleared() = BoardDraft(reading, selected, emptyMap(), emptyMap(), moved)

    /** The colour that counts on [cell]: the one of the owner, else the one of the PC. Null: nobody has one, so "Don't touch" has nothing to say with it (the protocol wants a type with it). */
    private fun colour(cell: Cell): Char? = on(cell)?.base ?: reading.base(cell)

    private fun with(cell: Cell, moved: Int = this.moved) = BoardDraft(reading, cell, set, proposed, moved)

    private fun put(rune: SetCell) = BoardDraft(reading, selected, set + (rune.cell to rune), proposed - rune.cell, moved)

    /** The next `?` behind [from] in the order of the board, and from the first cell on again. Null: none is left. */
    private fun nextOpen(from: Cell): Cell? = Reading.CELLS.indexOf(from).let { at -> (Reading.CELLS.drop(at + 1) + Reading.CELLS.take(at)).firstOrNull(::open) }

    companion object {
        /**
         * The pane when it opens. [named]: the cells of the refusal that is on the bar: the first one is selected, else the first `?`. [last]: the last set of the owner on this board.
         * Only what the answer of the PC counted ([Reading.cells]) AND the owner said is a set cell; each other rune is a proposal.
         */
        fun of(reading: Reading, named: List<Cell>, last: List<SetCell>): BoardDraft {
            val set = last.filter { it in reading.cells }.associateBy { it.cell }
            val old = last.filter { it.cell !in set }.associateBy { it.cell }
            val known = reading.known.filterKeys { it !in set && it !in old }.mapValues { (cell, base) -> SetCell(cell, base, true) }
            val draft = BoardDraft(reading, null, set, old + known, 0)
            return draft.with(named.firstOrNull() ?: Reading.CELLS.firstOrNull(draft::open) ?: Reading.CELLS.firstOrNull(reading::asks) ?: return draft)
        }
    }
}

/** The board in a [View] of a session whose service has the feature: [reading] is the last one of this wave (null: none, and the key Board is dead), [draft] is the pane, in [Phase.BOARD] only. */
class BoardNow(val reading: Reading?, val draft: BoardDraft?)

/**
 * What the state machine keeps about the board of this wave. The worker thread only.
 *
 * The life of the reading: each answer of `plan` replaces it (an answer without one leaves none; `busy` is none), and a move, another wave, a wave that nobody knows and a new session take it away.
 * The last set of the owner lives as a proposal as long as the board is the one on which he made it: it ends with a move of the app, with the wave, and also when a new picture shows another board
 * ([another]): then a hand has played, and the app sees no such move.
 */
internal class BoardMemory {
    /** The service has the feature `board`. */
    var on = false
        private set
    var reading: Reading? = null
        private set
    var draft: BoardDraft? = null
        private set
    private var named = emptyList<Cell>()
    private var last = emptyList<SetCell>()
    private var made: Reading? = null // the picture on which the owner made [last]

    /** A new session, or another answer about the feature: nothing is known. */
    fun begin(on: Boolean) {
        this.on = on
        forget()
    }

    /** A move, another wave, or nobody knows the wave: the board is another one. */
    fun forget() {
        reading = null
        draft = null
        named = emptyList()
        last = emptyList()
        made = null
    }

    /** An answer of `plan` came: a plan, a refusal, or the wish for more pictures (which has no reading). */
    fun answered(next: Reading?) {
        reading = next
        named = emptyList()
        if (next != null && another(next)) {
            last = emptyList()
            made = null
        }
    }

    /**
     * True when [next] shows another board than the picture on which the owner made his set: one cell has another colour now ([Reading.sameBoard]), or the PC reads on a cell that he set, and that it
     * could not read then, another colour than he said (review 162, L3): the hand has moved just the rune that nobody could read. A cell that the PC did read then says nothing here: there his word
     * corrects the PC, and the PC reads the same as before.
     */
    private fun another(next: Reading): Boolean {
        val before = made ?: return false
        return !before.sameBoard(next) || last.any { rune -> before.base(rune.cell) == null && next.base(rune.cell).let { it != null && it != rune.base } }
    }

    /**
     * The bar rests with a refusal. When it names cells, the pane opens at the first of them. When a live picture showed another board than the planning picture, the reading of that picture is no
     * reading of this board any more: the next plan brings one, and it decides about the last set too ([answered]).
     */
    fun refused(why: Fault) {
        if (why.code == "board_changed") reading = null
        if (why.cells.isNotEmpty()) named = why.cells
    }

    fun open(): BoardDraft = BoardDraft.of(reading!!, named, last).also { draft = it }

    fun change(next: BoardDraft) {
        draft = next
    }

    fun close() {
        draft = null
    }

    /** Use: the set of the pane is the word of the owner for its picture from now on. Returns the pane that was sent. */
    fun use(): BoardDraft = draft!!.also {
        last = it.cells
        made = it.reading
        draft = null
    }

    val now: BoardNow? get() = if (on) BoardNow(reading, draft) else null
}
