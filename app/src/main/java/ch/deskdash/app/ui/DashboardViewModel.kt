package ch.deskdash.app.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import ch.deskdash.app.data.AgentConnection
import ch.deskdash.app.data.AgentSettings
import ch.deskdash.app.data.ConnectionState
import ch.deskdash.app.data.Protocol
import ch.deskdash.app.data.ScreenMessage
import ch.deskdash.app.data.SettingsStore
import ch.deskdash.app.data.Tile
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

class DashboardViewModel(app: Application) : AndroidViewModel(app) {
    private val store = SettingsStore(app)
    private val connection = AgentConnection(viewModelScope)

    private val _settings = MutableStateFlow(store.load())
    val settings: StateFlow<AgentSettings> = _settings.asStateFlow()

    val state: StateFlow<ConnectionState> = connection.state
    val screen: StateFlow<ScreenMessage?> = connection.screen

    init {
        connection.connect(_settings.value)
    }

    fun press(tile: Tile) {
        val rev = screen.value?.rev ?: return
        if (tile.enabled) connection.send(Protocol.press(tile, rev))
    }

    fun pin(screenId: String?) {
        connection.send(Protocol.pin(screenId))
    }

    fun refresh() {
        connection.send(Protocol.refresh())
    }

    fun updateSettings(settings: AgentSettings) {
        store.save(settings)
        _settings.value = settings
        connection.connect(settings)
    }

    override fun onCleared() {
        connection.close()
    }
}
