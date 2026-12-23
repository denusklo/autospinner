package dev.autospinner.client.root

import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.Device
import dev.autospinner.client.net.Format
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.session.FrameSource
import dev.autospinner.client.session.Played
import dev.autospinner.client.session.TouchPlayer
import java.io.DataInputStream
import java.io.IOException
import java.util.concurrent.ExecutionException
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException
import kotlin.concurrent.thread

/** No helper, or no answer from it. The text is for the user. */
class NoHelper(text: String) : IOException(text)

/** The app process: the helper must not be its child and must not be in its control group. */
class Me(val uid: Int, val pid: Int) {
    companion object {
        fun here() = Me(android.os.Process.myUid(), android.os.Process.myPid())
    }
}

/**
 * The app side of the helper process. [start] runs `su` one time (at Start, not for each turn) and blocks until root is granted: never on the main thread.
 * [capture], [device], [play] and [close] wait for the helper too (a touch: 6 s at most, a capture: 8 s at most): never on the main thread.
 * After a time-out, a broken answer or the end of the process the helper counts as gone. Nothing starts it again by itself: each later call fails with the same text, and nothing is touched. The user taps Start.
 * Only one helper at a time: [start] refuses while another one of this process is in use. Call [close] first.
 */
class RootHelper private constructor(private val process: Process, private val limits: Limits) : FrameSource, TouchPlayer, AutoCloseable {
    /**
     * All in ms. [start]: the user must answer the question for root. [slack]: for the pipe and a busy phone.
     * [capture]: on a battle board the phone took 0.16 to 0.26 s, and 0.46 s the first time. After 1.5 s something is wrong, and half of the 3 s from the ticket to the DOWN is gone.
     */
    class Limits(val start: Long = 30_000, val capture: Long = 1_500, val slack: Long = 2_000)

    private val input = DataInputStream(process.inputStream.buffered(1 shl 16))
    private val reader = Executors.newSingleThreadExecutor { thread(start = false, isDaemon = true, name = "helper-answers") { it.run() } }
    @Volatile private var gone: String? = null
    @Volatile private var complaint = ""
    private var number = 0
    private var stampNs = 0L

    /** The times of the last touch that was injected completely (sent, or late), as the helper measured them: for the log. Null: the last touch has none. */
    @Volatile var lastTiming: Timing? = null
        private set

    /** Where the helper runs, as it said at the start: for the log. */
    @Volatile var place: Place? = null
        private set

    private val errors = thread(isDaemon = true, name = "helper-errors") {
        try {
            process.errorStream.bufferedReader().forEachLine { complaint = it.take(200) }
        } catch (_: IOException) {
            // closed
        }
    }

    @Synchronized
    override fun capture(): Frame {
        val found = ask("capture ${limits.capture}", limits.capture + DEVICE_MS + limits.slack) { answer ->
            val words = answer.split(' ')
            when {
                words[0] == "none" -> null
                words.size == 5 && words[0] == "frame" && words[1] == Format.RECORDER.label -> {
                    val device = device(words.drop(2))
                    val stamp = input.readLong()
                    val count = input.readInt()
                    val size = input.readInt()
                    if (size != Recorder.BYTES) throw IOException("a picture of $size bytes")
                    if (count != number + 1 || stamp / Player.NS_IN_MS <= stampNs / Player.NS_IN_MS) throw IOException("a picture that is not new")
                    number = count
                    stampNs = stamp
                    Frame(ByteArray(size).also(input::readFully), stamp / Player.NS_IN_MS, device, Format.RECORDER)
                }
                else -> throw IOException("another answer")
            }
        }
        return found ?: throw IOException("no frame from the recorder in ${limits.capture} ms")
    }

    @Synchronized
    override fun device(): Device = ask("check", DEVICE_MS + limits.slack) { answer ->
        val words = answer.split(' ')
        if (words.size != 4 || words[0] != "state") throw IOException("another answer")
        device(words.drop(1))
    }

