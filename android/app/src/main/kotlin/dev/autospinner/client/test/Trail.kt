package dev.autospinner.client.test

import dev.autospinner.client.session.Clock
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.Writer
import java.util.Date
import java.util.TreeMap

/**
 * One touch event as the window of the test screen got it. [action]: `MotionEvent.getActionMasked`. [x], [y]: the place on the screen. [device]: `getDeviceId` (the root helper is device 0, a
 * touch screen never). [flags]: `getFlags` (1: a window covers this one at the place of the touch; 2: a window covers a part of this one). [sinceDownMs]: event time minus down time.
 * [batched]: Android gave it together with a later event.
 */
class Seen(val action: Int, val x: Int, val y: Int, val device: Int, val flags: Int, val sinceDownMs: Long, val batched: Boolean = false, val pointers: Int = 1) {
    val name get() = NAMES.getOrNull(action) ?: "ACTION_$action"

    /** The line of the log. */
    fun line() = "$name $x,$y device $device flags 0x${flags.toString(16)} +$sinceDownMs ms" + (if (pointers == 1) "" else " pointers $pointers") + if (batched) " (in a batch)" else ""

    companion object {
        const val DOWN = 0
        const val UP = 1
        const val MOVE = 2
        const val CANCEL = 3
        private val NAMES = listOf("DOWN", "UP", "MOVE", "CANCEL", "OUTSIDE", "POINTER_DOWN", "POINTER_UP")
    }
}

/** What the test screen saw since the last question: each event for the trail, the counts, and one summary for each touch (from its DOWN to its UP or CANCEL). Main thread only. */
class Trail {
    private val all = ArrayList<Seen>()
    private val touch = ArrayList<Seen>()
    private val actions = TreeMap<String, Int>()
    private val devices = TreeMap<Int, Int>()
    private val flags = TreeMap<Int, Int>()

    /** The events to draw, the oldest first. Not more than [MOST]: then the oldest go. */
    val points: List<Seen> get() = all

    /** The summary of the last touch that ended. */
    var last: String? = null
        private set

    fun clear() {
        all.clear()
        touch.clear()
        actions.clear()
        devices.clear()
        flags.clear()
        last = null
    }

    /** Returns the summary of the touch when this event ends it, else null. */
    fun add(seen: Seen): String? {
        if (all.size == MOST) all.removeAt(0)
        all += seen
        actions.merge(seen.name, 1, Int::plus)
        devices.merge(seen.device, 1, Int::plus)
        flags.merge(seen.flags, 1, Int::plus)
        if (seen.action == Seen.DOWN) touch.clear()
        if (touch.size < MOST) touch += seen
        if (seen.action != Seen.UP && seen.action != Seen.CANCEL) return null
        return summary(touch).also { last = it }
    }

    /** Two lines: the counts of DOWN, MOVE, UP and CANCEL (and each other action that came), then the devices and the flags. */
    fun counts(): String {
        val named = listOf("DOWN", "MOVE", "UP", "CANCEL")
        val head = named.joinToString(", ") { "$it ${actions[it] ?: 0}" } + actions.filterKeys { it !in named }.map { (name, n) -> ", $name $n" }.joinToString("")
        return "$head\ndevices: ${devices.map { (d, n) -> "$d x$n" }.joinToString(", ").ifEmpty { "-" }} | flags: ${flags.map { (f, n) -> "0x${f.toString(16)} x$n" }.joinToString(", ").ifEmpty { "-" }}"
    }

