package ch.deskdash.app.data

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** Messages exchanged with the desktop agent over the WebSocket. */
object Protocol {
    val json = Json {
        ignoreUnknownKeys = true
        isLenient = true
        coerceInputValues = true
    }

    fun parse(text: String): ScreenMessage? =
        runCatching { json.decodeFromString(ScreenMessage.serializer(), text) }
            .getOrNull()
            ?.takeIf { it.type == "screen" }

    fun parseRepoTerminals(text: String): RepoTerminals? =
        runCatching { json.decodeFromString(RepoTerminals.serializer(), text) }
            .getOrNull()
            ?.takeIf { it.type == "repo_terminals" }

    fun repoTerminals(tile: Tile, rev: Int, request: String): String = buildJsonObject {
        put("type", "repo_terminals")
        put("tile", tile.id)
        put("rev", rev)
        put("request", request)
    }.toString()

    fun repoTerminalAction(request: String, tab: Tile?): String = buildJsonObject {
        put("type", "repo_terminal_action")
        put("request", request)
        if (tab != null) put("tab", tab.id)
    }.toString()

    fun press(tile: Tile, rev: Int): String = buildJsonObject {
        put("type", "press")
        put("tile", tile.id)
        put("rev", rev)
    }.toString()

    /** Pins a screen; `null` returns to automatic, context-based switching. */
    fun pin(screenId: String?): String = buildJsonObject {
        put("type", "pin")
        put("screen", screenId?.let { JsonPrimitive(it) } ?: JsonNull)
    }.toString()

    fun refresh(): String = buildJsonObject { put("type", "refresh") }.toString()
}

@Serializable
data class ScreenMessage(
    val type: String = "screen",
    val id: String = "",
    val title: String = "",
    val subtitle: String = "",
    val columns: Int = 3,
    val tiles: List<Tile> = emptyList(),
    val screens: List<ScreenRef> = emptyList(),
    val pinned: Boolean = false,
    val rev: Int = 0,
)

@Serializable
data class Tile(
    val id: String,
    val label: String = "",
    val sublabel: String = "",
    val icon: String = "",
    val color: String = "",
    val badge: String = "",
    val span: Int = 1,
    val enabled: Boolean = false,
    val folder: String = "",
    val repository: String = "",
    val newTerminalAction: String = "",
)

@Serializable
data class RepoTerminals(
    val type: String,
    val request: String,
    val folder: String = "",
    val tabs: List<Tile> = emptyList(),
    val error: String = "",
    val done: Boolean = false,
    val action: Boolean = false,
)

@Serializable
data class ScreenRef(
    val id: String,
    val title: String = "",
    val icon: String = "",
)
