package dev.autospinner.client.test

import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.TouchEvent
import java.util.Collections

/**
 * The only two touch lists of the test screen. They are constants of the APK: no list comes from the PC, from a file or from the user.
 *
 * Each list is an L on the board rectangle that the root helper accepts (`RootHelper.BOARD`): to the right first, then down. Each pause is [PAUSE_MS], the pause of the tools (profile fast-hold).
 * The finger moves [STEP_PX] with the first MOVE and with each later one: it never rests at the start, so on another screen the list is a slow swipe and never a long press.
 * It rests [HOLD] moves at the end, and the UP has the time of the last MOVE, as in the lists of the tools.
 */
enum class Lists(val label: String, from: Cell, corner: Cell, to: Cell) {
    /** Two cells, about 1 s. */
    SHORT("Short L", Cell(2, 2), Cell(3, 2), Cell(3, 3)),

    /** Along the top row and down the right column, about 4.4 s: for the times, and for the force stop in the middle. */
    LONG("Long L", Cell(0, 0), Cell(5, 0), Cell(5, 4));

    /** Not changeable. */
    val events: List<TouchEvent> = Collections.unmodifiableList(l(from, corner, to))

    /** The time of the UP in the list. */
    val ms get() = events.last().ms

    companion object {
        const val PAUSE_MS = 8
        const val STEP_PX = 3
        const val HOLD = 6
    }
}

private fun l(from: Cell, corner: Cell, to: Cell): List<TouchEvent> {
    require(from.y == corner.y && corner.x == to.x && from.x < corner.x && corner.y < to.y) { "not an L to the right and down" }
    require((corner.x - from.x) % Lists.STEP_PX == 0 && (to.y - corner.y) % Lists.STEP_PX == 0) { "a leg is not a whole number of steps" }
    val events = ArrayList<TouchEvent>()
    events += TouchEvent(0, 'd', from.x, from.y)
    fun move(x: Int, y: Int) = events.add(TouchEvent(events.last().ms + Lists.PAUSE_MS, 'm', x, y))
    for (x in from.x + Lists.STEP_PX..corner.x step Lists.STEP_PX) move(x, from.y)
    for (y in corner.y + Lists.STEP_PX..to.y step Lists.STEP_PX) move(to.x, y)
    repeat(Lists.HOLD) { move(to.x, to.y) }
    events += TouchEvent(events.last().ms, 'u')
    return events
}
