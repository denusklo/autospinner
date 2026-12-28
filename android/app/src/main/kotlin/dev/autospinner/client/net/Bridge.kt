package dev.autospinner.client.net

import java.io.IOException
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.SocketTimeoutException
import java.net.URL
import java.nio.ByteBuffer
import java.nio.charset.CharacterCodingException
import java.util.concurrent.ExecutionException
import java.util.concurrent.FutureTask
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException
import kotlin.concurrent.thread

/**
 * Why there is no touch: every failure is one of these. The message is the text for the status line.
 * [again] is the hint of the service: `fresh_frame`, `new_plan` or `look`. [enemy]: the service refused because it wants to hear something about the enemy.
 * [phone]: the short text of the service for the bar (`refused.phone`, or `auto.phone` of a stop); null: the answer had none, or the reason is one of the app. [text] is then for the log only: the text of the
 * service comes from the tools of the PC and can name their commands.
 * [retry]: `again` beside `refused` (bridge/PROTOCOL.md, "Another capture"): the service keeps the plan open and asks for one more live frame of the same screen.
 * [rules]: the line of the rules that count, when the refusal of a service with the list of options had it (work order 153).
 * [reading]: how the PC reads the board of the refused picture, when a service with the feature `board` said it (work order 162).
 */
class Fault(
    val kind: Kind, val code: String, val text: String, val again: String = "look", val cells: List<Cell> = emptyList(), val enemy: Enemy? = null, val phone: String? = null, val retry: Again? = null,
    val rules: Rules? = null, val reading: Reading? = null,
) : Exception(text) {
    enum class Kind {
        /** The service judged and said no. */
        REFUSED,

        /** The service did not take the request (4xx): nothing was done. */
        REJECTED,

        /** No usable answer: nobody on the phone knows what the service did. */
        LOST,

        /** The user stopped the call. The service can have done it. */
        STOPPED,

        /** The phone itself refused. */
        PHONE,
    }
}

/**
 * Where the service is. The owner types both; the app has no address and no token inside. The token goes over plain HTTP, so [host] is a literal IPv4 address that is loopback, private or
 * 100.64/10, as the service itself wants it (bridge/server.py, `address`): never a name and never a public address.
 */
class Server(val host: String, val port: Int, val token: String) {
    init {
        require(near(host) && port in 1..65535) { "the address of the PC is not a private IPv4 address with a port" }
        require(TOKEN.matches(token)) { "the token has 24 to 128 letters, digits, - or _" }
    }

    override fun toString() = "$host:$port" // never the token

    private companion object {
        val TOKEN = Regex("[A-Za-z0-9_-]{24,128}")
        val NUMBER = Regex("0|[1-9][0-9]{0,2}")

        fun near(host: String): Boolean {
            val parts = host.split('.')
            if (parts.size != 4 || !parts.all(NUMBER::matches)) return false
            val n = parts.map(String::toInt)
            return n.all { it <= 255 } && (n[0] == 127 || n[0] == 10 || (n[0] == 172 && n[1] in 16..31) || (n[0] == 192 && n[1] == 168) || (n[0] == 100 && n[1] in 64..127))
        }
    }
}

/**
 * Milliseconds: the time to connect, and the time for the whole call after that (sending, waiting, reading). [read]: a wave step with a picture, the read of the arena. There the service reads the text
 * of the whole screen before it answers: 4.0 to 5.7 s on the PC (18 recorded arena screens, work order 132), and the picture must come over the network first.
 */
class Limits(val connect: Int = 1_000, val session: Int = 5_000, val plan: Int = 40_000, val ticket: Int = 2_500, val confirm: Int = 2_500, val result: Int = 10_000, val read: Int = 15_000)

/**
 * The fields of `session/start` that the settings hold. The mode is not here: every session starts in preview.
 * [enemyRead]: the switch Enemy read (work order 159). True (ON): the service asks about an enemy icon that it cannot name or whose rule the wave does not have. False (OFF): it does not ask;
 * the user reads the enemy and sets the rules himself.
 */
class Settings(
    val team: String? = null, val stage: String = "", val flags: Map<String, String> = emptyMap(), val arena: Boolean = false, val useTeamIgnores: Boolean = false,
    val hpFloor: Int? = null, val speed: String? = null, val enemyRead: Boolean = true,
)

