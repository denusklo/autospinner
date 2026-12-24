package dev.autospinner.client.ui

import dev.autospinner.client.root.RootHelper
import dev.autospinner.client.test.Box
import dev.autospinner.client.test.KeyTap
import dev.autospinner.client.test.Looks
import dev.autospinner.client.test.TestLog
import dev.autospinner.client.test.Touch
import dev.autospinner.client.test.Whole
import java.io.File

/**
 * The log line for a tap on the key of the test screen that opened nothing. The settings screen shows ONE reason, the first one. The log needs each sign, also those behind the first "no": what a floating
 * window of MIUI reports is not known, and one tap there must say all of it (review 129, round 2). It judges nothing by itself: each verdict is the one of [Whole] and [KeyTap].
 */
object KeyRefused {
    /** [why]: the reason on the screen. [looks], [tap]: null when Android gave none. No text here is typed by the user, and [Looks.line] has only the part of the configuration that is about the window. */
    fun line(why: String, permission: Boolean, overlayRuns: Boolean, looks: Looks?, tap: KeyTap?): String {
        val window = if (looks == null) "Android did not say where this window is" else no(looks).ifEmpty { listOf("each sign says: the whole screen") }.joinToString("; ")
        val touch = (KeyTap.why(tap) ?: "a proof of the whole screen") + (tap?.let { " (${it.off} px from the place of the key; DOWN ${place(it.down)}; UP ${place(it.up)})" } ?: "")
        return "the key of the test screen opened nothing: $why | overlay permission $permission, overlay runs $overlayRuns | window: $window | tap: $touch | ${looks?.line() ?: "no numbers"}"
    }

    /** The reason of EVERY sign that says no. [Whole.why] stops at the first one, so each sign is judged alone, in the numbers of a window that is the whole screen. */
    fun no(looks: Looks): List<String> {
        val good = whole(looks.realDensity)
        return listOf(
            good.copy(multiWindow = looks.multiWindow),
            good.copy(pictureInPicture = looks.pictureInPicture),
            good.copy(displayWidth = looks.displayWidth, displayHeight = looks.displayHeight),
            good.copy(attached = looks.attached),
            good.copy(config = looks.config),
            good.copy(appWidth = looks.appWidth, appHeight = looks.appHeight),
            good.copy(density = looks.density),
            good.copy(scaleX = looks.scaleX, scaleY = looks.scaleY),
            good.copy(decor = looks.decor),
            good.copy(visible = looks.visible),
        ).mapNotNull { Whole.why(it) }
    }

    private fun whole(density: Float): Looks {
        val (width, height) = RootHelper.SCREEN.let { it.width to it.height }
        val all = Box(0, 0, width, height)
        return Looks(false, false, width, height, width, height, density, density, true, all, all, 1f, 1f, "winConfig={ mBounds=Rect(0, 0 - $width, $height) mWindowingMode=fullscreen }")
    }

    /**
     * One line more in the log of the test screen. The size rule of [TestLog] counts here too: a file above [TestLog.MOST_BYTES] becomes the one old file first. Else a phone on which the key always
     * refuses, so that the test screen never opens, would never turn the file. It throws what the file system throws.
     */
    fun write(file: File, line: String) {
        if (file.length() > TestLog.MOST_BYTES) {
            val old = File(file.path + ".old")
            old.delete()
            file.renameTo(old)
        }
        file.appendText(line.replace('\n', ' ') + "\n")
    }

    private fun place(t: Touch) = "at ${t.rawX},${t.rawY} of the screen, drawn at ${t.drawnX},${t.drawnY}"
}