    @Synchronized
    override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
        lastTiming = null
        gone?.let { return Played.NotSent(it) }
        Player.whyNot(events)?.let { return Played.NotSent(it) }
        val list = "play $downBeforeMs ${BOARD.left} ${BOARD.top} ${BOARD.right} ${BOARD.bottom} ${events.joinToString(",", transform = Wire::text)}"
        return try {
            ask(list, Player.LAST_MS + Player.LONGEST_GAP_MS + limits.slack) { answer ->
                val (word, rest) = answer.split(' ', limit = 2).takeIf { it.size == 2 } ?: throw IOException("another answer")
                when (word) {
                    "sent", Timing.LATE -> {
                        val times = Timing.of(rest.split(' ').map { Wire.number(it) ?: throw IOException("another answer") }) ?: throw IOException("another answer")
                        lastTiming = times
                        // The helper said which one it is. The app asks the same rule again, and the worse answer counts.
                        val late = times.late() ?: "the helper says so".takeIf { word == Timing.LATE }
                        if (late == null) Played.Sent(times.downMs, times.upMs) else Played.Uncertain("${Timing.LATE}: $late. The whole list was played, and the finger is up")
                    }
                    "not" -> Played.NotSent(rest)
                    "fault" -> Played.Uncertain(rest)
                    else -> throw IOException("another answer")
                }
            }
        } catch (e: IOException) { // also when the list did not go out: nobody can say what arrived
            Played.Uncertain(e.message ?: "no answer from the root helper")
        }
    }

    /** Ends the helper. It waits for a touch that is under way. */
    @Synchronized
    override fun close() {
        if (gone == null) {
            try {
                process.outputStream.run { write("quit\n".encodeToByteArray()); flush() }
            } catch (_: IOException) {
                // it has ended already
            }
        }
        end("The root helper is stopped")
    }

    /** Sends one line and reads its answer. Everything that is not a complete, right answer in time ends the helper. */
    private fun <T> ask(line: String?, limitMs: Long, read: (String) -> T): T {
        gone?.let { throw NoHelper(it) }
        val answer = reader.submit<T> { read(Wire.line(input) ?: throw IOException("it has ended")) }
        try {
            if (line != null) process.outputStream.run { write("$line\n".encodeToByteArray()); flush() }
            return answer.get(limitMs, TimeUnit.MILLISECONDS)
        } catch (e: Exception) {
            val why = when (val cause = if (e is ExecutionException) e.cause else e) {
                is TimeoutException -> "no answer in $limitMs ms"
                is InterruptedException -> "interrupted"
                else -> cause?.message ?: "a broken answer"
            }
            end("The root helper is gone ($why${if (complaint.isEmpty()) "" else ": $complaint"}). Tap Start")
            if (e is InterruptedException) Thread.currentThread().interrupt()
            throw NoHelper(gone!!)
        }
    }

    /** Closes the input: the helper ends by itself, after the UP of a touch that is under way. Only a `su` that does not follow is ended, after a time that is longer than each touch. */
    private fun end(why: String) {
        if (gone != null) return
        gone = why
        thread(isDaemon = true, name = "helper-end") {
            try {
                process.outputStream.close()
            } catch (_: IOException) {
                // it has ended already
            }
            if (!process.waitFor(LAST_WAIT_MS, TimeUnit.MILLISECONDS)) process.destroyForcibly()
            reader.shutdownNow()
        }
    }

    companion object {
        /** From the centre of the first cell to the centre of the last one. The helper process touches no point outside it, whatever it is told. */
        val BOARD = Area(Cell(0, 0).x, Cell(0, 0).y, Cell(5, 4).x, Cell(5, 4).y)

        /** The screen that [BOARD] belongs to (the one phone). On another size, or turned, the helper touches nothing. */
        val SCREEN = Size(1080, 2340)
        private var inUse: RootHelper? = null
        private const val DEVICE_MS = 3 * PhoneState.LIMIT_MS
        private const val LAST_WAIT_MS = Player.LAST_MS + 5_000L

        /** The command for the root shell. [apk] is `applicationInfo.sourceDir`. */
        fun command(apk: String): String {
            require(apk.startsWith("/") && '\'' !in apk && '\n' !in apk) { "a strange APK path" }
            return "CLASSPATH='$apk' exec app_process / ${Helper::class.java.name}"
        }

        /**
         * Starts the helper with root. [NoHelper] says why not: no `su`, denied, no answer, another helper in use, or a helper that a force stop of the app would end in the middle of a touch.
         * [me]: the app process (the default reads it from Android).
         */
        @Synchronized
        fun start(apk: String, limits: Limits = Limits(), launch: (String) -> Process = { ProcessBuilder("su", "-c", it).start() }, me: Me? = null): RootHelper {
            if (inUse?.gone == null && inUse != null) throw NoHelper("A root helper is in use already. Close it before a new start")
            val self = me ?: Me.here()
            val process = try {
                launch(command(apk))
            } catch (_: IOException) {
                throw NoHelper("No root on this phone: `su` is missing")
            }
            val helper = RootHelper(process, limits)
            val uid = try {
                helper.ask(null, limits.start) { if (it.startsWith("${Loop.HELLO} ")) it.substringAfterLast(' ') else throw IOException("another program answered") }
            } catch (e: NoHelper) {
                helper.errors.join(200)
                throw NoHelper("No root: denied, or the helper did not start${if (helper.complaint.isEmpty()) "" else " (${helper.complaint})"}")
            }
            if (uid != "0") {
                helper.close()
                throw NoHelper("No root: the helper runs as user $uid")
            }
            val place = try {
                helper.ask("where", limits.start) { answer -> answer.split(' ').takeIf { it[0] == "where" }?.let { Place.of(it.drop(1)) } ?: throw IOException("another answer") }
            } catch (e: NoHelper) {
                throw NoHelper("No root helper: it did not say where it runs (${e.message})")
            }
            place.unsafeFor(self.uid, self.pid)?.let {
                helper.close()
                throw NoHelper("No safe root helper: $it (parent ${place.parent}, groups ${place.groups.take(300)}). A force stop of the app would end it in the middle of a touch, with the finger down")
            }
            helper.place = place
            inUse = helper
            return helper
        }

        private fun device(words: List<String>): Device {
            val (awake, game) = words.take(2).map { it.toBooleanStrictOrNull() ?: throw IOException("another answer") }
            return Device(awake, game, words[2])
        }
    }
}
