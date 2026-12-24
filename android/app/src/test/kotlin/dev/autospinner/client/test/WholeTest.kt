package dev.autospinner.client.test

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Fakes of what Android says about a window. [full] is the test screen as the whole screen of the one phone size; each test changes one value. */
internal object Glass {
    /** The text of `Configuration.toString()` on Android 10, with the bounds and the mode of the window. */
    fun config(bounds: String = "Rect(0, 0 - 1080, 2340)", mode: String = "fullscreen", app: String = "Rect(0, 0 - 1080, 2208)") =
        "{1.0 310mcc260mnc [en_US] ldltr sw392dp w392dp h778dp 440dpi nrml long port finger qwerty/v/v dpad/v winConfig={ mBounds=$bounds mAppBounds=$app mWindowingMode=$mode " +
            "mDisplayWindowingMode=fullscreen mActivityType=standard mAlwaysOnTop=undefined mRotation=ROTATION_0} s.6}"

    /** The whole screen, with a status bar of 66 pixels and a bar of three keys of 132 pixels at the bottom. */
    val full = Looks(
        multiWindow = false, pictureInPicture = false, displayWidth = 1080, displayHeight = 2340, appWidth = 1080, appHeight = 2208, density = 2.75f, realDensity = 2.75f,
        attached = true, decor = Box(0, 0, 1080, 2340), visible = Box(0, 66, 1080, 2208), scaleX = 1f, scaleY = 1f, config = config(),
    )

    /** A tap on a key that is drawn at [x], [y] of its window, in a window whose picture is at [left], [top] of the screen with the scale [scale]. Android gives the real place of the screen. */
    fun tap(x: Float, y: Float, left: Float = 0f, top: Float = 0f, scale: Float = 1f) = Touch(left + x * scale, top + y * scale, x, y).let { KeyTap(it, it) }

    /** A tap that proves a whole screen: on the key "Yes". */
    val yes = tap(270f, 526f)
}

/** Is the window the whole screen? Each sign of [Whole] with a fake of what Android says, and the tap as the proof ([KeyTap]). No Android. */
class WholeTest {
    private val full = Glass.full

    @Test
    fun `the whole screen - with a bar of keys at the bottom, with gestures, and with a higher status bar`() {
        assertNull(Whole.why(full))
        assertNull("gestures: the window has the whole height", Whole.why(full.copy(appHeight = 2340, visible = Box(0, 66, 1080, 2340), config = Glass.config(app = "Rect(0, 0 - 1080, 2340)"))))
        assertNull(Whole.why(full.copy(visible = Box(0, 110, 1080, 2208))))
        assertNull("no status bar", Whole.why(full.copy(visible = Box(0, 0, 1080, 2340))))
        assertEquals("fullscreen", full.mode)
        assertEquals(Box(0, 0, 1080, 2340), full.bounds)
    }

    @Test
    fun `multi-window and picture-in-picture - no, whatever the numbers say`() {
        assertEquals(Whole.MULTI_WINDOW, Whole.why(full.copy(multiWindow = true)))
        assertEquals(Whole.PICTURE, Whole.why(full.copy(pictureInPicture = true)))
        // Android does not say "multi-window", but the mode of the window is not the full screen
        for (mode in listOf("freeform", "split-screen-primary", "split-screen-secondary", "pinned", "undefined")) {
            assertEquals("Android says: the mode of this window is $mode, not fullscreen", Whole.why(full.copy(config = Glass.config(mode = mode))))
        }
    }

    @Test
    fun `a split screen - the upper half and the lower half`() {
        val upper = full.copy(
            multiWindow = true, appHeight = 1137, decor = Box(0, 0, 1080, 1137), visible = Box(0, 66, 1080, 1137),
            config = Glass.config("Rect(0, 0 - 1080, 1137)", "split-screen-primary", "Rect(0, 0 - 1080, 1137)"),
        )
        assertEquals(Whole.MULTI_WINDOW, Whole.why(upper))
        val quiet = upper.copy(multiWindow = false) // each later sign alone
        assertEquals("Android says: the mode of this window is split-screen-primary, not fullscreen", Whole.why(quiet))
        assertEquals("Android says: the bounds of this window are 0,0 to 1080,1137, not the whole screen", Whole.why(quiet.copy(config = Glass.config("Rect(0, 0 - 1080, 1137)"))))
        assertEquals("Android gives this window 1080x1137 of the screen, not the whole screen", Whole.why(quiet.copy(config = Glass.config())))
        assertEquals("The window is at 0,0 to 1080,1137 of the screen, not the whole screen", Whole.why(quiet.copy(config = Glass.config(), appHeight = 2208)))
        assertEquals("The visible part of the window is 0,66 to 1080,1137, not the whole screen", Whole.why(full.copy(visible = Box(0, 66, 1080, 1137))))
        assertEquals("The visible part of the window is 0,1203 to 1080,2208, not the whole screen", Whole.why(full.copy(visible = Box(0, 1203, 1080, 2208))))
    }

