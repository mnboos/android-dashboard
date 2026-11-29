package ch.deskdash.app.data

import android.content.Context
import okhttp3.HttpUrl

data class AgentSettings(
    val host: String = "",
    val port: Int = DEFAULT_PORT,
    val token: String = "",
) {
    val isConfigured: Boolean get() = host.isNotBlank()

    /** ws://host:port/ws?token=... or `null` if the host is not a valid address. */
    fun webSocketUrl(): String? = runCatching {
        HttpUrl.Builder()
            .scheme("http") // OkHttp upgrades http:// to a WebSocket connection
            .host(host.trim())
            .port(port)
            .addPathSegment("ws")
            .apply { if (token.isNotEmpty()) addQueryParameter("token", token) }
            .build()
            .toString()
    }.getOrNull()

    companion object {
        const val DEFAULT_PORT = 8765
    }
}

class SettingsStore(context: Context) {
    private val prefs = context.getSharedPreferences("agent", Context.MODE_PRIVATE)

    fun load() = AgentSettings(
        host = prefs.getString("host", "").orEmpty(),
        port = prefs.getInt("port", AgentSettings.DEFAULT_PORT),
        token = prefs.getString("token", "").orEmpty(),
    )

    fun save(settings: AgentSettings) {
        prefs.edit()
            .putString("host", settings.host.trim())
            .putInt("port", settings.port)
            .putString("token", settings.token)
            .apply()
    }
}