/**
 * The step of the user: another wave ([next]) or still this one. [flags] null keeps the flags of this wave (a next wave then has none).
 * [defender]: the name that the user READ on the screen; it goes with a new frame. [iconRead]: the label of the enemy icon that the user read.
 */
class WaveStep(val next: Boolean, val flags: Map<String, String>? = null, val iconRead: String? = null, val defender: String? = null)

/**
 * The client of the PC service (bridge/PROTOCOL.md). Each function is one call. It returns a checked answer or throws a [Fault].
 * It never sends a request twice, and never a picture without its format. `stopped` is asked while the call waits: true cuts the call.
 * A picture of the recorder goes packed, and as the difference to an earlier one when the service has that one ([Packing], work order 147): the service builds the same bytes again.
 * A call without an answer does not cost the bases that the service surely has (round 2): the next picture is a small difference again.
 * Call it from a worker thread, one call at a time.
 *
 * The list of options (work order 153): [options] asks for it, with two calls that have no body and no picture (`GET`). After it gave a list, each answer of this client that DESIGN-OPTIONS
 * section 4.4 names must say which rules count ([Rules]); from a service without the list that field is never read.
 *
 * The board (work order 162): the same call of `health` says if the service has the feature `board` ([board]). Then the answers of `plan` say how the PC reads the board ([Reading]), and a plan on a
 * picture that the service has can carry the runes that the owner set. Without the feature that field is never read, and no request has one.
 */
class Bridge(private val server: Server, private val limits: Limits = Limits()) {
    @Volatile private var session = ""
    @Volatile private var listed = false // the service gave its list of options at the last [options]

    /** The service said at the last [options] that it takes the runes of the owner: `features` of `health` has `board`. */
    @Volatile var board = false
        private set

    /** The service takes the word that nobody looks at a path before its move ([UNSEEN]; `features` of `health` has it). It then asks for such a move what it asks for a move of auto. Without it no path plays without Go. */
    @Volatile var strict = false
        private set

    /** The service has a list, and this app cannot read or show it: the last [options] gave null for that reason, and not because there is no list (issue #134). */
    @Volatile var unshown = false
        private set

    /**
     * The service can keep a rule for the battle or for one turn (work order 171; `features` of `health` has `twos_stay`). Then this client asks for the list with those keys and says at the session start that
     * it knows them, and each answer that says which rules count must have the whole set of them ([Rules.flags]): that service changes the rules by itself.
     */
    @Volatile private var stays = false

    /** With [stays]: the service has a row with a number too (work order 173; `features` has `turned_runes`). This client has the lines for it and can draw it, and it says so in the same two places. */
    @Volatile private var turned = false

    /**
     * With [turned]: the service has a list for a panel that scrolls (work order 178; `features` has `long_list`): up to [Options.MOST_LINES] lines of keys, and rows of the kind `picks`. This client can show both, and it says
     * so in the same two places. A service without the word gives the list of before.
     */
    @Volatile private var long = false
    /** The service takes `wave` and `use` beside `flags` in `session/rules` (issue #138; `features` of `health` has `use_count`). */
    @Volatile var useCount = false
        private set
    private val packing = Packing()

    /**
     * The list of the service, or null: the service does not have one (its `health` has no `features` with `options`: a service from before the list), and the app is the app of before.
     * The list is not kept here. A service that says it has one and gives no answer of the bridge is a [Fault]: the app and the service do not agree. After a fault this client reads the answers as before
     * the call. A list in an answer of the bridge that this app cannot read or show (a kind of row of a later service, more rows than the panel has room for) is null too, and [unshown] says so: such a
     * service is for this app one without a list, as it is for each app from before the list.
     */
    fun options(stopped: () -> Boolean = NEVER): Options? {
        val features = get("health", stopped) { a ->
            if (a.text("service") != "bridge" || a.int("protocol") != 1) throw Broken("another service or protocol")
            a.textsOrNull("features").orEmpty()
        }
        if (FEATURE !in features) {
            listed = false
            unshown = false
            stays = false
            turned = false
            long = false
            useCount = false
            board = BOARD in features
            strict = false
            return null
        }
        val knows = listOf(STAYS, TURNED, LONG).takeWhile { it in features } // a service with one of these words has each one in front of it
        return get("options" + if (knows.isEmpty()) "" else "?" + knows.joinToString("&"), stopped) { a ->
            Options.ours(a)
            try {
                Options.of(a)
            } catch (_: Broken) {
                null
            }
        }.also {
            listed = it != null
            unshown = it == null
            stays = listed && STAYS in knows
            turned = listed && TURNED in knows
            long = listed && LONG in knows
            useCount = listed && USE_COUNT in features
            board = BOARD in features
            strict = UNSEEN in features
        }
    }

