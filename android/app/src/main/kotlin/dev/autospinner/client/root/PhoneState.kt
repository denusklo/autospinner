package dev.autospinner.client.root

import dev.autospinner.client.net.Device

/** The three questions of `drag.py` before a capture (`device_ready`, `capture_ready`), with the same commands and the same patterns. What cannot be read counts as "no". */
class PhoneState(private val programs: Programs) {
    fun read() = Device(
        awake = AWAKE in dump("power"),
        gameForeground = dump("window").lineSequence().any { "mCurrentFocus" in it && GAME in it },
        display = display(dump("window", "displays")),
    )

    private fun dump(vararg what: String) = programs.output(listOf(DUMPSYS, *what), MOST_BYTES, LIMIT_MS, toEnd = true)?.decodeToString().orEmpty()

    companion object {
        const val LIMIT_MS = 1_500L
        const val DUMPSYS = Recorder.SYSTEM + "dumpsys"
        private const val MOST_BYTES = 4 shl 20
        private val AWAKE = Regex("""\bmWakefulness=Awake\b""")
        private val GAME = Regex("""\scom\.madhead\.tos\.zh/""")
        private val DISPLAY = Regex("""(?m)^\s*Display: mDisplayId=(\d+)\b""")
        private val CURRENT = Regex("""\bcur=(\d+x\d+)\b""")

        /** The current size of the primary display, when the text names exactly one. */
        internal fun display(text: String): String {
            val heads = DISPLAY.findAll(text).toList()
            val primary = heads.indices.filter { heads[it].groupValues[1] == "0" }.map { text.substring(heads[it].range.last + 1, heads.getOrNull(it + 1)?.range?.first ?: text.length) }
            return primary.singleOrNull()?.let { CURRENT.findAll(it).toList().singleOrNull() }?.groupValues?.get(1) ?: "unknown"
        }
    }
}
