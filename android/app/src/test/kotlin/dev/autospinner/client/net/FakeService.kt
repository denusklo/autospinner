package dev.autospinner.client.net

import java.io.Closeable
import java.io.InputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.Collections
import java.util.concurrent.CountDownLatch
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
 * A small HTTP service on 127.0.0.1. [act] says what happens to request number i (from 0). It keeps every request.
 * [dieBeforeBody]: the number of the request whose connection closes when only its head was read.
 */
class FakeService(private val dieBeforeBody: Int = -1, private val act: (Int, Request) -> Act) : Closeable {
    @Volatile private var server = ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"))
    private val at = server.localPort
    private val sockets = Collections.synchronizedList(ArrayList<Socket>())
    private val heads = java.util.concurrent.atomic.AtomicInteger()
    val seen: MutableList<Request> = Collections.synchronizedList(ArrayList())
    val port get() = at
    val calls get() = synchronized(seen) { seen.map { it.call } }

    /** Set by a [Act.Late] answer after its last byte was written, or refused by the closed connection. */
    val lateDone = CountDownLatch(1)

    init {
        listen(server)
    }

    /** Nobody listens on the port any more, and every connection is closed: a call gets no connection. [up] opens the same port again. */
    fun down() = close()

    fun up() {
        server = ServerSocket(at, 50, InetAddress.getByName("127.0.0.1"))
        listen(server)
    }

    private fun listen(server: ServerSocket) {
        thread(isDaemon = true) {
            try {
                while (true) {
                    val socket = server.accept()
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
            val out = socket.getOutputStream()
            fun send(status: Int, text: String, part: Int = Int.MAX_VALUE) {
                val data = text.toByteArray()
                val all = "HTTP/1.1 $status X\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: ${data.size}\r\n\r\n".toByteArray() + data
                out.write(all, 0, if (part == Int.MAX_VALUE) all.size else all.size - data.size + part)
                out.flush()
            }
            when (val what = act(i, request)) {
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

    override fun close() {
        server.close()
        synchronized(sockets) { sockets.forEach(Socket::close) }
    }

    companion object {
        /** Limits that a busy machine does not reach: the tests that need a time-out set a short one for ONE call. */
        val SLOW = Limits(20_000, 20_000, 20_000, 20_000, 20_000, 20_000)
    }
}