    /**
     * `session/rules` (DESIGN-OPTIONS, section 4.3). [flags]: the WHOLE set of the rules of this wave (empty: the plain wave); the service takes all of it or nothing. Null: the call changes
     * nothing and answers with the rules that count. [version]: the version of the list that the set was made from. [wave] and [use]: sent beside [flags] only when `features` had `use_count` (issue #138).
     */
    fun rules(flags: Map<String, String>?, version: String, wave: Int? = null, use: Int? = null, stopped: () -> Boolean = NEVER): Ruled {
        val fields = linkedMapOf<String, Any?>("session" to session, "options" to version)
        flags?.let {
            fields["flags"] = it
            if (useCount && wave != null && use != null) {
                fields["wave"] = wave
                fields["use"] = use
            }
        }
        return post("session/rules", fields, limits.session, stopped) { a -> Answers.ruled(a).also { whole(it.rules) } }
    }

    /** From a service with [stays] a line of the rules without their set is no answer: the panel would mark rules that do not count any more. */
    private fun whole(rules: Rules?) {
        if (stays && rules != null && rules.flags == null) throw Broken("the answer does not say the whole set of the rules")
    }

    fun start(s: Settings, stopped: () -> Boolean = NEVER): Started {
        packing.forget() // a new session of the service has no picture
        val fields = linkedMapOf<String, Any?>("mode" to "preview", "stage" to s.stage, "flags" to s.flags, "arena" to s.arena, "use_team_ignores" to s.useTeamIgnores)
        s.team?.let { fields["team"] = it }
        s.hpFloor?.let { fields["hp_floor"] = it }
        s.speed?.let { fields["speed"] = it }
        if (!s.enemyRead) fields["enemy_read"] = false // only OFF is said. ON is what each service does by itself, also one from before the switch, which would refuse the field
        if (stays) fields[STAYS] = true
        if (turned) fields[TURNED] = true
        if (long) fields[LONG] = true
        val started = try {
            post("session/start", fields, limits.session, stopped) { a -> Answers.started(a, listed, s.enemyRead).also { whole(it.rules) } }
        } catch (f: Fault) {
            if (s.enemyRead || f.kind != Fault.Kind.REJECTED || f.text != OLD_SERVICE) throw f
            throw Fault(f.kind, "no_enemy_read", "This PC service has no switch Enemy read: switch it ON on the settings screen, or start the new service")
        }
        session = started.session
        packing.started()
        return started
    }

    fun stop() = post("session/stop", mapOf("session" to session), limits.session, NEVER) { }

    fun wave(step: WaveStep, mode: String, frame: Frame?, stopped: () -> Boolean = NEVER): Stepped {
        val fields = linkedMapOf<String, Any?>("session" to session, "step" to if (step.next) "next" else "same", "mode" to mode)
        step.flags?.let { fields["flags"] = it }
        step.iconRead?.let { fields["icon_read"] = it }
        step.defender?.let { fields["defender"] = it }
        frame?.let { fields["device"] = device(it) }
        return post("session/wave", fields, if (frame == null) limits.session else limits.read, stopped, listOfNotNull(frame)) { a -> Answers.stepped(a, listed).also { whole(it.rules) } }
    }

    /** A plan on new [frames], or the wish of the service for more frames. Exactly one of the two is not null. */
    fun plan(frames: List<Frame>, unseen: Boolean = false, stopped: () -> Boolean = NEVER): Pair<Plan?, Need?> =
        plan(mapOf("session" to session, "device" to device(frames.last())) + word(unseen), frames, null, stopped)