    @Test
    fun `an offset window - the size of a whole screen at another place`() {
        assertEquals("Android says: the bounds of this window are 60,200 to 1140,2540, not the whole screen", Whole.why(full.copy(config = Glass.config("Rect(60, 200 - 1140, 2540)"))))
        assertEquals("The window is at 60,200 to 1140,2540 of the screen, not the whole screen", Whole.why(full.copy(decor = Box(60, 200, 1140, 2540))))
        assertEquals("The window is at 0,1 to 1080,2341 of the screen, not the whole screen", Whole.why(full.copy(decor = Box(0, 1, 1080, 2341))))
        assertEquals("The visible part of the window is 60,266 to 1140,2408, not the whole screen", Whole.why(full.copy(visible = Box(60, 266, 1140, 2408))))
        assertEquals("The visible part of the window is -1,66 to 1079,2208, not the whole screen", Whole.why(full.copy(visible = Box(-1, 66, 1079, 2208))))
        assertEquals("negative numbers are read too", Box(-60, -200, 1020, 2140), full.copy(config = Glass.config("Rect(-60, -200 - 1020, 2140)")).bounds)
    }

    @Test
    fun `a scaled window - each way in which Android can say it`() {
        // a free-form window of 0.6 of the screen
        assertEquals("Android says: the bounds of this window are 216,300 to 864,1704, not the whole screen", Whole.why(full.copy(config = Glass.config("Rect(216, 300 - 864, 1704)"))))
        assertEquals("Android gives this window 648x1404 of the screen, not the whole screen", Whole.why(full.copy(appWidth = 648, appHeight = 1404)))
        assertEquals("The window is at 216,300 to 864,1704 of the screen, not the whole screen", Whole.why(full.copy(decor = Box(216, 300, 864, 1704))))
        // a layout of the whole screen that is shown smaller
        assertEquals("Android draws this window at another scale: density 2.75, the display has 1.65", Whole.why(full.copy(realDensity = 1.65f)))
        assertEquals("Android draws this window at another scale: density 1.65, the display has 2.75", Whole.why(full.copy(density = 1.65f)))
        assertEquals("The window is drawn at the scale 0.6x0.6", Whole.why(full.copy(scaleX = 0.6f, scaleY = 0.6f)))
        assertEquals("The window is drawn at the scale 1.0x0.999", Whole.why(full.copy(scaleY = 0.999f)))
        assertEquals("a window that is larger than the display", "Android gives this window 1080x2400 of the screen, not the whole screen", Whole.why(full.copy(appHeight = 2400)))
    }

    /**
     * What Android 10 said on the emulator (2026-12-24) about the test screen in the lower half of a split screen and in a free-form window, when only the test screen was marked "not
     * resizeable": the activity kept the configuration of a whole screen, and Android drew it as a smaller picture. The bounds, the mode, the size and the density are those of a whole screen.
     */
    private val splitSeen = full.copy(multiWindow = true, decor = Box(587, 2404, 1667, 4612), visible = Box(587, 2404, 1667, 4612))
    private val freeFormSeen = full.copy(multiWindow = true, decor = Box(673, 1288, 1752, 3496), visible = Box(673, 1288, 1752, 3496))

    @Test
    fun `the smaller picture of a whole screen that Android 10 showed on the emulator - three signs say no, each one alone`() {
        for (seen in listOf(splitSeen, freeFormSeen)) {
            assertEquals("fullscreen", seen.mode)
            assertEquals("the text of the configuration is blind here", Box(0, 0, 1080, 2340), seen.bounds)
            assertEquals(Whole.MULTI_WINDOW, Whole.why(seen))
            val silent = seen.copy(multiWindow = false) // a phone that does not say "multi-window"
            assertEquals("The window is at ${seen.decor} of the screen, not the whole screen", Whole.why(silent))
            assertEquals("The visible part of the window is ${seen.visible}, not the whole screen", Whole.why(silent.copy(decor = full.decor)))
        }
        // the places of the taps in those windows, from the log of the screen: Android gave the place on the screen divided by the scale of the picture
        assertEquals(
            "The tap came at 856,2805 of the screen, and the key is drawn at 269,401 of a whole screen: this window is moved or scaled",
            KeyTap.why(Touch(856.4f, 2805.2f, 269.4f, 401.2f).let { KeyTap(it, it) }),
        )
        assertNotNull(KeyTap.why(Touch(944.6f, 1688.9f, 271.6f, 400.9f).let { KeyTap(it, it) }))
    }

