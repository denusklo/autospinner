package dev.autospinner.client.ui

import dev.autospinner.client.net.Server
import dev.autospinner.client.net.Settings

/**
 * What the user types on the settings screen, as text. [toString] never shows the address or the token.
 * [noTouch]: the app does everything except the touch. It is ON until the user switches it off: a fresh install never moves a rune.
 * [enemyRead]: the switch Enemy read (work order 159). It is ON until the user switches it off: the PC asks about the enemy icon. OFF: the user reads the enemy and sets the rules himself.
 */
class Form(
    val host: String = "", val port: String = "8765", val token: String = "", val team: String = "", val stage: String = "", val fast: Boolean = true, val noTouch: Boolean = true,
    val enemyRead: Boolean = true,
) {
    /** The first thing that is wrong, for the user, or null. No text repeats what was typed. */
    fun problem(): String? = when {
        !near() -> "The PC address must be $RANGES, with a port from 1 to 65535"
        !TOKEN.matches(token) -> "The token has 24 to 128 letters, digits, - or _"
        team.isNotEmpty() && !TEAM.matches(team) -> "The team is the ID of a team profile: small letters, digits and -"
        stage.length > 200 -> "The stage text is longer than 200 characters"
        else -> null
    }

    /** The rule for the address is the one of [Server]. This class only asks it. */
    private fun near() = try {
        Server(host, port.toInt(), "-".repeat(24)).port > 0
    } catch (_: IllegalArgumentException) { // also: the port is no number
        false
    }

    /** Only when there is no [problem]. */
    fun server() = Server(host, port.toInt(), token)

    fun settings() = Settings(team = team.ifEmpty { null }, stage = stage, speed = if (fast) "fast" else "full", enemyRead = enemyRead)

    fun withSpeed(fast: Boolean) = Form(host, port, token, team, stage, fast, noTouch, enemyRead)

    /** The typed texts of this form with the three switches of [other]: while the overlay runs, the switches belong to it. */
    fun withSwitchesOf(other: Form) = Form(host, port, token, team, stage, other.fast, other.noTouch, other.enemyRead)

    override fun toString() = "Form"

    companion object {
        const val RANGES = "10.x.x.x, 172.16-31.x.x, 192.168.x.x, 100.64-127.x.x (VPN) or 127.x.x.x"
        private val TOKEN = Regex("[A-Za-z0-9_-]{24,128}")
        private val TEAM = Regex("[a-z0-9][a-z0-9-]{0,47}") // bridge/core.py, `start`
    }
}