    /** The field of a `plan` and of a `confirm` for a move that nobody looks at. Only true is said: each other request is the one of before. */
    private fun word(unseen: Boolean): Map<String, Any?> = if (unseen && strict) mapOf(UNSEEN to true) else emptyMap()

    /**
     * A plan on the frame [named] that the service has. [exclude]: the plans that the user refused on this board.
     * [cells]: the WHOLE set of the runes that the owner set on that picture (empty: none any more). Null: the request says nothing about them, as before work order 162.
     */
    fun plan(named: String, device: Device, exclude: List<String>, stopped: () -> Boolean = NEVER, cells: List<SetCell>? = null): Pair<Plan?, Need?> {
        check(cells == null || board) { "this service takes no runes of the owner" } // a fault of the app: nothing is sent
        val fields = linkedMapOf<String, Any?>("session" to session, "device" to device(device), "frame" to named)
        if (exclude.isNotEmpty()) fields["exclude"] = exclude
        cells?.let { fields["cells"] = Reading.wire(it) }
        return plan(fields, emptyList(), named, stopped)
    }

    private fun plan(fields: Map<String, Any?>, frames: List<Frame>, named: String?, stopped: () -> Boolean): Pair<Plan?, Need?> =
        post("plan", fields, limits.plan, stopped, frames) { a ->
            val need = Answers.need(a)
            (if (need == null) Answers.plan(a, named, listed, board).also { whole(it.rules) } else null) to need
        }

    fun ticket(plan: String, stopped: () -> Boolean = NEVER): String =
        post("ticket", mapOf("session" to session, "plan" to plan), limits.ticket, stopped) { it.text("ticket").ifBlank { throw Broken("`ticket` is empty") } }

    /** Returns only for `go: true`. */
    fun confirm(plan: String, ticket: String, frame: Frame, capturedMsAgo: Long, unseen: Boolean = false, stopped: () -> Boolean = NEVER): Go {
        val fields = mapOf("session" to session, "plan" to plan, "ticket" to ticket, "device" to device(frame), "captured_ms_ago" to capturedMsAgo) + word(unseen)
        return post("confirm", fields, limits.confirm, stopped, listOf(frame), Answers::go)
    }

    /** [touch]: `sent`, `not_sent` (no event was injected; no frame) or `uncertain`. */
    fun result(plan: String, touch: String, downToUpMs: Long?, frame: Frame?, stopped: () -> Boolean = NEVER): Judged {
        val fields = linkedMapOf<String, Any?>("session" to session, "plan" to plan, "touch" to touch)
        downToUpMs?.let { fields["down_to_up_ms"] = it }
        return post("result", fields, limits.result, stopped, listOfNotNull(frame)) { a -> Answers.judged(a, listed, played = touch != "not_sent").also { whole(it.rules) } }
    }

    /** The entry of a picture in the request, and its bytes. The format and the stamp are those of the capture: nothing here makes one up. */
    private fun wire(f: Frame): Wired {
        val format = f.format ?: throw Fault(Fault.Kind.PHONE, "no_format", "The picture does not say how it was made")
        return packing.wire(f, format, f.takenMs * NS_IN_MS)
    }

    private fun device(f: Frame) = device(f.device)

    private fun device(d: Device) = mapOf("awake" to d.awake, "game_foreground" to d.gameForeground, "display" to d.display)

    /**
     * One request. The exchange runs on its own thread, and this thread waits for it with a limit for the WHOLE call: the time-outs of the platform count for each read only, and a write has none.
     * After the limit the connection is cut and nobody looks at the exchange again: an answer that comes later has no reader.
     */
    private fun <T> post(call: String, fields: Map<String, Any?>, limit: Int, stopped: () -> Boolean, frames: List<Frame> = emptyList(), read: (Fields) -> T): T {
        val wired = frames.map(::wire)
        val line = (Json.write(if (frames.isEmpty()) fields else fields + ("frames" to wired.map { it.head })) + "\n").toByteArray()
        if (line.size > MAX_JSON) throw Fault(Fault.Kind.REJECTED, "too_long", "The text of the request is too long")
        var known = false // an answer with the status 200 came, and it said which pictures the service has
        val exchange = Exchange(call, listOf(line) + wired.map { it.body }, limits.connect + limit)
        try {
            return wait(exchange, call, limit, stopped) { reply ->
                val seen = { a: Fields ->
                    packing.answered(frames, a.textsOrNull("frame_ids"), a.fieldsOrNull("refused")?.textOrNull("code"))
                    known = true
                }
                answer(reply, seen, read)
            }
        } finally { // after the cut of [wait]
            when {
                known -> Unit
                exchange.heard -> packing.forget() // an answer came, or its first part, and it is not usable (another status, a broken text): nobody on the phone knows what the service is and what it has
                exchange.left -> packing.lost(frames) // no answer: the service can have read the pictures. The bases that it surely has stay
                else -> Unit // the request never left the phone (no connection): the service has what it had
            }
        }
    }