    @Test
    fun `another display, a window that is gone, and a text without the bounds - no`() {
        assertEquals("Android says: the display is 864x1872. The lists are for 1080x2340", Whole.why(full.copy(displayWidth = 864, displayHeight = 1872)))
        assertEquals("Android says: the display is 2340x1080. The lists are for 1080x2340", Whole.why(full.copy(displayWidth = 2340, displayHeight = 1080)))
        assertEquals(Whole.GONE, Whole.why(full.copy(attached = false)))
        for (text in listOf(
            "", "{1.0 310mcc260mnc [en_US] port}", "winConfig={ mAppBounds=Rect(0, 0 - 1080, 2340) mWindowingMode=fullscreen}", "winConfig={ mBounds=Rect(0, 0 - 1080, 2340) }",
            "winConfig={ mBounds=null mWindowingMode=fullscreen}", "winConfig={ mBounds=Rect(0, 0 - 1080, 2340) mWindowingMode=fullscreen", // not closed
            "mBounds=Rect(0, 0 - 1080, 2340) mWindowingMode=fullscreen", // not of the window
        )) assertEquals(text, Whole.NO_BOUNDS, Whole.why(full.copy(config = text)))
        assertNull("the max bounds of a newer Android are not the bounds", full.copy(config = "winConfig={ mMaxBounds=Rect(0, 0 - 1080, 2340) mWindowingMode=fullscreen}").bounds)
        assertNull("the display mode is not the mode of the window", full.copy(config = "winConfig={ mBounds=Rect(0, 0 - 1080, 2340) mDisplayWindowingMode=fullscreen}").mode)
    }

    @Test
    fun `the line of the log has each number, and nothing of the configuration but the window`() {
        val line = full.line()
        assertEquals(
            "multi-window false, picture-in-picture false, display 1080x2340, app 1080x2208, density 2.75 of 2.75, decor 0,0 to 1080,2340, visible 0,66 to 1080,2208, scale 1.0x1.0, " +
                "winConfig={ mBounds=Rect(0, 0 - 1080, 2340) mAppBounds=Rect(0, 0 - 1080, 2208) mWindowingMode=fullscreen mDisplayWindowingMode=fullscreen mActivityType=standard " +
                "mAlwaysOnTop=undefined mRotation=ROTATION_0}",
            line,
        )
        assertFalse("no network operator and no language", Regex("mcc|mnc|en_US").containsMatchIn(line))
        assertTrue(full.copy(attached = false, config = "x").line().endsWith("decor (not attached) 0,0 to 1080,2340, visible 0,66 to 1080,2208, scale 1.0x1.0, no winConfig"))
    }

    // ---- the tap as the proof

    @Test
    fun `a tap at the place where its key is drawn is the proof`() {
        assertNull(KeyTap.why(Glass.yes))
        assertEquals(0f, Glass.yes.off)
        val near = KeyTap(Touch(270.4f, 526f, 270f, 526f), Touch(272f, 524f, 270f, 526f)) // a finger that moves a little, and the rounding of Android
        assertNull(KeyTap.why(near))
        assertEquals(2f, near.off)
    }

    @Test
    fun `a tap at the wrong raw place - no proof`() {
        assertEquals(KeyTap.NOT_A_TOUCH, KeyTap.why(null))
        assertEquals(
            "The tap came at 378,615 of the screen, and the key is drawn at 270,526 of a whole screen: this window is moved or scaled",
            KeyTap.why(Glass.tap(270f, 526f, left = 216f, top = 300f, scale = 0.6f)), // a floating window of 0.6
        )
        assertNotNull("an offset window", KeyTap.why(Glass.tap(270f, 526f, left = 0f, top = 3f)))
        assertNotNull("an offset window", KeyTap.why(Glass.tap(270f, 526f, left = -2.5f)))
        assertNotNull("a scaled window whose corner is at 0,0", KeyTap.why(Glass.tap(270f, 526f, scale = 0.99f)))
        assertNotNull("the lower half of a split screen", KeyTap.why(Glass.tap(270f, 526f, top = 1203f)))
        val good = Touch(270f, 526f, 270f, 526f)
        assertNotNull("the DOWN is right, the UP is not", KeyTap.why(KeyTap(good, Touch(270f, 529f, 270f, 526f))))
        assertNotNull("the UP is right, the DOWN is not", KeyTap.why(KeyTap(Touch(273f, 526f, 270f, 526f), good)))
        assertNotNull("a place that is not a number", KeyTap.why(KeyTap(Touch(Float.NaN, 526f, 270f, 526f), good)))
    }

    @Test
    fun `the limit of the tap - a scaled window at 0,0 whose touch places Android changes to the scale of the window is not seen, and the signs of the window must say no`() {
        // Android 10 can give a scaled window its raw places divided by the scale: then raw = (the offset of the window) / scale + the place in the window. With the offset 0 they agree.
        val scale = 0.6f
        fun given(x: Float, y: Float, left: Float, top: Float) = Touch(left / scale + x, top / scale + y, x, y).let { KeyTap(it, it) }
        assertNull("NOT seen by the tap: only the signs of the window can refuse this one", KeyTap.why(given(270f, 526f, 0f, 0f)))
        assertNotNull("with an offset the tap sees it", KeyTap.why(given(270f, 526f, 216f, 300f)))
        assertNotNull(KeyTap.why(given(270f, 526f, 0f, 2f)))
    }
}
