package dev.autospinner.client.test

import android.app.Activity
import android.app.ActivityManager
import android.content.res.Configuration
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.util.Log
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.TextView
import dev.autospinner.client.OverlayService
import dev.autospinner.client.root.RootHelper
import dev.autospinner.client.session.PhoneClock
import dev.autospinner.client.ui.Fingers
import dev.autospinner.client.ui.Hand
import dev.autospinner.client.ui.Helpers
import dev.autospinner.client.ui.Overlay
import java.io.File
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException
import kotlin.concurrent.thread
import kotlin.math.roundToInt

/**
 * The test screen of the root helper: a harmless place for its first touches on a phone (work order 129). It is a SECOND way to a touch, so it is closed in these ways:
 *
 * - Not exported, no intent filter. It opens only after a tap on its key of the settings screen in this app process ([Ways]); each other start ends at once.
 * - Never together with the overlay: the key is dead while the overlay runs, "Start overlay" is dead while this screen is open, and [Guard] asks again directly before each play.
 * - Only as THE WHOLE SCREEN: the manifest says that it cannot be resized, and directly before each play [Guard] compares the real window with the real display ([Whole], [WindowReader]).
 *   The first line of the screen says `FULL SCREEN: yes` or why not. The taps on a list and on Yes are a second proof: each must come at the place of the screen where its key was
 *   drawn ([KeyTap]). In a split screen, in a floating window, in a window that is moved or scaled, nothing is played.
 * - It plays only the two constant lists ([Lists]), inside the board rectangle of the helper, into its own pad: a view that draws the trail and that no touch can change. The keys are above
 *   the rectangle. It has no network call, no token and no list from outside, and it does not know the settings (the stored NO TOUCH box is not read and not changed).
 * - One question on the screen before each play ([Desk]).
 * - The touch goes the way of a real move ([Trial]): `Moves`, `Fingers`, and the windows of `Overlay` with a bar that has no key (the text TEST).
 *
 * It shows and logs each touch event that its window gets ([Seen], [Trail]) and the answer of the helper with its times. The log is `files/test-screen.log` ([TestLog]).
 * All sizes are pixels of the one screen, 1080x2340.
 */
