package dev.autospinner.client

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.util.Log
import dev.autospinner.client.net.Bridge
import dev.autospinner.client.session.PhoneClock
import dev.autospinner.client.test.Ways
import dev.autospinner.client.ui.Client
import dev.autospinner.client.ui.Fingers
import dev.autospinner.client.ui.HelperFactory
import dev.autospinner.client.ui.Helpers
import dev.autospinner.client.ui.Moves
import dev.autospinner.client.ui.Overlay
import dev.autospinner.client.ui.Store
import kotlin.concurrent.thread

/** The foreground service of one overlay: it opens the windows and the one worker thread. When it goes, the windows go at once, and the worker ends after the UP of a touch that is under way. */
class OverlayService : Service() {
    private var client: Client? = null
    private var overlay: Overlay? = null

    override fun onBind(intent: Intent?) = null

    override fun onCreate() {
        super.onCreate()
        startForeground(1, notification())
        val store = Store(this)
        val form = store.read()
        if (form.problem() != null || !android.provider.Settings.canDrawOverlays(this)) return stopSelf()
        lateinit var c: Client
        val fingers = Fingers(PhoneClock)
        val o = Overlay(this, fingers, onTap = { c.tap(it) })
        c = Client(Bridge(form.server()), form, o, Helpers { HelperFactory.open(applicationInfo.sourceDir) }, PhoneClock, fingers, store.noGo(), { store.noGo(it) }) { Log.i("autospinner", it); Moves.keep({ filesDir }, it, PhoneClock) }
        client = c
        overlay = o
        running = true
        o.open {
            val ended = Ways.app.overlay() // the test screen waits for the end of this worker, not only for the end of the overlay
            thread(name = "turns") {
                try {
                    c.run()
                } finally {
                    ended()
                }
                Handler(Looper.getMainLooper()).post(::stopSelf)
            }
        }
    }

    /** After the app was killed nothing starts by itself. */
    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int) = START_NOT_STICKY

    override fun onDestroy() {
        running = false
        client?.close()
        overlay?.close()
        super.onDestroy()
    }

    private fun notification(): Notification {
        getSystemService(NotificationManager::class.java).createNotificationChannel(NotificationChannel("overlay", getString(R.string.app_name), NotificationManager.IMPORTANCE_LOW))
        return Notification.Builder(this, "overlay")
            .setSmallIcon(android.R.drawable.ic_media_play)
            .setContentTitle(getString(R.string.overlay_on))
            .setContentIntent(PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE))
            .build()
    }

    companion object {
        /** Written on the main thread. The guard of the test screen reads it on its worker thread. */
        @Volatile
        var running = false
            private set
    }
}
