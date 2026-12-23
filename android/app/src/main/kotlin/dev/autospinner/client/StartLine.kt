package dev.autospinner.client

/** The text of the start screen. It has no Android class, so a JVM test can call it. */
fun startLine(appName: String, version: String?): String =
    if (version.isNullOrBlank()) appName else "$appName $version"
