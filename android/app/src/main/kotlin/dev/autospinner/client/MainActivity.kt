package dev.autospinner.client

import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.text.InputType
import android.util.Log
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import dev.autospinner.client.session.PhoneClock
import dev.autospinner.client.test.KeyTap
import dev.autospinner.client.test.TestActivity
import dev.autospinner.client.test.TestLog
import dev.autospinner.client.test.Ways
import dev.autospinner.client.test.WindowReader
import dev.autospinner.client.ui.Form
import dev.autospinner.client.ui.Health
import dev.autospinner.client.ui.KeyRefused
import dev.autospinner.client.ui.Place
import dev.autospinner.client.ui.Root
import dev.autospinner.client.ui.Store
import java.io.File
import java.io.IOException
import kotlin.concurrent.thread

/**
 * The settings screen, and the start and the end of the overlay. From the top (issue #112): the yellow line, "Start overlay" and the three boxes, then the other keys, then the fields, which are typed one time.
 * Before, the fields came first, and the key of the test screen was half below the edge of the screen. The bar of a running overlay covers the last [Place.BAR_HEIGHT] pixels of the screen: the page has so
 * much free room at its end that each part can be scrolled above the bar.
 */
class MainActivity : Activity() {
    private lateinit var page: LinearLayout
    private lateinit var host: EditText
    private lateinit var port: EditText
    private lateinit var token: EditText
    private lateinit var team: EditText
    private lateinit var stage: EditText
    private lateinit var fast: CheckBox
    private lateinit var noTouch: CheckBox
    private lateinit var enemyRead: CheckBox
    private lateinit var root: TextView
    private lateinit var permission: TextView
    private lateinit var said: TextView
    private lateinit var overlay: Button
    private lateinit var test: Button
    private lateinit var testTap: () -> KeyTap?

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_HIDDEN)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) // work order 150: the display stays on while this screen is in front. A flag of the window: no wake lock, no permission
        page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(40, 0, 40, 40 + Place.BAR_HEIGHT) }
        val f = Store(this).read()
        overlay = button("") { if (OverlayService.running) stopOverlay() else startOverlay() }
        fast = CheckBox(this).apply { text = "Fast search (off: full search)"; isChecked = f.fast }.also(page::addView)
        noTouch = CheckBox(this).apply { text = "NO TOUCH: the app plans and checks, and never moves a rune. Switch it off only for a supervised move"; isChecked = f.noTouch }.also(page::addView)
        enemyRead = CheckBox(this).apply { text = "Enemy read: the PC asks about the enemy icon. Off: it does not ask, and Auto plays at once with the strategy on the bar (plain = none). The arena still asks"; isChecked = f.enemyRead }.also(page::addView)
        button("Test connection") { valid()?.let { form -> later("Connecting") { Health.check(form.server()) } } }
        root = label("Root: " + if (Root.isThere()) "su is there, not asked yet" else "su is missing")
        button("Ask for root") { later("Allow root when the phone asks") { Root.ask().also { answer -> runOnUiThread { root.text = "Root: $answer" } } } }
        permission = label("")
        button("Overlay permission") { startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName"))) }
        test = button("") { openTest() }
        testTap = WindowReader.taps(test)
        host = field("PC address (private or VPN)", f.host, InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI)
        port = field("Port", f.port, InputType.TYPE_CLASS_NUMBER)
        token = field("Token", f.token, InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD)
        team = field("Team (ID of the team profile, or empty)", f.team, InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS)
        stage = field("Stage (free text)", f.stage, InputType.TYPE_CLASS_TEXT)
        said = TextView(this).apply { setPadding(40, 24, 40, 24); minLines = 2; setTextColor(Color.YELLOW) } // above the page: the keyboard never hides it
        setContentView(LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; addView(said); addView(ScrollView(context).apply { addView(page) }) })
    }

    override fun onResume() {
        super.onResume()
        permission.text = "Overlay permission: " + if (Settings.canDrawOverlays(this)) "given" else "missing"
        Ways.app.lapse()
        name(OverlayService.running)
    }

    override fun onPause() {
        super.onPause()
        val store = Store(this)
        store.write(if (OverlayService.running) form().withSwitchesOf(store.read()) else form()) // the three boxes are grey while the overlay runs, and can be old
    }

    private fun form() = Form(host.typed(), port.typed(), token.typed(), team.typed(), stage.typed(), fast.isChecked, noTouch.isChecked, enemyRead.isChecked)

    private fun EditText.typed() = text.toString().trim()

    /** The typed settings, or null and the reason on the screen. */
    private fun valid(): Form? {
        val form = form()
        val problem = form.problem() ?: return form
        said.text = problem
        return null
    }

    /**
     * The test screen of the root helper (`test/TestActivity`): only from this key, never while the overlay runs, and only when THIS screen is the whole screen and the tap on the key came at
     * the place where the key is drawn (`test/Whole.kt`). In a floating window or a split screen the key opens nothing.
     */
    private fun openTest() {
        val tap = testTap() // taken one time and before each judgement: the log has it also when another sign says no first
        if (!Settings.canDrawOverlays(this)) return refused(getString(R.string.no_permission), tap)
        Ways.app.invite(OverlayService.running, WindowReader.why(this) ?: KeyTap.why(tap))?.let { return refused(it, tap) }
        startActivity(Intent(this, TestActivity::class.java))
    }

    /** The key opened nothing: the first reason on the screen, and one line with EVERY sign in the private log of the test screen (`files/test-screen.log`) and in logcat. Android is read again for the line. */
    private fun refused(why: String, tap: KeyTap?) {
        said.text = why
        val looks = try {
            WindowReader.looks(this)
        } catch (_: Throwable) {
            null
        }
        val line = "settings: " + KeyRefused.line(why, Settings.canDrawOverlays(this), OverlayService.running, looks, tap)
        Log.i("autospinner", line)
        try {
            KeyRefused.write(File(filesDir, TestLog.NAME), "${PhoneClock.now()} $line")
        } catch (_: IOException) {
            // logcat has the line
        }
    }

    private fun startOverlay() {
        Ways.app.whyNoOverlay()?.let { return said.setText(it) } // never while the test screen is open
        val form = valid() ?: return
        if (!Settings.canDrawOverlays(this)) return said.setText(R.string.no_permission)
        Store(this).write(form)
        startForegroundService(Intent(this, OverlayService::class.java))
        said.setText(if (form.noTouch) R.string.overlay_on_no_touch else R.string.overlay_on)
        name(true)
    }

    private fun stopOverlay() {
        stopService(Intent(this, OverlayService::class.java))
        said.text = ""
        name(false)
    }

    private fun name(running: Boolean) {
        overlay.text = if (running) "Close overlay" else "Start overlay"
        fast.isEnabled = !running // they belong to the overlay that runs: close it to change them
        noTouch.isEnabled = !running
        enemyRead.isEnabled = !running
        test.isEnabled = !running
        test.text = if (running) "Test screen: close the overlay first" else "Test screen of the root helper (no game, no PC)"
        if (running) Store(this).read().let { fast.isChecked = it.fast; noTouch.isChecked = it.noTouch; enemyRead.isChecked = it.enemyRead }
    }

    private fun later(first: String, work: () -> String) {
        said.text = first
        thread {
            val text = work()
            runOnUiThread { said.text = text }
        }
    }

    private fun label(text: String) = TextView(this).apply { this.text = text; setPadding(0, 24, 0, 0) }.also(page::addView)

    private fun button(text: String, click: () -> Unit) = Button(this).apply { this.text = text; setOnClickListener { click() } }.also(page::addView)

    private fun field(name: String, value: String, type: Int): EditText {
        label(name)
        return EditText(this).apply {
            inputType = type // also: one line, and the token as dots
            isSaveEnabled = false // the token is not in the saved state of the screen
            importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO
            contentDescription = name
            setText(value)
        }.also(page::addView)
    }
}
