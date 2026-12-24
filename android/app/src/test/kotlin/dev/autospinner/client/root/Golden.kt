package dev.autospinner.client.root

import dev.autospinner.client.net.Json
import dev.autospinner.client.net.TouchEvent
import java.io.File

/** bridge/golden/touch-events.json: 24 recorded plans, each with its event list and the packets that `drag.py` writes for it. */
object Golden {
    class Plan(val name: String, val ms: Int, val events: List<TouchEvent>, val packets: String)

    val root: File = generateSequence(File("").absoluteFile) { it.parentFile }.first { File(it, "bridge/golden/touch-events.json").isFile }

    val plans: List<Plan> = ((Json.parse(File(root, "bridge/golden/touch-events.json").readText()) as Map<*, *>)["plans"] as List<*>).map {
        val plan = it as Map<*, *>
        Plan(plan["name"] as String, (plan["ms"] as Long).toInt(), (plan["events"] as List<*>).map(::event), plan["packets"] as String)
    }

    private fun event(value: Any?): TouchEvent {
        val (ms, kind, x, y) = value as List<*>
        return if (kind == "u") TouchEvent((ms as Long).toInt(), 'u') else TouchEvent((ms as Long).toInt(), (kind as String)[0], (x as Long).toInt(), (y as Long).toInt())
    }
}

/** A clock that only waits (and [pass]) move. */
class FakeTicker(@Volatile var now: Long = 5_000_000_000L) : Ticker {
    /** The deadlines that were asked for. */
    val waits = ArrayList<Long>()
    var late: (Int) -> Long = { 0 } // the n-th wait comes back this many nanoseconds after its deadline

    override fun nanos() = now
    override fun until(ns: Long) {
        now = maxOf(now, ns) + late(waits.size)
        waits += ns
    }

    fun pass(ms: Long) {
        now += ms * 1_000_000
    }
}

/** Writes down what goes into Android, with the time. [act] can refuse or throw. */
class FakeFinger(private val ticker: Ticker, private val act: (Int, Char) -> Boolean = { _, _ -> true }) : Injector {
    data class Touch(val atNs: Long, val kind: Char, val x: Int, val y: Int)

    val touches: MutableList<Touch> = java.util.Collections.synchronizedList(ArrayList())
    private var calls = 0

    override fun inject(kind: Char, x: Int, y: Int): Boolean {
        val taken = act(calls++, kind)
        if (taken) touches += Touch(ticker.nanos(), kind, x, y)
        return taken
    }

    val down get() = touches.count { it.kind == 'd' } > touches.count { it.kind == 'u' }
}