class TestActivity : Activity(), Front {
    private val main = Handler(Looper.getMainLooper())
    private val self = Any() // this screen, for [Ways]
    private var entered = false
    @Volatile private var resumedNow = false
    @Volatile private var focusNow = false
    @Volatile private var coveredNow = false
    private var windowsOpen = false
    private val desk = Desk(PhoneClock)
    private val trail = Trail()
    private val fingers = Fingers(PhoneClock)
    private val recent = ArrayDeque<String>()
    private var shown: Lists? = null
    private var answer = "-"
    private var infoAt = 0L
    private var looked = ""
    @Volatile private var helper: RootHelper? = null
    private lateinit var log: TestLog
    private lateinit var overlay: Overlay
    private lateinit var helpers: Helpers
    private lateinit var trial: Trial
    private lateinit var worker: ExecutorService
    private lateinit var whole: TextView
    private lateinit var said: TextView
    private lateinit var info: TextView
    private lateinit var pad: Pad
    private lateinit var lists: List<TextView>
    private lateinit var yes: TextView
    private lateinit var no: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        entered = Ways.app.enter(self, OverlayService.running)
        if (!entered) return finish()
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) // work order 150: the display stays on while this screen is in front. A flag of the window: no wake lock, no permission
        log = TestLog(File(filesDir, TestLog.NAME), PhoneClock)
        worker = Executors.newSingleThreadExecutor { work -> thread(start = false, name = "test-screen") { work.run() } }
        overlay = Overlay(applicationContext, fingers, onTap = {}, onSpeed = {}) // the windows of a real move; the bar gets no key, and a tap on it does nothing
        helpers = Helpers {
            val started = RootHelper.start(applicationInfo.sourceDir)
            helper = started
            say("helper: started. parent ${started.place?.parent}, groups ${started.place?.groups}")
            Hand(started, started, started::close)
        }
        trial = Trial(overlay, fingers, helpers, PhoneClock, Guard({ OverlayService.running }, this), { helper?.lastTiming }, ::say)

        said = text(36f).apply { setTextColor(Color.YELLOW); setPadding(24, 8, 24, 8); text = "Starting. Allow root when the phone asks" }
        whole = text(28f).apply { typeface = Typeface.DEFAULT_BOLD; maxLines = 2; setPadding(24, 4, 24, 0); text = "FULL SCREEN: not known yet" }
        lists = Lists.entries.map { list -> key("${list.label}: ${list.ms} ms") { tap -> ask(list, tap) } }
        yes = key("Yes, play it one time") { tap -> yes(tap) }
        no = key("No") { desk.no(); said.text = "Choose a list"; refresh() }
        info = text(24f).apply { typeface = Typeface.MONOSPACE; setPadding(24, 8, 24, 0) }
        pad = Pad()
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(0xFF101820.toInt()) }
        page.addView(whole, LinearLayout.LayoutParams(MATCH, WHOLE_PX))
        page.addView(said, LinearLayout.LayoutParams(MATCH, SAID_PX))
        page.addView(row(lists), LinearLayout.LayoutParams(MATCH, KEY_PX))
        page.addView(row(listOf(yes, no)), LinearLayout.LayoutParams(MATCH, KEY_PX))
        page.addView(info, LinearLayout.LayoutParams(MATCH, INFO_PX))
        page.addView(pad, LinearLayout.LayoutParams(MATCH, 0, 1f))
        setContentView(page)
        say("the test screen is open")
        refresh()
    }

    override fun onResume() {
        super.onResume()
        if (!entered) return
        resumedNow = true
        say("resumed")
        look()
        if (!Settings.canDrawOverlays(this)) {
            said.text = "Give the overlay permission on the settings screen first. Without the bar TEST nothing is played"
            return
        }
        if (windowsOpen) return
        windowsOpen = true
        overlay.open { work { trial.begin().let { text -> main.post { if (desk.asked == null && !desk.busy) said.text = text } } } }
    }

    /** The screen is not in front any more: the open question is gone, and the bar TEST and the watcher leave the screen. A list that has started runs to its UP in the helper. */
    override fun onPause() {
        super.onPause()
        if (!entered) return
        resumedNow = false
        say("paused")
        desk.paused() // also: a Yes that waits for the helper does not count any more
        if (windowsOpen) overlay.close()
        windowsOpen = false
        refresh()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        focusNow = hasFocus
        if (entered) say("window focus: $hasFocus")
        look()
    }

    override fun onMultiWindowModeChanged(isInMultiWindowMode: Boolean, newConfig: Configuration) {
        super.onMultiWindowModeChanged(isInMultiWindowMode, newConfig)
        if (entered) say("multi-window: $isInMultiWindowMode")
        look()
    }

    override fun onPictureInPictureModeChanged(isInPictureInPictureMode: Boolean, newConfig: Configuration) {
        super.onPictureInPictureModeChanged(isInPictureInPictureMode, newConfig)
        if (entered) say("picture-in-picture: $isInPictureInPictureMode")
        look()
    }

    /** The helper ends on the worker, after a touch that is under way. Only then "Start overlay" lives again. */
    override fun onDestroy() {
        super.onDestroy()
        if (!entered) return
        helpers.cancel()
        work {
            helpers.close()
            say("the test screen is closed")
            log.close()
            main.post { Ways.app.leave(self) }
        }
        worker.shutdown()
    }

    // ---- what Android says about this screen now (the guard asks on the worker thread)

    override fun ours(): Boolean {
        val state = ActivityManager.RunningAppProcessInfo()
        ActivityManager.getMyMemoryState(state)
        return state.importance == ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND
    }

    override fun resumed() = resumedNow

    override fun focused() = focusNow

    override fun covers() = coveredNow

    /** Asked on the worker directly before the helper gets the list: Android is read at this moment, not at the last layout. */
    override fun whole() = WindowReader.why(this)

    /** The first line of the screen and one line of the log for each change: is this window the whole screen now? Main thread. It decides nothing: [whole] asks again before each play. */
    private fun look() {
        if (!entered || !window.decorView.isLaidOut) return
        val looks = try {
            WindowReader.looks(this)
        } catch (_: Throwable) {
            null
        }
        val why = if (looks == null) "Android did not say where this window is" else Whole.why(looks)
        val text = if (why == null) FULL else "FULL SCREEN: NO: $why. Nothing is played"
        val line = "$text | ${looks?.line()}"
        if (line == looked) return
        looked = line
        whole.text = text
        whole.setTextColor(if (why == null) Color.GREEN else Color.RED)
        say(line)
    }

    // ---- the question and the play

    /** A tap on a list or on Yes that did not count: the reason, when the tap was not a proof of the whole screen. */
    private fun refused() {
        desk.why?.let {
            said.text = "$it. Nothing is asked and nothing is played"
            say("tap: no proof: $it")
        }
        look()
        refresh()
    }

    private fun ask(list: Lists, tap: KeyTap?) {
        if (!desk.ask(list, tap)) return refused()
        trail.clear()
        recent.clear()
        shown = list
        answer = "-"
        said.text = "Play the ${list.label} ONE time into THIS screen (${list.events.size} events, ${list.ms} ms)? The bar TEST goes away while the helper plays: hands off until it is back."
        say("question: ${list.name} | the tap was ${tap?.off} px from the place of its key")
        look()
        refresh()
    }

    private fun yes(tap: KeyTap?) {
        val list = desk.yes(tap) ?: return refused()
        val still = desk.still()
        said.text = "Playing the ${list.label}. Hands off until the bar TEST is back"
        say("yes: ${list.name} | the tap was ${tap?.off} px from the place of its key")
        refresh()
        work {
            val text = trial.play(list, still)
            main.post {
                desk.done()
                answer = text
                said.text = text.substringBefore(" | ")
                look()
                refresh()
            }
        }
    }

    private fun work(task: () -> Unit) {
        try {
            worker.execute(task)
        } catch (_: RejectedExecutionException) {
            // the screen has gone
        }
    }

    /** To the log file and to logcat (tag `autospinner`). From any thread. */
    private fun say(text: String) {
        log.line(text)
        Log.i("autospinner", "test: $text")
    }

    // ---- each touch event that the window of this screen gets

    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        if (entered) note(e)
        return super.dispatchTouchEvent(e)
    }

    private fun note(e: MotionEvent) {
        val action = e.actionMasked
        if (action == MotionEvent.ACTION_DOWN) window.decorView.requestUnbufferedDispatch(e) // each event by itself, not one batch for each frame of the display
        val p = if (action == MotionEvent.ACTION_POINTER_DOWN || action == MotionEvent.ACTION_POINTER_UP) e.actionIndex else 0
        val dx = e.rawX - e.x // from the window to the screen
        val dy = e.rawY - e.y
        for (h in 0 until e.historySize) {
            add(Seen(Seen.MOVE, (e.getHistoricalX(p, h) + dx).roundToInt(), (e.getHistoricalY(p, h) + dy).roundToInt(), e.deviceId, e.flags, e.getHistoricalEventTime(h) - e.downTime, batched = true, pointers = e.pointerCount))
        }
        add(Seen(action, (e.getX(p) + dx).roundToInt(), (e.getY(p) + dy).roundToInt(), e.deviceId, e.flags, e.eventTime - e.downTime, pointers = e.pointerCount))
    }

    private fun add(seen: Seen) {
        val line = seen.line()
        log.line("touch $line", detail = true)
        if (recent.size == RECENT) recent.removeFirst()
        recent.addLast(line)
        val ended = trail.add(seen)
        if (ended != null) say(ended)
        val now = PhoneClock.now()
        if (ended != null || seen.action == Seen.DOWN || now - infoAt >= INFO_MS) refresh() else pad.invalidate()
    }

    // ---- the views

    private fun refresh() {
        infoAt = PhoneClock.now()
        for (key in lists) alive(key, !desk.busy)
        alive(yes, desk.asked != null && !desk.busy)
        alive(no, desk.asked != null)
        info.text = "since the question: ${trail.counts()}\nlast touch: ${trail.last ?: "-"}\nanswer: $answer\nlog: files/${TestLog.NAME}${log.broken?.let { " (NOT WRITTEN: $it)" } ?: ""}\n${recent.joinToString("\n")}"
        pad.invalidate()
    }

    private fun text(px: Float) = TextView(this).apply {
        setTextColor(Color.WHITE)
        setTextSize(TypedValue.COMPLEX_UNIT_PX, px)
    }

    /** A key. [click] gets the tap that made the click, as the proof of [KeyTap] (null: the click was not a touch). */
    private fun key(label: String, click: (KeyTap?) -> Unit) = text(34f).apply {
        text = label
        gravity = Gravity.CENTER
        val taps = WindowReader.taps(this)
        setOnClickListener { click(taps()) }
    }

    private fun alive(key: TextView, on: Boolean) {
        key.isEnabled = on
        key.setTextColor(if (on) Color.WHITE else Color.GRAY)
        key.setBackgroundColor(if (on) 0xFF1565C0.toInt() else 0xFF2A2F36.toInt())
    }

    private fun row(keys: List<View>) = LinearLayout(this).apply {
        for (key in keys) addView(key, LinearLayout.LayoutParams(0, MATCH, 1f).apply { setMargins(12, 8, 12, 8) })
    }

    /**
     * The place of the touches: it draws, and no touch changes anything. It draws in places of the screen: the board rectangle of the helper, the line of the list of the question, and one dot for
     * each event that the window got (green: device 0, the helper; red: each other device; a yellow ring: flags that are not 0, so a window covered this one).
     */
    private inner class Pad : View(this) {
        private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 26f }
        private val at = IntArray(2)

        override fun onLayout(changed: Boolean, left: Int, top: Int, right: Int, bottom: Int) {
            super.onLayout(changed, left, top, right, bottom)
            place()
            main.post { look() } // after the layout: the first line can change
        }

        /** Where the pad is on the screen now, and if the whole board rectangle is inside it. */
        private fun place() {
            getLocationOnScreen(at)
            val board = RootHelper.BOARD
            coveredNow = at[0] <= board.left - MARGIN && at[1] <= board.top - MARGIN && at[0] + width >= board.right + MARGIN && at[1] + height >= board.bottom + MARGIN
        }

        override fun onDraw(canvas: Canvas) {
            place()
            canvas.translate(-at[0].toFloat(), -at[1].toFloat())
            val board = RootHelper.BOARD
            paint.style = Paint.Style.STROKE
            paint.strokeWidth = 3f
            paint.color = if (coveredNow) Color.GRAY else Color.RED
            canvas.drawRect(board.left.toFloat(), board.top.toFloat(), board.right.toFloat(), board.bottom.toFloat(), paint)
            shown?.let { list ->
                paint.color = 0xFF4080FF.toInt()
                list.events.dropLast(1).zipWithNext { a, b -> canvas.drawLine(a.x.toFloat(), a.y.toFloat(), b.x.toFloat(), b.y.toFloat(), paint) }
            }
            paint.style = Paint.Style.FILL
            paint.color = Color.GRAY
            canvas.drawText("The lists stay in this frame. Green: device 0 (the helper). Red: another device.", board.left + 16f, board.bottom - 52f, paint)
            canvas.drawText("Yellow ring: flags not 0 (a window covered this screen).", board.left + 16f, board.bottom - 18f, paint)
            for (seen in trail.points) {
                paint.color = if (seen.device == Fingers.HELPER_DEVICE) Color.GREEN else Color.RED
                canvas.drawCircle(seen.x.toFloat(), seen.y.toFloat(), if (seen.action == Seen.MOVE) 5f else 14f, paint)
                if (seen.flags != 0) {
                    paint.style = Paint.Style.STROKE
                    paint.color = Color.YELLOW
                    canvas.drawCircle(seen.x.toFloat(), seen.y.toFloat(), 20f, paint)
                    paint.style = Paint.Style.FILL
                }
            }
        }
    }

    private companion object {
        const val MATCH = LinearLayout.LayoutParams.MATCH_PARENT
        const val FULL = "FULL SCREEN: yes"
        const val WHOLE_PX = 80 // the first line. The header keeps its height (1,150 pixels): the pad must begin above the board rectangle
        const val SAID_PX = 250
        const val KEY_PX = 140
        const val INFO_PX = 540
        const val MARGIN = 20
        const val RECENT = 6
        const val INFO_MS = 100L
    }
}
