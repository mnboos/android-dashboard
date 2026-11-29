package ch.deskdash.app.data

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.util.concurrent.TimeUnit

sealed interface ConnectionState {
    data object NotConfigured : ConnectionState
    data object Connecting : ConnectionState
    data object Connected : ConnectionState
    data class Failed(val reason: String) : ConnectionState
}

/** Keeps a WebSocket to the agent open and reconnects with backoff when it drops. */
class AgentConnection(private val scope: CoroutineScope) {
    private val client = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .pingInterval(15, TimeUnit.SECONDS)
        .build()

    private val _state = MutableStateFlow<ConnectionState>(ConnectionState.NotConfigured)
    val state: StateFlow<ConnectionState> = _state.asStateFlow()

    private val _screen = MutableStateFlow<ScreenMessage?>(null)
    val screen: StateFlow<ScreenMessage?> = _screen.asStateFlow()

    private val _repoTerminals = MutableStateFlow<RepoTerminals?>(null)
    val repoTerminals: StateFlow<RepoTerminals?> = _repoTerminals.asStateFlow()

    @Volatile private var socket: WebSocket? = null
    private var job: Job? = null

    fun connect(settings: AgentSettings) {
        job?.cancel()
        socket?.cancel()
        _screen.value = null
        _repoTerminals.value = null
        val url = settings.webSocketUrl()
        if (!settings.isConfigured || url == null) {
            _state.value = ConnectionState.NotConfigured
            return
        }
        job = scope.launch { runLoop(url) }
    }

    fun send(text: String): Boolean = socket?.send(text) ?: false

    fun close() {
        job?.cancel()
        socket?.close(1000, null)
        client.dispatcher.executorService.shutdown()
    }

    private suspend fun runLoop(url: String) {
        var backoffMs = INITIAL_BACKOFF_MS
        while (currentCoroutineContext().isActive) {
            _state.value = ConnectionState.Connecting
            val closed = CompletableDeferred<String>()
            val ws = client.newWebSocket(Request.Builder().url(url).build(), object : WebSocketListener() {
                override fun onOpen(webSocket: WebSocket, response: Response) {
                    backoffMs = INITIAL_BACKOFF_MS
                    _state.value = ConnectionState.Connected
                }

                override fun onMessage(webSocket: WebSocket, text: String) {
                    Protocol.parseRepoTerminals(text)?.let { result ->
                        val previous = _repoTerminals.value
                        _repoTerminals.value = if (result.action && previous?.request == result.request) {
                            result.copy(folder = previous.folder, tabs = previous.tabs)
                        } else {
                            result
                        }
                        return
                    }
                    Protocol.parse(text)?.let { _screen.value = it }
                }

                override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                    webSocket.close(1000, null)
                }

                override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                    closed.complete(reason.ifEmpty { "Connection closed" })
                }

                override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                    closed.complete(
                        when (response?.code) {
                            401 -> "Invalid token - check the settings"
                            null -> t.message ?: t.javaClass.simpleName
                            else -> "HTTP ${response.code}"
                        }
                    )
                }
            })
            socket = ws
            try {
                val reason = closed.await()
                _state.value = ConnectionState.Failed(reason)
            } finally {
                ws.cancel()
                socket = null
            }
            delay(backoffMs)
            backoffMs = (backoffMs * 2).coerceAtMost(MAX_BACKOFF_MS)
        }
    }

    private companion object {
        const val INITIAL_BACKOFF_MS = 1_000L
        const val MAX_BACKOFF_MS = 15_000L
    }
}
