package dev.autospinner.client

import android.app.Activity
import android.os.Bundle
import android.widget.TextView

/** The empty start screen: one text line. */
class MainActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val version = packageManager.getPackageInfo(packageName, 0).versionName
        setContentView(TextView(this).apply { text = startLine(getString(R.string.app_name), version) })
    }
}
