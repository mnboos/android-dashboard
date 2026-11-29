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
    val repoTerminals = connection.repoTerminals

    init {
        connection.connect(_settings.value)
    }

    fun press(tile: Tile, rev: Int) {
        if (tile.enabled) connection.send(Protocol.press(tile, rev))
    }

    fun requestRepoTerminals(tile: Tile, rev: Int, request: String) =
        connection.send(Protocol.repoTerminals(tile, rev, request))

    fun repoTerminalAction(request: String, tab: Tile?) =
        connection.send(Protocol.repoTerminalAction(request, tab))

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

    fun reloadSettings() {
        val saved = store.load()
        if (saved == _settings.value) return
        _settings.value = saved
        connection.connect(saved)
    }

    override fun onCleared() {
        connection.close()
    }
}
