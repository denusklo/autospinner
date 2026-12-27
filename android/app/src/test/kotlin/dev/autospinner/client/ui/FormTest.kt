package dev.autospinner.client.ui

import dev.autospinner.client.net.Server
import dev.autospinner.client.net.TOKEN
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.net.InetAddress
import java.net.ServerSocket
import kotlin.concurrent.thread

class FormTest {
    private fun form(host: String = "192.168.1.5", port: String = "8765", token: String = TOKEN, team: String = "", stage: String = "") = Form(host, port, token, team, stage)

    @Test
    fun `only a private or a VPN address, in the ranges that the text names`() {
        for (good in listOf("10.0", "10.255", "172.16", "172.31", "192.168", "100.64", "100.127", "127.0").map { "$it.0.1" }) assertNull(good, form(good).problem())
        for (bad in listOf("8.8", "172.15", "172.32", "192.169", "100.63", "100.128", "169.254", "10.256").map { "$it.0.1" } + listOf("", "0.0.0.0", "example.com", "my-pc", "10.0.0", "010.0.0.1", "10.0.0.1/x", "10.0.0.1:80", "::1", "10.0.0.1@example.com")) {
            val text = form(bad).problem()!!
            assertTrue(text, text.contains(Form.RANGES))
            if (bad.isNotEmpty()) assertFalse("the text repeats what was typed", bad in text)
        }
    }

    @Test
    fun `the port, the token, the team and the stage`() {
        for (bad in listOf("", "0", "65536", "-1", "x", "80 80")) assertTrue(bad, form(port = bad).problem()!!.contains("port"))
        for (bad in listOf("", "short", TOKEN + " ", TOKEN + "é", "a".repeat(129))) assertTrue(form(token = bad).problem()!!.startsWith("The token has"))
        for (bad in listOf("Water", "-a", "a b", "a".repeat(49))) assertTrue(form(team = bad).problem()!!.startsWith("The team"))
        assertNull(form(team = "water-1", stage = "x".repeat(200)).problem())
        assertTrue(form(stage = "x".repeat(201)).problem()!!.startsWith("The stage"))
    }

    @Test
    fun `no text shows the token or the address`() {
        val f = form(token = "secret-secret-secret-secret!", host = "203.0.113.9")
        assertFalse("$f ${f.problem()} ${form(token = "secret-secret-secret-secret!").problem()}".let { "secret" in it || "203.0" in it })
    }

    @Test
    fun `the settings of a session - fast is the default, and an empty team is no team`() {
        assertTrue(Form().fast)
        val s = form(stage = "tower 3").settings()
        assertEquals(listOf(null, "tower 3", "fast"), listOf(s.team, s.stage, s.speed))
        assertEquals("full", form(team = "a").withSpeed(false).settings().speed)
        assertEquals("a", form(team = "a").withSpeed(false).settings().team)
    }

    @Test
    fun `NO TOUCH is on until the user switches it off, and the switches of a running overlay are kept`() {
        assertTrue("a fresh install", Form().noTouch)
        assertTrue(Form("10.0.0.1", "1", TOKEN).noTouch)
        val armed = Form("10.0.0.1", "1", TOKEN, fast = false, noTouch = false)
        assertFalse(armed.withSpeed(true).noTouch)
        assertTrue(Form().withSpeed(false).noTouch)
        val typed = Form("192.168.1.5", "2", TOKEN, "t", "s", fast = true, noTouch = true).withSwitchesOf(armed)
        assertEquals(listOf("192.168.1.5", "2", "t", "s", false, false), listOf(typed.host, typed.port, typed.team, typed.stage, typed.fast, typed.noTouch))
    }

    @Test
    fun `Enemy read is on until the user switches it off, it goes into the settings of the session, and the switches of a running overlay are kept`() {
        assertTrue("a fresh install", Form().enemyRead)
        assertTrue(Form("10.0.0.1", "1", TOKEN, noTouch = false).settings().enemyRead)
        val off = Form("10.0.0.1", "1", TOKEN, enemyRead = false)
        assertFalse(off.settings().enemyRead)
        assertEquals("the two switches do not touch each other", listOf(true, false), listOf(off.noTouch, off.enemyRead))
        assertFalse(off.withSpeed(false).enemyRead)
        assertTrue(Form().withSpeed(false).enemyRead)
        assertFalse("the box of the screen is old: the overlay that runs has OFF", Form("192.168.1.5", "2", TOKEN).withSwitchesOf(off).enemyRead)
        assertTrue(off.withSwitchesOf(Form()).enemyRead)
    }

    /** One answer of a small HTTP server, and the request that it got. */
    private fun health(answer: String): Pair<String, String> {
        ServerSocket(0, 5, InetAddress.getByName("127.0.0.1")).use { server ->
            var request = ""
            val worker = thread(isDaemon = true) {
                server.accept().use { s ->
                    val input = s.getInputStream().bufferedReader()
                    request = generateSequence { input.readLine().takeIf { !it.isNullOrEmpty() } }.joinToString("\n")
                    s.getOutputStream().write(answer.toByteArray())
                }
            }
            val said = Health.check(Server("127.0.0.1", server.localPort, TOKEN), 20_000)
            worker.join()
            return said to request
        }
    }

    private fun http(status: Int, body: String) = "HTTP/1.1 $status X\r\nContent-Length: ${body.length}\r\nConnection: close\r\n\r\n$body"

    @Test
    fun `test connection`() {
        val (said, request) = health(http(200, """{"service": "bridge", "protocol": 1}"""))
        assertEquals(Health.GOOD, said)
        assertTrue(request, request.startsWith("GET /v1/health HTTP/1.1"))
        assertTrue(request.lines().any { it.orEmpty().equals("X-Bridge-Token: $TOKEN", ignoreCase = true) })
        assertEquals("The PC refuses the token", health(http(401, """{"error":"token"}""")).first)
        assertEquals("The PC service has another version than the app", health(http(200, """{"service": "bridge", "protocol": 2}""")).first)
        for (other in listOf(http(200, "<html>"), http(200, "{}"), http(404, "no"), http(200, """{"service": "x", "protocol": 1}""")))
            assertEquals("Another program answers at this address", health(other).first)
        val port = ServerSocket(0).use { it.localPort }
        assertEquals("No connection to the PC", Health.check(Server("127.0.0.1", port, TOKEN)))
    }

    @Test
    fun `root - given, denied, missing`() {
        val java = System.getProperty("java.home")!! + "/bin/java"
        assertEquals("denied", Root.ask(listOf(java, "-version"), 60)) // it ends well, but does not say 0
        assertEquals("denied", Root.ask(listOf(java, "--no-such-option"), 60))
        assertEquals("su is missing", Root.ask(listOf("no-such-program-su")))
    }
}
