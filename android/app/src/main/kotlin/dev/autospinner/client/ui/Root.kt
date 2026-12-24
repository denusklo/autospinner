package dev.autospinner.client.ui

import java.io.File
import java.io.IOException
import java.util.concurrent.TimeUnit

/** What the settings screen says about root. The helper has its own start. */
object Root {
    fun isThere() = System.getenv("PATH").orEmpty().split(':').any { File(it, "su").exists() }

    /** Asks for root one time, and waits for the answer of the user. */
    fun ask(command: List<String> = listOf("su", "-c", "id -u"), limitS: Long = 30): String {
        val su = try {
            ProcessBuilder(command).redirectErrorStream(true).start()
        } catch (_: IOException) {
            return "su is missing"
        }
        su.outputStream.close()
        if (!su.waitFor(limitS, TimeUnit.SECONDS)) {
            su.destroy() // our own child, by its handle
            return "no answer"
        }
        return if (su.exitValue() == 0 && su.inputStream.bufferedReader().readText().trim() == "0") "given" else "denied"
    }
}
