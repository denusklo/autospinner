package dev.autospinner.recorder

import android.app.Activity
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.os.Bundle
import android.view.MotionEvent
import android.view.View
import dev.autospinner.client.root.Loop
import dev.autospinner.client.root.Me
import dev.autospinner.client.root.NoHelper
import dev.autospinner.client.root.Place
import dev.autospinner.client.root.RootHelper
import java.io.File
import java.util.Random

/**
 * The screen of test E3 (emulator only). It writes every field of every touch event to `files/<name>.tsv` in its external folder, one line for each event, after the UP.
 * `-e name NAME` starts a new list. The picture is a fixed pattern with single-pixel detail; `--ez moving true` lets one corner change all the time.
 */
class RecorderActivity : Activity() {
    private var name = "touch"
    private var moving = false
    private val lines = ArrayList<String>()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_FULLSCREEN or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or
            View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
        window.attributes = window.attributes.apply { layoutInDisplayCutoutMode = android.view.WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES }
        setContentView(Pattern())
        onNewIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        name = intent.getStringExtra("name")?.filter { it.isLetterOrDigit() || it == '-' } ?: "touch"
        moving = intent.getBooleanExtra("moving", false)
        lines.clear()
        window.decorView.invalidate()
        intent.getStringExtra("group")?.let { apk -> kotlin.concurrent.thread { group(apk) } }
    }

    /**
     * `e3.py group`: this app starts the helper as its own child, as a `su` does that only changes the user of the calling process. Such a helper is in the control group of the app, and a force stop ends it
     * without a signal that it can catch. `files/group.txt` says where the child is and what the real check of [RootHelper.start] says to it. One more child (`sleep`) needs no pipe: the force stop must end it too.
     */
    private fun group(apk: String) {
        val said = ArrayList<String>()
        val me = Me.here()
        said += "app: uid ${me.uid} pid ${me.pid} groups ${File("/proc/self/cgroup").readLines().joinToString(";")}"
        val child = ProcessBuilder("sh", "-c", "echo \$PPID; cat /proc/self/cgroup").start().inputStream.bufferedReader().readLines()
        val place = Place(child.first().toInt(), child.drop(1).joinToString(";"))
        said += "a child of the app: ${place.words()}"
        said += "the check for that child: ${place.unsafeFor(me.uid, me.pid) ?: "TAKEN"}; by its groups alone: ${Place(1, place.groups).unsafeFor(me.uid, me.pid) ?: "TAKEN"}"
        said += try {
            val hello = "${Loop.HELLO} ${me.uid}\n".length + 1 // this image has no root: the first line says `uid 0`, as in Probe
            val helper = RootHelper.start(apk, launch = { command -> ProcessBuilder("sh", "-c", "echo '${Loop.HELLO} 0'; ( $command ) | tail -c +$hello").start() })
            "the real helper as a child of the app: TAKEN ${helper.place?.words()}".also { helper.close() }
        } catch (e: NoHelper) {
            "the real helper as a child of the app: ${e.message}"
        }
        ProcessBuilder("sh", "-c", "exec sleep 600 </dev/null >/dev/null 2>&1").start()
        File(getExternalFilesDir(null), "group.part").run { writeText(said.joinToString("\n", postfix = "\n")); renameTo(File(getExternalFilesDir(null), "group.txt")) }
    }

    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        if (e.actionMasked == MotionEvent.ACTION_DOWN) window.decorView.requestUnbufferedDispatch(e) // each event by itself, not one batch for each display frame
        for (h in 0 until e.historySize) {
            for (p in 0 until e.pointerCount) lines += line(e, p, "h", e.getHistoricalEventTime(h), listOf(
                e.getHistoricalX(p, h), e.getHistoricalY(p, h), e.getHistoricalPressure(p, h), e.getHistoricalSize(p, h), e.getHistoricalTouchMajor(p, h), e.getHistoricalTouchMinor(p, h),
                e.getHistoricalToolMajor(p, h), e.getHistoricalToolMinor(p, h), e.getHistoricalOrientation(p, h)))
        }
        for (p in 0 until e.pointerCount) lines += line(e, p, "e", e.eventTime, listOf(
            e.getX(p), e.getY(p), e.getPressure(p), e.getSize(p), e.getTouchMajor(p), e.getTouchMinor(p), e.getToolMajor(p), e.getToolMinor(p), e.getOrientation(p)))
        if (e.actionMasked == MotionEvent.ACTION_UP || e.actionMasked == MotionEvent.ACTION_CANCEL) {
            val part = File(getExternalFilesDir(null), "$name.part")
            part.writeText("$HEAD\n" + lines.joinToString("\n", postfix = "\n"))
            part.renameTo(File(getExternalFilesDir(null), "$name.tsv"))
            lines.clear()
        }
        return true
    }

    private fun line(e: MotionEvent, p: Int, kind: String, time: Long, values: List<Float>) = (listOf<Any>(kind, time, time - e.downTime, e.action, e.pointerCount, e.getPointerId(p), e.getToolType(p)) + values + listOf(
        e.source, e.deviceId, e.flags, e.edgeFlags, e.metaState, e.buttonState, e.actionButton, e.classification, e.xPrecision, e.yPrecision, e.rawX - e.x, e.rawY - e.y)).joinToString("\t")

    private inner class Pattern : View(this) {
        private var picture: Bitmap? = null
        private var count = 0

        override fun onDraw(canvas: Canvas) {
            val shown = picture?.takeIf { it.width == width && it.height == height } ?: Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888).also { b ->
                val random = Random(124)
                b.setPixels(IntArray(width * height) { i -> if (i / width / 90 % 2 == 0) random.nextInt() or (0xff shl 24) else (0xff shl 24) or (i % width / 5 * 0x010100) or (i / width % 256) }, 0, width, 0, 0, width, height)
                picture = b
            }
            canvas.drawBitmap(shown, 0f, 0f, null)
            if (moving) {
                canvas.drawRect(0f, 0f, 60f, 60f, Paint().apply { color = (0xff shl 24) or (count++ * 0x030507) })
                postInvalidateOnAnimation()
            }
        }
    }

    private companion object {
        const val HEAD = "kind\ttime\tsince_down\taction\tpointers\tpointer\ttool\tx\ty\tpressure\tsize\ttouch_major\ttouch_minor\ttool_major\ttool_minor\torientation\t" +
            "source\tdevice\tflags\tedge_flags\tmeta_state\tbutton_state\taction_button\tclassification\tx_precision\ty_precision\traw_dx\traw_dy"
    }
}
