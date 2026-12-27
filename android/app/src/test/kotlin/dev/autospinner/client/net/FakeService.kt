package dev.autospinner.client.net

import java.io.Closeable
import java.io.InputStream
import java.lang.reflect.Method
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.Proxy
import java.net.ServerSocket
import java.net.Socket
import java.net.URL
import java.util.Collections
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.atomic.AtomicInteger
import kotlin.concurrent.thread

const val TOKEN = "test-token-xxxxxxxxxxxxxxxxxxxxx"

/** One line of a recorded conversation with the real service (../../../../../../record/record_answers.py). [answer] is its text. */
class Row(val call: String, val request: Map<String, Any?>, val frames: Int, val status: Int, val answer: String) {
    fun with(answer: String) = Row(call, request, frames, status, answer)
    fun replace(old: String, new: String) = with(answer.replace(old, new).also { check(it != answer) { "`$old` is not in the answer of $call" } })
    val fields get() = Fields.of(Json.parse(answer), "answer")
}

private val read = java.util.concurrent.ConcurrentHashMap<String, List<Row>>()

fun recorded(name: String): List<Row> = read.getOrPut(name) { rows(name) }

@Suppress("UNCHECKED_CAST")
private fun rows(name: String): List<Row> = Row::class.java.getResourceAsStream("/bridge/$name.jsonl")!!.reader().readLines().map { line ->
    val row = Json.parse(line) as Map<String, Any?>
    Row(row["call"] as String, row["request"] as Map<String, Any?>, (row["frames"] as Long).toInt(), (row["status"] as Long).toInt(), line.substringAfter(", \"answer\": ").dropLast(1))
}

/** What came in: the fields without `frames`, whose entries are [heads]. [connection]: 1 for the first connection, and so on. */
class Request(val call: String, val fields: Map<String, Any?>, val heads: List<Map<String, Any?>>, val frames: List<ByteArray>, val connection: Int, val token: String?)

sealed class Act {
    class Answer(val status: Int, val body: String) : Act()

    /** The answer comes when [release] opens: the caller has given up before. */
    class Late(val body: String, val release: CountDownLatch) : Act()

    /** The request came, and nothing is ever said. */
    object Silence : Act()

    /** The service dies after the request. */
    object Die : Act()

    /** The service dies in the middle of its answer. */
    class DieInAnswer(val body: String) : Act()

    /** The head and half of the body come, then nothing more. [sent] opens after that half. */
    class StopInAnswer(val body: String, val sent: CountDownLatch) : Act()
}

/**
 * How many connections the test can open to its services. For a test that needs more than [FakeService.MOST]. It is read from the function with @Test that MAKES the service (the function is on the
 * stack of the thread at that moment). A service that is made in another place (a function with @Before, a field of the test class, another thread) does not see it: see [FakeService].
 */
annotation class Connections(val most: Int)

/** The connections of each test so far, to all its services. */
private val opened = ConcurrentHashMap<Method, AtomicInteger>()

/** The test on a stack: its function with @Test, or null. */
private fun testOn(stack: Array<StackTraceElement>) = stack.reversed().filter { it.className.startsWith("dev.autospinner.") }.firstNotNullOfOrNull { frame ->
    Class.forName(frame.className).declaredMethods.firstOrNull { it.name == frame.methodName && it.isAnnotationPresent(org.junit.Test::class.java) }
}

/**
 * A small HTTP service on 127.0.0.1. [act] says what happens to request number i (from 0). It keeps every request.
 * [dieBeforeBody]: the number of the request whose connection closes when only its head was read.
 *
 * The calls without a body (`GET /v1/health`, `GET /v1/options`; work order 153) are apart from these numbers, so that a recorded conversation keeps its order: [get] answers them, and
 * [asked] keeps their names. Without [get] the service is one from before the list of options: its `health` has no `features`, and it has no call `options`.
 *
 * One test can open [MOST] connections here, to all its services together, or the number of its [Connections] (work order 151). A closed connection keeps a port of the machine for 30 s, and a machine
 * has 16,384 of them for all programs. On 2026-12-25 one test with the app in a loop used them all: for minutes no program on that machine could open a connection. With one connection more the test
 * fails at once ([tooMany]).
 *
 * "One test" is the function with @Test on the stack of the thread that MAKES the service (review 151, L2). So make each service inside its test function, as all tests do today. Two edges:
 * - A service that is made outside of such a function (@Before, a field of the test class, another thread) has a bound of its own, [MOST] for each service. [Connections] of the test is not read, and
 *   the thread of the test gets no interrupt. The ports are safe also then: the service closes.
 * - The count of a function is never set back. A test function that runs two times in one process (parameters, a test that a class inherits) adds to the same count.
 */
