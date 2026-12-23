package dev.autospinner.client.root

import java.io.File
import java.io.InputStream
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

/** Runs a program of the phone without a shell and gives the start of its output. */
fun interface Programs {
    /** The first [bytes] bytes, or with [toEnd] the whole output when it is not longer. Null: the output was too short (or too long), or [limitMs] was over. The program does not live longer than the call. */
    fun output(command: List<String>, bytes: Int, limitMs: Long, toEnd: Boolean): ByteArray?
}

class RealPrograms(private val start: (List<String>) -> Process = { ProcessBuilder(it).redirectError(NOWHERE).start() }) : Programs {
    override fun output(command: List<String>, bytes: Int, limitMs: Long, toEnd: Boolean): ByteArray? {
        val process = start(command)
        thread(isDaemon = true) { if (!process.waitFor(limitMs, TimeUnit.MILLISECONDS)) process.destroyForcibly() } // it ends the read below
        try {
            process.outputStream.close()
            val data = ByteArray(if (toEnd) bytes + 1 else bytes)
            val size = fill(process.inputStream, data)
            return if (!toEnd) data.takeIf { size == bytes } else if (size > bytes || !process.waitFor(limitMs, TimeUnit.MILLISECONDS) || process.exitValue() != 0) null else data.copyOf(size)
        } catch (_: java.io.IOException) { // the stream of a program that was ended
            return null
        } finally {
            process.destroyForcibly() // our own child, by its handle
        }
    }

    private fun fill(from: InputStream, data: ByteArray): Int {
        var size = 0
        while (size < data.size) {
            val n = from.read(data, size, data.size - size)
            if (n < 0) break
            size += n
        }
        return size
    }

    private companion object {
        val NOWHERE = File(if (File.separatorChar == '/') "/dev/null" else "NUL")
    }
}

/** One picture of the recorder. [stampNs]: directly before the start of the recorder. [number] counts from 1 and never repeats. */
class Shot(val number: Int, val stampNs: Long, val bytes: ByteArray)

/**
 * The capture of the tools: `drag.py` runs `screenrecord --size 540x1170 --output-format=raw-frames --time-limit 1 - 2>/dev/null | head -c 1895400`.
 * Here the same program runs with the same options, and [Programs] does the work of `head`: it takes the first frame and ends the recorder.
 *
 * The shell line ends only when the recorder writes its NEXT frame, because only then it sees that `head` has gone. On a still screen this takes seconds, with the picture already there.
 *
 * The raw output has no head and no time stamp. The stamp is taken directly before the start: the recorder makes its virtual display after that, so the picture is never older than the stamp says.
 */
class Recorder(private val ticker: Ticker, private val programs: Programs) {
    private var number = 0

    /** Null: no complete frame in [limitMs]. Each call starts a new recorder, so no picture can come back a second time. */
    fun shoot(limitMs: Long): Shot? {
        val stamp = ticker.nanos()
        val bytes = programs.output(COMMAND, BYTES, limitMs, toEnd = false) ?: return null
        return Shot(++number, stamp, bytes)
    }

    companion object {
        const val WIDTH = 540
        const val HEIGHT = 1170
        const val BYTES = WIDTH * HEIGHT * 3
        /** Where Android keeps its own programs. The root process starts them by their full path: a file with the same name earlier in the `PATH` that `su` gives can not take their place. */
        const val SYSTEM = "/system/bin/"
        val COMMAND = listOf(SYSTEM + "screenrecord", "--size", "${WIDTH}x$HEIGHT", "--output-format=raw-frames", "--time-limit", "1", "-")
    }
}
