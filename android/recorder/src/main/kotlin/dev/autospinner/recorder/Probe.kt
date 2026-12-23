package dev.autospinner.recorder

import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.root.NoHelper
import dev.autospinner.client.root.RootHelper
import kotlin.concurrent.thread

/**
 * Runs the app side of the root helper on the emulator, as the app will do it (`e3.py app`). Arguments: the APK of the app, the mode, the number of captures, the event list.
 * The image has no root. Mode `no-root`: the real check must refuse a helper that is not root. The other modes write `uid 0` into the first line, so that everything after it can run.
 */
object Probe {
    @JvmStatic
    fun main(args: Array<String>) {
        val (apk, mode, runs, list) = args
        val events = list.split(',').map { it.split(' ') }.map { if (it.size == 2) TouchEvent(it[0].toInt(), 'u') else TouchEvent(it[0].toInt(), it[1][0], it[2].toInt(), it[3].toInt()) }
        val first = dev.autospinner.client.root.Loop.HELLO
        var begin = System.nanoTime()
        val helper = try {
            RootHelper.start(apk, launch = { command ->
                val line = if (mode == "no-root") command else "echo '$first 0'; ( $command ) | tail -c +${"$first ${android.os.Process.myUid()}\n".length + 1}"
                ProcessBuilder("sh", "-c", line).start()
            })
        } catch (e: NoHelper) {
            return println("refused: ${e.message}")
        }
        println("start ${ms(begin)} ms, state ${helper.device()}")
        if (mode == "die") {
            thread(isDaemon = true) { println(helper.play(events, Long.MAX_VALUE)) }
            Thread.sleep(300)
            println("the app dies in the middle of the touch")
            android.os.Process.killProcess(android.os.Process.myPid())
        }
        val times = ArrayList<Long>()
        repeat(runs.toInt()) {
            begin = System.nanoTime()
            val before = android.os.SystemClock.elapsedRealtime()
            val frame = try {
                helper.capture()
            } catch (e: java.io.IOException) { // a slow emulator: no picture is a right answer too
                println(e.message)
                return@repeat
            }
            times += ms(begin)
            check(frame.bytes.size == 1_895_400 && frame.takenMs in before..android.os.SystemClock.elapsedRealtime())
        }
        println("captures, ms: $times")
        val played = helper.play(events, android.os.SystemClock.elapsedRealtime() + 1_000)
        println("${played.javaClass.simpleName} ${(played as? dev.autospinner.client.session.Played.Sent)?.let { it.upMs - it.downMs }} ms for ${events.last().ms} ms, ${helper.lastTiming}, ${helper.place?.words()}")
        println("too late: ${helper.play(events, android.os.SystemClock.elapsedRealtime() - 1).javaClass.simpleName}")
        helper.close()
        Thread.sleep(300)
        println("after close: ${helper.play(events, Long.MAX_VALUE).javaClass.simpleName}")
        Runtime.getRuntime().halt(0)
    }

    private fun ms(from: Long) = (System.nanoTime() - from) / 1_000_000
}