class FakeService(private val dieBeforeBody: Int = -1, private val get: (String) -> Act = OLD, private val act: (Int, Request) -> Act) : Closeable {
    @Volatile private var server = ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"))
    private val at = server.localPort
    private val sockets = Collections.synchronizedList(ArrayList<Socket>())
    private val heads = AtomicInteger()
    val seen: MutableList<Request> = Collections.synchronizedList(ArrayList())

    /** The calls without a body, in their order: `health`, `options`. */
    val asked: MutableList<String> = Collections.synchronizedList(ArrayList())
    val port get() = at
    val calls get() = synchronized(seen) { seen.map { it.call } }

    /** Set by a [Act.Late] answer after its last byte was written, or refused by the closed connection. */
    val lateDone = CountDownLatch(1)

    private val tester = Thread.currentThread()
    private val test = testOn(tester.stackTrace)
    private val connections = test?.let { opened.getOrPut(it, ::AtomicInteger) } ?: AtomicInteger()
    private val most = test?.getAnnotation(Connections::class.java)?.most ?: MOST
    private var loop: AssertionError? = null // only with the lock of this service
    @Volatile private var told = false // the test knows of the loop
    private val quiet = CountDownLatch(1) // no interrupt comes any more

    init {
        listen(server)
    }

    /** Nobody listens on the port any more, and every connection is closed: a call gets no connection. [up] opens the same port again. */
    fun down() = synchronized(this) { shut() }

    fun up() {
        server = ServerSocket(at, 50, InetAddress.getByName("127.0.0.1"))
        listen(server)
    }

    private fun listen(server: ServerSocket) {
        thread(isDaemon = true) {
            try {
                while (true) {
                    val socket = server.accept()
                    if (connections.incrementAndGet() > most) return@thread tooMany(socket)
                    sockets += socket
                    val number = sockets.size
                    thread(isDaemon = true) {
                        try {
                            socket.use { serve(it, number) }
                        } catch (_: Exception) {
                            // the client went away
                        }
                    }
                }
            } catch (_: Exception) {
                // closed
            }
        }
    }

    fun bridge(limits: Limits = SLOW) = Bridge(Server("127.0.0.1", port, TOKEN), limits)

    private fun serve(socket: Socket, connection: Int) {
        socket.tcpNoDelay = true
        val input = socket.getInputStream().buffered()
        while (true) {
            val head = head(input) ?: return
            val headers = head.drop(1).associate { it.substringBefore(':').lowercase() to it.substringAfter(':').trim() }
            val out = socket.getOutputStream()
            fun send(status: Int, text: String, part: Int = Int.MAX_VALUE) {
                val data = text.toByteArray()
                val all = "HTTP/1.1 $status X\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: ${data.size}\r\n\r\n".toByteArray() + data
                out.write(all, 0, if (part == Int.MAX_VALUE) all.size else all.size - data.size + part)
                out.flush()
            }
            val what = if (head[0].startsWith("GET ")) {
                check(headers["x-bridge-token"] == TOKEN) { "a call without the token" }
                head[0].split(' ')[1].removePrefix("/v1/").let { name ->
                    asked += name
                    get(name)
                }
            } else {
                if (heads.getAndIncrement() == dieBeforeBody) return
                val body = input.readNBytes(headers["content-length"]!!.toInt())
                val end = body.indexOf('\n'.code.toByte())
                @Suppress("UNCHECKED_CAST")
                val fields = Json.parse(String(body, 0, end)) as Map<String, Any?>
                var at = end + 1
                @Suppress("UNCHECKED_CAST")
                val heads = (fields["frames"] as? List<Map<String, Any?>>).orEmpty()
                val frames = heads.map { head -> body.copyOfRange(at, at + (head["bytes"] as Long).toInt()).also { at += it.size } }
                check(at == body.size)
                val request = Request(head[0].split(' ')[1].removePrefix("/v1/"), fields - "frames", heads, frames, connection, headers["x-bridge-token"])
                val i = synchronized(seen) { seen.add(request); seen.size - 1 }
                act(i, request)
            }
            when (what) {
                is Act.Answer -> send(what.status, what.body)
                is Act.Late -> try {
                    what.release.await()
                    send(200, what.body)
                } finally {
                    lateDone.countDown()
                }
                Act.Silence -> CountDownLatch(1).await()
                Act.Die -> return
                is Act.StopInAnswer -> {
                    send(200, what.body, what.body.length / 2)
                    what.sent.countDown()
                    CountDownLatch(1).await()
                }
                is Act.DieInAnswer -> return send(200, what.body, what.body.length / 2)
            }
        }
    }