    /**
     * One request without a body (`GET /v1/health`, `GET /v1/options`), with the limit of a session call for the whole call. It sends no picture and says nothing about one: what the service
     * has of the pictures ([Packing]) is not changed by it, whatever its end is.
     */
    private fun <T> get(call: String, stopped: () -> Boolean, read: (Fields) -> T): T =
        wait(Exchange(call, null, limits.connect + limits.session), call, limits.session, stopped) { reply -> answer(reply, {}, read) }

    /** Runs [exchange] on its own thread and waits for it with the limit for the WHOLE call; [then] reads the reply. When this returns or throws, nobody looks at the exchange again. */
    private fun <T> wait(exchange: Exchange, call: String, limit: Int, stopped: () -> Boolean, then: (Reply) -> T): T {
        val task = FutureTask { exchange.run() }
        val until = System.nanoTime() + (limits.connect + limit) * 1_000_000L
        thread(isDaemon = true, name = "bridge $call") { task.run() }
        try {
            while (true) {
                if (stopped()) throw Fault(Fault.Kind.STOPPED, "stopped", "Stopped")
                val left = until - System.nanoTime()
                if (left <= 0) throw silent(call)
                try {
                    return then(task.get(minOf(left, POLL_NS), TimeUnit.NANOSECONDS))
                } catch (_: TimeoutException) {
                    // still waiting
                }
            }
        } catch (e: ExecutionException) {
            if (e.cause is Broken) throw broken(e.cause!!.message)
            if (e.cause is SocketTimeoutException) throw silent(call) // no connection in time
            throw Fault(Fault.Kind.LOST, "no_connection", "No connection to the PC ($call)")
        } finally {
            if (!task.isDone) exchange.cut()
        }
    }

    private fun silent(call: String) = Fault(Fault.Kind.LOST, "timeout", "The PC does not answer ($call)")

    private fun broken(why: String?) = Fault(Fault.Kind.LOST, "broken_answer", "The answer of the PC is not valid: $why")

