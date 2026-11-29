package ch.deskdash.app

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import ch.deskdash.app.data.AgentSettings
import ch.deskdash.app.data.SettingsStore

class ConnectActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val settings = AgentSettings(
            host = intent.getStringExtra("host").orEmpty(),
            port = intent.getIntExtra("port", 0),
            token = intent.getStringExtra("token").orEmpty(),
        )
        if (settings.webSocketUrl() != null) {
            SettingsStore(this).save(settings)
            startActivity(Intent(this, MainActivity::class.java).apply {
                addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            })
        }
        finish()
    }
}
