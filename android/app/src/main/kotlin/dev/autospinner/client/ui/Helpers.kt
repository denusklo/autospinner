package dev.autospinner.client.ui

import dev.autospinner.client.net.Device
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.root.RootHelper
import dev.autospinner.client.root.Timing
import dev.autospinner.client.session.FrameSource
import dev.autospinner.client.session.Played
import dev.autospinner.client.session.TouchPlayer
import java.lang.reflect.InvocationTargetException

/** A helper process that runs: its capture, its finger and its end. */
class Hand(val frames: FrameSource, val player: TouchPlayer, val close: () -> Unit) {
    /** The times of its last touch that was injected completely, as the helper measured them; null: that touch has none. Only the hand of the real root helper has them ([HelperFactory.hand]). */
    var timing: () -> Timing? = { null }
}

/** A finger that can say how its last touch went in (the root helper). [Moves] writes these times to the log for each move. */
interface Timed {
    /** The times of the last touch that was injected completely (sent, or late). Null: the last touch has none, or there was none. For the thread that played. */
    val lastTiming: Timing?
}

/**
 * The helper of the present session, for the worker thread. [open] starts one with root and blocks until the user has answered the question for root.
 * A helper that failed is examined before the next capture, and when it is gone a new one starts there: with Start, with the first capture after the next tap, and also with the pictures that
 * watch the board after a touch that was not sure (the same turn). [play] never starts one. So a new helper never touches without a new picture and a new GO of the service.
 * (`root/RootHelper.kt` says "nothing starts it again by itself": true for that class; this one does it.)
 */
class Helpers(private val open: () -> Hand) : FrameSource, TouchPlayer, Timed {
    private var hand: Hand? = null
    private var doubt = true
    private val lock = Any()
    private var opening: Thread? = null // under [lock]

    /** A living helper, or an exception with a text for the user. */
    fun renew() {
        if (hand?.let(::lives) != true) {
            close()
            synchronized(lock) { opening = Thread.currentThread() }
            try {
                hand = open()
            } finally {
                synchronized(lock) { opening = null }
                Thread.interrupted() // of [cancel]: it ends this wait and nothing else
            }
        }
        doubt = false
    }

    private fun lives(h: Hand) = try {
        h.frames.device()
        true
    } catch (_: Exception) {
        false
    }

    override fun capture(): Frame = ask { it.frames.capture() }

    override fun device(): Device = ask { it.frames.device() }

    private fun <T> ask(call: (Hand) -> T): T {
        if (doubt) renew()
        doubt = true
        return call(hand!!).also { doubt = false }
    }

    /** Never starts a helper: the finger is the one that made the picture for the GO. */
    override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
        val h = hand ?: return Played.NotSent("No root helper")
        return h.player.play(events, downBeforeMs).also { if (it !is Played.Sent) doubt = true }
    }

    /** Of the helper that played. Never a number of an older touch: the helper forgets them when it is asked to play. */
    override val lastTiming: Timing? get() = hand?.timing?.invoke()

    fun close() {
        hand?.close?.invoke()
        hand = null
        doubt = true
    }

    /** From any thread: do not wait for the answer to the question for root any more. */
    fun cancel() = synchronized(lock) { opening?.interrupt() ?: Unit }
}

/**
 * The one place that knows the root helper of work order 124, by name: `dev.autospinner.client.root.RootHelper`, a [FrameSource], a [TouchPlayer] and an [AutoCloseable], with `RootHelper.start(apk, ...)` in its
 * companion object; every parameter after the path of the APK has a default. proguard-rules.pro keeps it. When both orders are merged, `RootHelper.start(apk).let { Hand(it, it, it::close) }` can stand here.
 */
object HelperFactory {
    const val NAME = "dev.autospinner.client.root.RootHelper"

    fun open(apk: String, name: String = NAME): Hand {
        val helper = try {
            val companion = Class.forName(name).getField("Companion").get(null)!!
            val start = companion.javaClass.methods.single { it.name == "start\$default" } // Kotlin: (companion, the parameters, the mask of those that take their default, null)
            val more = start.parameterCount - 4
            start.invoke(null, companion, apk, *arrayOfNulls<Any>(more), ((1 shl (more + 1)) - 1) and 1.inv(), null)
        } catch (e: InvocationTargetException) {
            throw e.targetException // the reason of the helper: no root, denied
        } catch (e: ReflectiveOperationException) {
            throw IllegalStateException("This APK has no root helper", e)
        } catch (e: NoSuchElementException) {
            throw IllegalStateException("This APK has another root helper", e)
        }
        return hand(helper!!)
    }

    /** The hand of a helper that runs. Only the real root helper measures its touch ([RootHelper.lastTiming]). */
    fun hand(helper: Any) = Hand(helper as FrameSource, helper as TouchPlayer, (helper as AutoCloseable)::close).also { it.timing = { (helper as? RootHelper)?.lastTiming } }
}