    /** [seen] gets each answer with the status 200 before anything else reads it, also a refusal. */
    private fun <T> answer(reply: Reply, seen: (Fields) -> Unit, read: (Fields) -> T): T {
        try {
            if (reply.status == 401) throw Fault(Fault.Kind.REJECTED, "token", "The PC refuses the token")
            val text = try {
                Charsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(reply.body)).toString()
            } catch (_: CharacterCodingException) {
                throw Broken("no UTF-8")
            }
            val a = Fields.of(Json.parse(text), "answer")
            if (reply.status == 200) seen(a)
            if (reply.status != 200) {
                val said = short(a.textOrNull("error") ?: "status ${reply.status}")
                throw if (reply.status in 400..499) Fault(Fault.Kind.REJECTED, "status_${reply.status}", said) else Fault(Fault.Kind.LOST, "status_${reply.status}", said)
            }
            a.fieldsOrNull("refused")?.let { r ->
                val text = r.text("text")
                throw Fault(
                    Fault.Kind.REFUSED, r.text("code"), short(text), r.text("again"), r.texts("cells").map(Cell::of), Answers.enemy(r.text("code"), text), Answers.phone(r), Answers.again(a),
                    if (listed) Answers.rules(a) else null, if (board) Answers.reading(a) else null,
                )
            }
            return read(a)
        } catch (e: Broken) {
            throw broken(e.message)
        }
    }

    private class Reply(val status: Int, val body: ByteArray)

    /** [parts]: the body of a `POST`; null: a `GET`, which has none. */
    private inner class Exchange(private val call: String, private val parts: List<ByteArray>?, private val limit: Int) {
        @Volatile private var connection: HttpURLConnection? = null
        private var cut = false // read and written under the lock of this exchange, as [left]

        /** The status line of an answer came. */
        @Volatile var heard = false
            private set

        /** The request is on its way, or a part of it. When this is false after [cut] or after the end of [run], no byte of the request left the phone, and none will. */
        @get:Synchronized
        var left = false
            private set

        /** On its own thread: when the head of the answer came and the body stops, `disconnect` waits behind the reader (seen on the JVM). Nobody reads the exchange after this. */
        fun cut() {
            synchronized(this) { cut = true }
            thread(isDaemon = true, name = "bridge cut") { connection?.disconnect() }.join(CUT_MS)
        }

        fun run(): Reply {
            val c = URL("http", server.host, server.port, "/v1/$call").openConnection(Proxy.NO_PROXY) as HttpURLConnection
            connection = c
            c.requestMethod = if (parts == null) "GET" else "POST"
            c.doOutput = parts != null
            c.useCaches = false
            c.instanceFollowRedirects = false
            c.connectTimeout = limits.connect
            c.readTimeout = 2 * limit // for each read; `post` counts the whole call and cuts first
            c.setRequestProperty("X-Bridge-Token", server.token)
            if (parts != null) {
                c.setRequestProperty("Content-Type", "application/octet-stream")
                c.setFixedLengthStreamingMode(parts.sumOf { it.size.toLong() }) // also: the platform cannot send such a request a second time by itself
            }
            c.connect()
            synchronized(this) {
                if (cut) throw IOException("cut")
                left = true // from here on the service can get the request
            }
            if (parts != null) c.outputStream.use { out -> parts.forEach(out::write) }
            val status = c.responseCode
            heard = true
            val stream = (if (status < 400) c.inputStream else c.errorStream) ?: return Reply(status, ByteArray(0)) // the JVM keeps the body of a 401
            val body = stream.use { input ->
                val out = java.io.ByteArrayOutputStream()
                val part = ByteArray(16_384)
                while (true) {
                    val n = input.read(part)
                    if (n < 0) break
                    out.write(part, 0, n)
                    if (out.size() > MAX_ANSWER) {
                        c.disconnect()
                        throw Broken("it is too long")
                    }
                }
                out.toByteArray()
            }
            if (c.contentLengthLong != body.size.toLong()) throw Broken("it is not complete")
            return Reply(status, body)
        }
    }

    private companion object {
        val NEVER = { false }
        const val MAX_JSON = 16_384
        const val MAX_ANSWER = 1_000_000
        const val POLL_NS = 50_000_000L
        const val NS_IN_MS = 1_000_000L
        const val CUT_MS = 500L
        const val MAX_TEXT = 300
        const val FOR_APP = "In the app: "
        const val FEATURE = "options" // `features` of `health` (DESIGN-OPTIONS, section 4.2)
        const val BOARD = "board" // the same list (PROTOCOL-NOTES-BOARD, section 1)
        const val STAYS = "twos_stay" // the same list, the query of `options` and the field of `session/start` (bridge/PROTOCOL.md, "2消 for the battle or for one turn")
        const val TURNED = "turned_runes" // the same three places (bridge/PROTOCOL.md, "轉化 in the panel")
        const val LONG = "long_list" // the same three places (work order 178)
        const val USE_COUNT = "use_count" // `features` of `health` (issue #138): `wave` and `use` beside `flags` in `session/rules`
        const val UNSEEN = "nobody_looks" // the same list, and the field of `plan` and `confirm` (bridge/PROTOCOL.md, 'The switch "no Go" of the app')
        const val OLD_SERVICE = "unknown field: enemy_read" // bridge/server.py, `parse`: the 400 of a service from before the switch Enemy read (work order 159)

        /** A long text starts with its part for the app, when it has one: the service puts it last, behind the commands of the PC. */
        fun short(text: String): String {
            val all = text.trim()
            if (all.length <= MAX_TEXT) return all
            val at = all.indexOf(FOR_APP)
            return (if (at < 0) all else all.substring(at) + " " + all.take(at)).take(MAX_TEXT - 1) + "…"
        }
    }
}
