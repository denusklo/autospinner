package dev.autospinner.client.ui

import dev.autospinner.client.net.Fields
import dev.autospinner.client.net.Json
import dev.autospinner.client.net.Server
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL

/** "Test connection": `GET /v1/health`. It starts no session. */
object Health {
    /** The result for the user, without the address and the token. It blocks some seconds. */
    fun check(server: Server, limitMs: Int = 3_000): String {
        val c = URL("http", server.host, server.port, "/v1/health").openConnection(Proxy.NO_PROXY) as HttpURLConnection
        try {
            c.connectTimeout = limitMs
            c.readTimeout = limitMs
            c.instanceFollowRedirects = false
            c.setRequestProperty("X-Bridge-Token", server.token)
            if (c.responseCode == 401) return "The PC refuses the token"
            if (c.responseCode != 200 || c.contentLength !in 2..1_000) return OTHER
            val a = Fields.of(Json.parse(c.inputStream.use { it.readBytes() }.decodeToString()), "answer")
            return if (a.text("service") != "bridge") OTHER else if (a.int("protocol") != 1) "The PC service has another version than the app" else GOOD
        } catch (_: java.io.IOException) {
            return "No connection to the PC"
        } catch (_: Exception) { // no JSON, or other fields
            return OTHER
        } finally {
            c.disconnect()
        }
    }

    const val GOOD = "Connected: the PC service answers"
    private const val OTHER = "Another program answers at this address"
}
