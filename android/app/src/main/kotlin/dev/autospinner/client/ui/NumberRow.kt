package dev.autospinner.client.ui

import dev.autospinner.client.net.Count
import dev.autospinner.client.net.Draft
import dev.autospinner.client.net.Entry
import dev.autospinner.client.session.Tap

/**
 * The keys of a row with a number (work order 173, issue #167): less, the number, more, and then the choices of the row ("1 turn"). There is no keyboard: it would cover the game.
 *
 * The number is the key of the row. Without a mark it counts nothing, as each value of the panel. A tap on it marks the row or takes the mark away, and the number stays there. Less and more change the number by one and
 * mark the row: a number that he sets and forgets to mark would be a path for the wrong board. A choice behind the number marks the row too.
 *
 * Quick taps: the names of less and more do not change, so each of them takes the next tap at once (`KeyRest`). The number and the choices wait their half second after each change, as each value does.
 */
object NumberRow {
    const val LESS = "\u2212"
    const val MORE = "+"

    fun line(entry: Entry, count: Count, draft: Draft): PanelLine {
        val number = draft.numbers.getValue(entry.id)
        fun step(label: String, to: Int) = PanelKey(label, Tap.Count(entry.id, to).takeIf { draft.count(entry.id, to) != null }, on = false)
        fun mark(label: String, value: String) = PanelKey(label, Tap.Mark(entry.id, value).takeIf { draft.takes(entry.id, value) }, draft.marked(entry.id, value))
        return PanelLine(null, listOf(step(LESS, number - 1), mark("$number", count.value(number)), step(MORE, number + 1)) + entry.choices.map { mark(it.label, it.value) })
    }
}
