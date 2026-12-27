package dev.autospinner.client.net

/** What clears of one rune type in one part of a move. [base] is a letter of [Reading.TYPES]; [groups] has the number of runes of each group, in the order of the batches. */
class Cleared(val base: Char, val groups: List<Int>)

/**
 * What the path of a plan clears (work order 172, issue #165): the groups of the [first] batch, and those of all [later] batches together, as the PC counts them (bridge/PROTOCOL.md, `clears`). The runes
 * that fall from above are not in it. It is a text for the eyes: the app draws it (`ui/ResultLine.kt`) and decides nothing from it.
 */
class Clears(val first: List<Cleared>, val later: List<Cleared>) {
    companion object {
        private const val CELLS = 30

        /**
         * The field `clears` of a plan answer. Null, and the app shows no line: the answer has no such field (an older service, or a plan that the PC could not count a second time), the field is not as the protocol
         * says, or it has another number of groups than the plan has combos ([firstCombos], [combos]): the line must never say another thing than the bar. A fault here never costs a plan.
         * Under the green grid only the first batch clears: [later] is empty then, although [combos] counts later batches.
         */
        fun of(a: Fields, firstCombos: Int, combos: Int): Clears? = try {
            a.fieldsOrNull("clears")?.let { c -> Clears(part(c, "first"), part(c, "later")) }?.takeIf { said ->
                val later = count(said.later)
                count(said.first) == firstCombos && (later == 0 || later == combos - firstCombos) && (said.first + said.later).sumOf { it.groups.sum() } <= CELLS
            }
        } catch (_: Broken) {
            null
        }

        private fun count(part: List<Cleared>) = part.sumOf { it.groups.size }

        private fun part(c: Fields, name: String): List<Cleared> {
            val part = c.list(name).map { Fields.of(it, name) }.map { one ->
                val groups = one.list("groups").map { (it as? Long)?.takeIf { runes -> runes in 2..CELLS }?.toInt() ?: throw Broken("a group has no number of runes") }
                Cleared(one.text("base").singleOrNull()?.takeIf { it in Reading.TYPES } ?: throw Broken("`base` is no rune type"), groups.ifEmpty { throw Broken("a rune type without a group") })
            }
            if (part.map { it.base }.toSet().size != part.size) throw Broken("a rune type comes twice")
            return part
        }
    }
}