    companion object {
        const val MOST = 4_000

        /** One line for one touch: its counts, its devices and flags, its time, and how far it is one of the two lists (the same places in the same order). */
        fun summary(touch: List<Seen>): String {
            fun count(action: Int) = touch.count { it.action == action }
            val devices = touch.map { it.device }.distinct().joinToString(",")
            val flags = touch.groupingBy { it.flags }.eachCount().toSortedMap().map { (f, n) -> "0x${f.toString(16)} x$n" }.joinToString(", ")
            val best = Lists.entries.map { it to along(touch, it) }.maxByOrNull { it.second }!!
            val list = when {
                best.second == 0 -> "not the places of a list"
                best.second == best.first.events.size && touch.size == best.second -> "all ${best.second} events of the list ${best.first.name}, each at its place"
                else -> "the first ${best.second} of the ${best.first.events.size} events of the list ${best.first.name}, then another thing"
            }
            return "touch of device $devices: DOWN ${count(Seen.DOWN)}, MOVE ${count(Seen.MOVE)}, UP ${count(Seen.UP)}, CANCEL ${count(Seen.CANCEL)}, ${touch.size} events in ${touch.lastOrNull()?.sinceDownMs ?: 0} ms, flags $flags, $list"
        }

        /** How many events of [touch], from its first one, are the events of [list] in their order: the same kind at the same place (the UP of a list has no place). */
        private fun along(touch: List<Seen>, list: Lists): Int {
            var n = 0
            for ((seen, planned) in touch.zip(list.events)) {
                val same = when (planned.kind) {
                    'd' -> seen.action == Seen.DOWN && seen.x == planned.x && seen.y == planned.y
                    'm' -> seen.action == Seen.MOVE && seen.x == planned.x && seen.y == planned.y
                    else -> seen.action == Seen.UP
                }
                if (!same) break
                n++
            }
            return n
        }
    }
}

/**
 * The log of the test screen: a text file in the private storage of the app (`files/test-screen.log`). Each line begins with the time of the phone clock in ms. Each line goes to the file at once,
 * so the lines before a force stop of the app stay. It never has a token or an address: the test screen knows none.
 * To read it from the PC (the debug build permits `run-as`): `adb -s SERIAL exec-out run-as dev.autospinner.client cat files/test-screen.log`.
 */
class TestLog(private val file: File, private val clock: Clock) {
    private var out: Writer? = null

    /** Why the last line was not written, or null. */
    @Volatile
    var broken: String? = null
        private set

    private var details = 0L

    /**
     * From any thread. It never throws: a log that cannot be written must not stop the screen.
     * [detail]: the line of one touch event. A finger that moves writes about 10 KB each second, so above [MOST_DETAIL_BYTES] in one opening of the screen these lines are not written any
     * more (one line says so). Each other line (a question, a summary of a touch, an answer of the helper) is always written.
     */
    @Synchronized
    fun line(text: String, detail: Boolean = false) {
        if (detail && details > MOST_DETAIL_BYTES) return
        try {
            val writer = out ?: open().also { out = it }
            val line = "${clock.now()} ${text.replace('\n', ' ')}\n"
            writer.write(line)
            if (detail) {
                details += line.length
                if (details > MOST_DETAIL_BYTES) writer.write("${clock.now()} $NO_MORE\n")
            }
            writer.flush()
            broken = null
        } catch (e: IOException) {
            broken = e.message ?: "the log cannot be written"
            out = null
        }
    }

    @Synchronized
    fun close() {
        try {
            out?.close()
        } catch (_: IOException) {
            // nothing more to write
        }
        out = null
    }

    /** A file above [MOST_BYTES] becomes `<name>.old` (one old file at most) before the first line of this screen. */
    private fun open(): Writer {
        if (file.length() > MOST_BYTES) {
            val old = File(file.path + ".old")
            old.delete()
            file.renameTo(old)
        }
        return FileOutputStream(file, true).writer().also { it.write("==== the test screen opened at ${Date()}\n") }
    }

    companion object {
        const val NAME = "test-screen.log"
        const val MOST_BYTES = 2L shl 20
        const val MOST_DETAIL_BYTES = 8L shl 20
        const val NO_MORE = "the single touch events are not written any more until the test screen is opened again: the log has 8 MB of them. Each other line is still written"
    }
}
