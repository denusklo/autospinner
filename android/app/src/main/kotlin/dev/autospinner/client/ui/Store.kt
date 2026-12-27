package dev.autospinner.client.ui

import android.content.Context

/** The settings in the private storage of the app. The manifest keeps them out of each backup. Nothing here is ever logged. */
class Store(context: Context) {
    private val saved = context.getSharedPreferences("settings", Context.MODE_PRIVATE)

    fun read() = Form().let { d ->
        fun text(name: String, other: String) = saved.getString(name, null) ?: other
        Form(
            text("host", d.host), text("port", d.port), text("token", d.token), text("team", d.team), text("stage", d.stage), saved.getBoolean("fast", d.fast), saved.getBoolean("no_touch", d.noTouch),
            saved.getBoolean("enemy_read", d.enemyRead), // the settings of an app from before work order 159 have no such entry: ON
        )
    }

    /** The switch "no Go" of the panel Strategy (work order 172). OFF until the owner switches it on. It is no part of [Form]: the settings screen writes that one when it leaves, and the overlay changes this one. */
    fun noGo() = saved.getBoolean("no_go", false)

    fun noGo(on: Boolean) = saved.edit().putBoolean("no_go", on).apply()

    fun write(f: Form) = saved.edit().putString("host", f.host).putString("port", f.port).putString("token", f.token).putString("team", f.team).putString("stage", f.stage).putBoolean("fast", f.fast).putBoolean("no_touch", f.noTouch).putBoolean("enemy_read", f.enemyRead).apply()
}
