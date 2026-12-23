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
            Loop(PhoneTicker, AndroidInjector(), RealPrograms(), FileInputStream(FileDescriptor.`in`), out).run(Process.myUid())
        } catch (_: IOException) {
            // the app has gone
        }
        Runtime.getRuntime().halt(0)
    }
}

/**
 * One text line for each command, one for each answer. README.md has the table. A command that has no line feed at its end did not arrive: it is not done.
 */
class Loop(private val ticker: Ticker, injector: Injector, programs: Programs, private val input: InputStream, output: OutputStream) {
    private val out = DataOutputStream(output.buffered(1 shl 16))
    private val player = Player(ticker, injector)
    private val recorder = Recorder(ticker, programs)
    private val state = PhoneState(programs)

    fun run(uid: Int) {
        say("$HELLO $uid")
        while (true) {
            val words = (line() ?: return).split(' ', limit = 7)
            when {
                words == listOf("quit") -> return
                words == listOf("check") -> say("state ${text(state.read())}")
                words[0] == "capture" && words.size == 2 -> capture(words[1].toLongOrNull())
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
        val numbers = words.subList(1, 6).map { it.toLongOrNull() ?: return say("not the command is broken") }
        val events = words[6].split(',').map { Wire.event(it) ?: return say("not the list is broken") }
        val (left, top, right, bottom) = numbers.drop(1).map { it.toInt() }
        when (val played = player.play(events, Area(left, top, right, bottom), numbers[0])) {
            is Played.Sent -> player.gapsUs.sorted().let { say("sent ${played.downMs} ${played.upMs} ${it.first()} ${it[it.size / 2]} ${it.last()}") }
            is Played.NotSent -> say("not ${played.why}")
            is Played.Uncertain -> say("fault ${played.why}")
        }
    }

    private fun text(d: Device) = "${d.awake} ${d.gameForeground} ${d.display}"

    private fun say(line: String) {
        out.write("$line\n".encodeToByteArray())
        out.flush()
    }

    private fun line() = Wire.line(input)

    companion object {
        const val HELLO = "autospinner-helper 1 uid"
        const val LONGEST_CAPTURE_MS = 10_000L
    }
}

/** The text forms that both ends use. */
internal object Wire {
    private const val LONGEST_LINE = 1 shl 16
    private val EVENT = Regex("""(\d{1,5}) (?:([dm]) (\d{1,5}) (\d{1,5})|u)""")

    fun text(e: TouchEvent) = if (e.kind == 'u') "${e.ms} u" else "${e.ms} ${e.kind} ${e.x} ${e.y}"

    fun event(text: String): TouchEvent? {
        val (ms, kind, x, y) = EVENT.matchEntire(text)?.destructured ?: return null
        return if (kind.isEmpty()) TouchEvent(ms.toInt(), 'u') else TouchEvent(ms.toInt(), kind[0], x.toInt(), y.toInt())
    }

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

    /** `Thread.sleep` wakes up to 2 ms late (measured on the emulator), so the last millisecond is a busy wait. Never shorter than [ms]. */
    override fun sleep(ms: Long) {
        val until = nanos() + ms * Player.NS_IN_MS
        if (ms > 1) Thread.sleep(ms - 1)
        while (nanos() < until) Unit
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
