package dev.autospinner.client.net

import java.util.Collections
import java.util.concurrent.atomic.AtomicInteger

/**
 * A service without a memory, for the switch "no Go" (work order 172): the recorded answers of `no_go_eye` in each order that a test needs. Each plan has the path of the first recorded one and an ID of its own (`plan-1`,
 * `plan-2`), it needs no look of the user, and each GO is for the plan of its request.
 * [plan], [confirm]: that answer, by its number, in another form. [comes]: called when call number n of a name has come, while the app waits for its answer. True: the answer is lost.
 */
class AnyOrder(private val plan: (Int, String) -> String = { _, a -> a }, private val confirm: (Int, String) -> String = { _, a -> a }, private val comes: (String, Int) -> Boolean = { _, _ -> false }) : (Int, Request) -> Act {
    private val seen = Collections.synchronizedMap(HashMap<String, Int>())
    private val judged = AtomicInteger()
    private val wave = AtomicInteger(1)

    override fun invoke(number: Int, r: Request): Act {
        val n = seen.merge(r.call, 1, Int::plus)!!
        if (comes(r.call, n)) return Act.Die
        val preview = r.fields["mode"] == "preview"
        return Act.Answer(
            200,
            when (r.call) {
                "session/start" -> ROWS[0].answer.let { if ("enemy_read" in r.fields) it else it.replace("\"enemy_read\": false, ", "") } // the switch as the app says it
                "session/wave" -> """{"wave": ${if (r.fields["step"] == "next") wave.incrementAndGet() else wave.get()}, "mode": "${r.fields["mode"]}", "flags": {}, $PLAIN, "auto": ${if (preview) "null" else GOES}}"""
                "plan" -> plan(n, ROWS[1].answer.replace(ID, "plan-$n").replace("\"wave\": 1,", "\"wave\": ${wave.get()},"))
                "ticket" -> ROWS[2].answer
                "confirm" -> confirm(n, ROWS[3].answer.replace(ID, r.fields["plan"] as String))
                "result" -> if (r.fields["touch"] == "not_sent") NOTHING else AFTER[judged.getAndIncrement() % 2]
                else -> "{}"
            },
        )
    }

    companion object {
        val ROWS = recorded("no_go_eye")
        private val ID = ROWS[1].fields.text("plan")
        private val AFTER = listOf(ROWS[16].answer, ROWS[17].answer) // the board still moves; then the same wave, settled
        private val NOTHING = recorded("not_sent").last { it.call == "result" }.answer
        const val PLAIN = """"rules_now": {"line": "plain", "open": false, "flags": {}, "stays": {}, "ends": null}"""
        private const val GOES = """{"may_continue": true, "reason": null}"""
    }
}
