package dev.autospinner.client.root

import android.hardware.input.InputManager
import android.os.Process
import android.os.SystemClock
import android.view.InputDevice
import android.view.InputEvent
import android.view.MotionEvent
import dev.autospinner.client.net.Device
import dev.autospinner.client.net.Format
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.session.Played
import java.io.DataOutputStream
import java.io.FileDescriptor
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream

/**
 * The helper process: `CLASSPATH=<our APK> app_process / dev.autospinner.client.root.Helper`, started one time with root by [RootHelper]. It has no window, no port and no file: only its input and its output.
 * It ends when its input ends. A touch that has started then still runs to its UP.
 */
object Helper {
    @JvmStatic
    fun main(args: Array<String>) {
        val out = FileOutputStream(FileDescriptor.out)
        System.setOut(System.err) // nothing else may write into the answers
        try {
            Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_DISPLAY) // the pauses of the touch are made here, beside the game
        } catch (_: SecurityException) {
            // root and the shell user may do it; without it the helper only waits less exactly
        }
        try {
            Loop(PhoneTicker, AndroidInjector(), RealPrograms(), AndroidDisplay(), Place::here, FileInputStream(FileDescriptor.`in`).buffered(1 shl 16), out).run(Process.myUid())
        } catch (_: IOException) {
            // the app has gone
        }
        Runtime.getRuntime().halt(0)
    }
}

/**
 * One text line for each command, one for each answer. README.md has the table. A command that has no line feed at its end did not arrive: it is not done.
 */
class Loop(private val ticker: Ticker, injector: Injector, programs: Programs, display: Display, private val place: () -> Place, private val input: InputStream, output: OutputStream) {
    private val out = DataOutputStream(output.buffered(1 shl 16))
    private val player = Player(ticker, injector, display)
    private val recorder = Recorder(ticker, programs)
    private val state = PhoneState(programs)

    fun run(uid: Int) {
        say("$HELLO $uid")
        while (true) {
            val words = (line() ?: return).split(' ', limit = 7)
            when {
                words == listOf("quit") -> return
                words == listOf("check") -> say("state ${text(state.read())}")
                words == listOf("where") -> say("where ${place().words()}")
                words[0] == "capture" && words.size == 2 -> capture(Wire.number(words[1]))
                words[0] == "play" && words.size == 7 -> play(words)
                else -> say("error not a command")
            }
        }
    }

    private fun capture(limitMs: Long?) {
        if (limitMs == null || limitMs !in 1..LONGEST_CAPTURE_MS) return say("error a wrong time limit")
        val device = state.read() // before the picture, as the tools do it
        val shot = recorder.shoot(limitMs) ?: return say("none the recorder gave no complete frame in $limitMs ms")
        out.write("frame ${Format.RECORDER.label} ${text(device)}\n".encodeToByteArray())
        out.writeLong(shot.stampNs)
        out.writeInt(shot.number)
        out.writeInt(shot.bytes.size)
        out.write(shot.bytes)
        out.flush()
    }

    private fun play(words: List<String>) {
        val numbers = words.subList(1, 6).map { Wire.number(it) ?: return say("not the command is broken") }
        // The area is not a wish of the caller. It only shows that both ends were built with the same board; the points are compared with the constant.
        if (numbers.drop(1) != RootHelper.BOARD.run { listOf(left, top, right, bottom) }.map(Int::toLong)) return say("not the area is not the board of this app")
        val events = words[6].split(',').map { Wire.event(it) ?: return say("not the list is broken") }
        val played = player.play(events, numbers[0])
        val timing = player.timing
        when {
            played is Played.NotSent -> say("not ${played.why}")
            timing == null -> say("fault ${(played as Played.Uncertain).why}")
            else -> say("${if (played is Played.Sent) "sent" else Timing.LATE} ${timing.words()}")
        }
    }

    private fun text(d: Device) = "${d.awake} ${d.gameForeground} ${d.display}"

    private fun say(line: String) {
        out.write("$line\n".encodeToByteArray())
        out.flush()
    }

    private fun line() = Wire.line(input)

    companion object {
        const val HELLO = "autospinner-helper 2 uid"
        const val LONGEST_CAPTURE_MS = 10_000L
    }
}

/** The text forms that both ends use. */
internal object Wire {
    private const val LONGEST_LINE = 1 shl 16
    private val EVENT = Regex("""([0-9]{1,5}) (?:([dm]) ([0-9]{1,5}) ([0-9]{1,5})|u)""")

    fun text(e: TouchEvent) = if (e.kind == 'u') "${e.ms} u" else "${e.ms} ${e.kind} ${e.x} ${e.y}"

    fun event(text: String): TouchEvent? {
        val (ms, kind, x, y) = EVENT.matchEntire(text)?.destructured ?: return null
        return if (kind.isEmpty()) TouchEvent(ms.toInt(), 'u') else TouchEvent(ms.toInt(), kind[0], x.toInt(), y.toInt())
    }