    private fun head(input: InputStream): List<String>? {
        val out = StringBuilder()
        while (!out.endsWith("\r\n\r\n")) out.append(input.read().also { if (it < 0) return null }.toChar())
        return out.trim().split("\r\n")
    }

    /**
     * [forGood]: the test has ended, and nobody reads any more. Then a connection ends with a reset. An ordinary end keeps its port for 30 s on the side that closes first, and the tests of the
     * whole app take less than a minute: so nearly all their connections were there at one time, 1,775 of the 2,000 that the second machine permits (issue #189).
     */
    private fun shut(forGood: Boolean = false) {
        server.close()
        synchronized(sockets) {
            for (socket in sockets) {
                if (forGood) runCatching { socket.setSoLinger(true, 0) } // it fails when the connection is closed already
                socket.close()
            }
        }
    }

    /**
     * The platform keeps an ended connection of the app for 5 to 10 s, for a next call that never comes: 454 of them at one time (issue #189). A call to the closed port takes one out of there, and
     * `disconnect` closes it. The platform keeps 5 at most for one port.
     */
    private fun forget() = repeat(minOf(sockets.size, 5)) {
        val call = URL("http", "127.0.0.1", at, "/").openConnection(Proxy.NO_PROXY) as HttpURLConnection
        runCatching { call.connect() } // nobody listens there any more
        call.disconnect()
    }

    /**
     * The app or the test calls in a loop. Nobody gets a connection any more, so no more ports are used. And the test ends: its thread, and each thread that waits in a call of [Bridge], gets an
     * interrupt again and again. A call ends with it, and the state machine closes.
     */
    private fun tooMany(socket: Socket) {
        socket.close()
        synchronized(this) {
            if (server.isClosed) return // the test has ended
            loop = AssertionError("A loop: more than $most connections to the fake service in one test. A test that needs more says so: @Connections(N)")
            shut()
        }
        fun callers() = Thread.getAllStackTraces().filterValues { stack -> stack.any { it.className == Bridge::class.java.name && it.methodName == "wait" } }.keys // `wait`: the one place where each call waits, also `health` and `options`
        val until = System.nanoTime() + 10_000_000_000
        while (!told && testOn(tester.stackTrace) == test && System.nanoTime() < until) {
            (callers() + tester).forEach(Thread::interrupt)
            Thread.sleep(20)
        }
        repeat(20) { // the test waits in [close], so that no thread of it goes on in the loop beside the next test
            callers().forEach(Thread::interrupt)
            Thread.sleep(20)
        }
        quiet.countDown()
    }

    /** Throws when there was a loop ([tooMany]). */
    override fun close() {
        val loop = synchronized(this) { loop.also { shut(forGood = true) } } ?: return forget()
        told = true
        while (quiet.count > 0) {
            try {
                quiet.await()
            } catch (_: InterruptedException) {
                // the last one of [tooMany]
            }
        }
        Thread.interrupted()
        throw loop
    }

    /** As `use` of each Closeable. But a loop is the failure of the test, and not what the test saw because of it. */
    inline fun <T> use(block: (FakeService) -> T): T {
        var seen: Throwable? = null
        try {
            return block(this)
        } catch (e: Throwable) {
            seen = e
            throw e
        } finally {
            closeAfter(seen)
        }
    }

    fun closeAfter(seen: Throwable?) = try {
        close()
    } catch (loop: AssertionError) {
        seen?.let(loop::addSuppressed)
        throw loop
    }

    companion object {
        /** Work order 151: three tests need 82 to 101 connections and say so, each other test needs 32 or less. */
        const val MOST = 60

        /** Limits that a busy machine does not reach: the tests that need a time-out set a short one for ONE call. */
        val SLOW = Limits(20_000, 20_000, 20_000, 20_000, 20_000, 20_000)

        /** `health` of the service of today (bridge/server.py): no `features`. Each other call without a body gets its status 404. */
        const val HEALTH = """{"service": "bridge", "protocol": 1}"""
        val OLD: (String) -> Act = { name -> if (name == "health") Act.Answer(200, HEALTH) else Act.Answer(404, """{"error": "no such call"}""") }

        /** A service with the list [options] (the object `options` of DESIGN-OPTIONS, section 4.2, as JSON text). */
        fun listing(options: String): (String) -> Act = { name ->
            when (name) {
                "health" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": ["options"]}""")
                "options" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "options": $options}""")
                else -> Act.Answer(404, """{"error": "no such call"}""")
            }
        }
    }
}