    /** A whole number without a sign, in the digits 0 to 9 only. Null: another text, or a number that is too large for a Long. */
    fun number(text: String): Long? = if (text.length in 1..19 && text.all { it in '0'..'9' }) text.toLongOrNull() else null

    /** A line without its line feed. Null: the input has ended, also in the middle of a line. */
    fun line(input: InputStream): String? {
        val line = java.io.ByteArrayOutputStream()
        while (true) {
            val b = input.read()
            if (b < 0) return null
            if (b == '\n'.code) return line.toByteArray().decodeToString()
            if (line.size() == LONGEST_LINE) throw IOException("a line without an end")
            line.write(b)
        }
    }
}

internal object PhoneTicker : Ticker {
    override fun nanos() = SystemClock.elapsedRealtimeNanos()

    /** `Thread.sleep` wakes late (on the emulator about 0.7 ms each time, sometimes 2 ms and more), so the last [BUSY_MS] are a busy wait. Never back before [ns]. */
    override fun until(ns: Long) {
        val sleep = (ns - nanos()) / Player.NS_IN_MS - BUSY_MS
        if (sleep > 0) Thread.sleep(sleep)
        while (nanos() < ns) Unit
    }

    private const val BUSY_MS = 3
}

/** Where the helper process is: its parent, and the lines of its control groups. `am force-stop` ends every process in the group of the app, without a signal that a process can catch. */
class Place(val parent: Int, val groups: String) {
    fun words() = "$parent ${groups.ifBlank { UNKNOWN }}"

    /** Why a force stop of the app [uid], [pid] can end this helper in the middle of a touch, or null. Not known counts as yes. */
    fun unsafeFor(uid: Int, pid: Int): String? = when {
        parent == pid -> "it is a child of the app"
        groups == UNKNOWN || groups.isBlank() -> "its control groups cannot be read"
        Regex("""(^|[/:;])uid_$uid([/;]|$)""").containsMatchIn(groups) -> "it is in a control group of the app"
        else -> null
    }

    companion object {
        const val UNKNOWN = "unknown"

        /** `/proc/self/cgroup` has one line for each hierarchy (`4:cpuacct:/uid_10123/pid_4567`). Here the lines stand in one word, with `;` between them. */
        fun here() = Place(android.system.Os.getppid(), try {
            java.io.File("/proc/self/cgroup").readLines().filter { it.isNotBlank() }.joinToString(";") { it.trim().replace(' ', '_') }
        } catch (_: IOException) {
            UNKNOWN
        })

        fun of(words: List<String>) = words.takeIf { it.size == 2 }?.let { (parent, groups) -> Wire.number(parent)?.takeIf { it <= Int.MAX_VALUE }?.let { Place(it.toInt(), groups) } }
    }
}

/** The size of the primary display, with its rotation, from the display service of Android (the class that `Display` itself asks). */
internal class AndroidDisplay : Display {
    // Not at the start of the helper: on a phone without these names the captures still work, and each play is refused ("the size of the screen cannot be read").
    private val global by lazy { Class.forName("android.hardware.display.DisplayManagerGlobal").getMethod("getInstance").invoke(null)!! }
    private val info by lazy { global.javaClass.getMethod("getDisplayInfo", Int::class.javaPrimitiveType) }

    override fun size(): Size? {
        val now = info.invoke(global, PRIMARY) ?: return null
        return Size(now.javaClass.getField("logicalWidth").getInt(now), now.javaClass.getField("logicalHeight").getInt(now))
    }

    private companion object {
        const val PRIMARY = 0
    }
}

/**
 * The same `MotionEvent` as the installed touch tool makes (read in its byte code, compared in test E3): one finger, pointer 0, touch screen, device 0, size 0, injected without a wait.
 * The pressure is 0: the tool gets 100 from the packets and divides it by 255 in whole numbers.
 */
internal class AndroidInjector : Injector {
    private val manager = InputManager::class.java.getMethod("getInstance").invoke(null)
    private val method = InputManager::class.java.getMethod("injectInputEvent", InputEvent::class.java, Int::class.javaPrimitiveType)
    private val finger = arrayOf(MotionEvent.PointerProperties().apply { id = 0; toolType = MotionEvent.TOOL_TYPE_FINGER })
    private val point = arrayOf(MotionEvent.PointerCoords())
    private var downAt = 0L

    override fun inject(kind: Char, x: Int, y: Int): Boolean {
        val now = SystemClock.uptimeMillis()
        if (kind == 'd') downAt = now
        point[0].x = x.toFloat()
        point[0].y = y.toFloat()
        val action = when (kind) {
            'd' -> MotionEvent.ACTION_DOWN
            'm' -> MotionEvent.ACTION_MOVE
            else -> MotionEvent.ACTION_UP
        }
        val event = MotionEvent.obtain(downAt, now, action, 1, finger, point, 0, 0, 1f, 1f, 0, 0, InputDevice.SOURCE_TOUCHSCREEN, 0)
        return method.invoke(manager, event, ASYNC) as Boolean
    }

    private companion object {
        const val ASYNC = 0
    }
}
