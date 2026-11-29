package ch.deskdash.app.ui

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import ch.deskdash.app.data.AgentSettings
import ch.deskdash.app.data.ConnectionState
import ch.deskdash.app.data.ScreenMessage
import ch.deskdash.app.data.Tile

private val Background = Color(0xFF020617)
private val TileDefault = Color(0xFF1E293B)
private val Muted = Color(0xFF94A3B8)
private val Accent = Color(0xFF38BDF8)

@Composable
fun DashboardApp(viewModel: DashboardViewModel) {
    val settings by viewModel.settings.collectAsStateWithLifecycle()
    val state by viewModel.state.collectAsStateWithLifecycle()
    val screen by viewModel.screen.collectAsStateWithLifecycle()
    var showSettings by rememberSaveable { mutableStateOf(false) }

    LaunchedEffect(settings.isConfigured) {
        if (!settings.isConfigured) showSettings = true
    }

    MaterialTheme(colorScheme = darkColorScheme(primary = Accent, background = Background, surface = TileDefault)) {
        Box(
            Modifier
                .fillMaxSize()
                .background(Background)
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .padding(12.dp)
        ) {
            val current = screen
            if (current == null) {
                StatusView(state, settings, onSettings = { showSettings = true })
            } else {
                Dashboard(
                    screen = current,
                    state = state,
                    onPress = viewModel::press,
                    onPin = viewModel::pin,
                    onRefresh = viewModel::refresh,
                    onSettings = { showSettings = true },
                )
            }
        }
        if (showSettings) {
            SettingsDialog(
                initial = settings,
                onDismiss = { showSettings = false },
                onSave = {
                    viewModel.updateSettings(it)
                    showSettings = false
                },
            )
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun Dashboard(
    screen: ScreenMessage,
    state: ConnectionState,
    onPress: (Tile) -> Unit,
    onPin: (String?) -> Unit,
    onRefresh: () -> Unit,
    onSettings: () -> Unit,
) {
    val columns = screen.columns.coerceIn(1, 8)
    Column(Modifier.fillMaxSize()) {
        // Header: tap to refresh data, long-press for settings.
        Row(
            Modifier
                .fillMaxWidth()
                .combinedClickable(onClick = onRefresh, onLongClick = onSettings)
                .padding(horizontal = 4.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(Modifier.weight(1f)) {
                Text(
                    screen.title, color = Color.White, fontSize = 26.sp, fontWeight = FontWeight.Bold,
                    maxLines = 1, overflow = TextOverflow.Ellipsis,
                )
                if (screen.subtitle.isNotBlank()) {
                    Text(screen.subtitle, color = Muted, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }
            if (screen.pinned) {
                Text("📌", fontSize = 20.sp, modifier = Modifier.padding(horizontal = 8.dp).clickable { onPin(null) })
            }
            ConnectionDot(state)
            Text("⚙", color = Muted, fontSize = 24.sp, modifier = Modifier.padding(start = 12.dp).clickable(onClick = onSettings))
        }

        Spacer(Modifier.size(8.dp))

        LazyVerticalGrid(
            columns = GridCells.Fixed(columns),
            modifier = Modifier.weight(1f),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            items(screen.tiles, key = { it.id }, span = { GridItemSpan(it.span.coerceIn(1, columns)) }) { tile ->
                TileView(tile, onPress)
            }
        }

        if (screen.screens.size > 1) {
            ScreenTabs(screen, onPin)
        }
    }
}

@Composable
private fun TileView(tile: Tile, onPress: (Tile) -> Unit) {
    val haptics = LocalHapticFeedback.current
    val color = parseColor(tile.color) ?: TileDefault
    val content = if (color.luminance() > 0.5f) Color.Black else Color.White
    Surface(
        onClick = {
            haptics.performHapticFeedback(HapticFeedbackType.LongPress)
            onPress(tile)
        },
        enabled = tile.enabled,
        shape = RoundedCornerShape(20.dp),
        color = color,
        contentColor = content,
        modifier = Modifier.fillMaxWidth().heightIn(min = 104.dp),
    ) {
        Box(Modifier.padding(12.dp)) {
            Column(
                Modifier.fillMaxWidth().align(Alignment.Center),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center,
            ) {
                if (tile.icon.isNotBlank()) Text(tile.icon, fontSize = 34.sp)
                if (tile.label.isNotBlank()) {
                    Text(
                        tile.label, fontSize = 17.sp, fontWeight = FontWeight.SemiBold, textAlign = TextAlign.Center,
                        maxLines = 2, overflow = TextOverflow.Ellipsis,
                    )
                }
                if (tile.sublabel.isNotBlank()) {
                    Text(
                        tile.sublabel, fontSize = 12.sp, color = content.copy(alpha = 0.7f), textAlign = TextAlign.Center,
                        maxLines = 2, overflow = TextOverflow.Ellipsis,
                    )
                }
            }
            if (tile.badge.isNotBlank()) {
                Text(
                    tile.badge, color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Bold,
                    modifier = Modifier
                        .align(Alignment.TopEnd)
                        .clip(RoundedCornerShape(50))
                        .background(Color(0xFFDC2626))
                        .padding(horizontal = 8.dp, vertical = 2.dp),
                )
            }
        }
    }
}

@Composable
private fun ScreenTabs(screen: ScreenMessage, onPin: (String?) -> Unit) {
    LazyRow(
        Modifier.fillMaxWidth().padding(top = 10.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        contentPadding = PaddingValues(horizontal = 2.dp),
    ) {
        item { Chip("✨ Auto", selected = !screen.pinned) { onPin(null) } }
        items(screen.screens, key = { it.id }) { ref ->
            val label = listOf(ref.icon, ref.title.ifBlank { ref.id }).filter { it.isNotBlank() }.joinToString(" ")
            Chip(label, selected = screen.pinned && ref.id == screen.id) { onPin(ref.id) }
        }
    }
}

@Composable
private fun Chip(label: String, selected: Boolean, onClick: () -> Unit) {
    Text(
        label,
        color = if (selected) Color.Black else Color.White,
        fontSize = 14.sp,
        maxLines = 1,
        modifier = Modifier
            .clip(RoundedCornerShape(50))
            .background(if (selected) Accent else TileDefault)
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 8.dp),
    )
}

@Composable
private fun ConnectionDot(state: ConnectionState) {
    val color = when (state) {
        ConnectionState.Connected -> Color(0xFF22C55E)
        ConnectionState.Connecting -> Color(0xFFF59E0B)
        else -> Color(0xFFEF4444)
    }
    Box(Modifier.size(12.dp).clip(CircleShape).background(color))
}

@Composable
private fun StatusView(state: ConnectionState, settings: AgentSettings, onSettings: () -> Unit) {
    Column(
        Modifier.fillMaxSize(),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Text("🖥️", fontSize = 56.sp)
        Spacer(Modifier.size(12.dp))
        val (title, detail) = when (state) {
            ConnectionState.NotConfigured -> "Not configured" to "Enter the address of the computer running the agent."
            ConnectionState.Connecting -> "Connecting…" to "${settings.host}:${settings.port}"
            ConnectionState.Connected -> "Connected" to "Waiting for the first screen…"
            is ConnectionState.Failed -> "Cannot reach the agent" to "${settings.host}:${settings.port}\n${state.reason}"
        }
        Text(title, color = Color.White, fontSize = 22.sp, fontWeight = FontWeight.Bold)
        Text(detail, color = Muted, fontSize = 14.sp, textAlign = TextAlign.Center, modifier = Modifier.padding(16.dp))
        TextButton(onClick = onSettings) { Text("Settings") }
    }
}

@Composable
private fun SettingsDialog(initial: AgentSettings, onDismiss: () -> Unit, onSave: (AgentSettings) -> Unit) {
    var host by remember { mutableStateOf(initial.host) }
    var port by remember { mutableStateOf(initial.port.toString()) }
    var token by remember { mutableStateOf(initial.token) }
    val portValue = port.toIntOrNull()?.takeIf { it in 1..65535 }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Agent connection") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = host, onValueChange = { host = it.trim() }, singleLine = true,
                    label = { Text("Computer IP / hostname") },
                    placeholder = { Text("192.168.1.20") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                )
                Row {
                    OutlinedTextField(
                        value = port, onValueChange = { port = it.filter(Char::isDigit).take(5) }, singleLine = true,
                        label = { Text("Port") }, isError = portValue == null,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                        modifier = Modifier.width(110.dp),
                    )
                }
                OutlinedTextField(
                    value = token, onValueChange = { token = it }, singleLine = true,
                    label = { Text("Token (server.token)") },
                    visualTransformation = PasswordVisualTransformation(),
                )
            }
        },
        confirmButton = {
            TextButton(
                enabled = host.isNotBlank() && portValue != null,
                onClick = { onSave(AgentSettings(host, portValue ?: AgentSettings.DEFAULT_PORT, token)) },
            ) { Text("Connect") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}

private fun parseColor(value: String): Color? {
    if (value.isBlank()) return null
    return runCatching { Color(android.graphics.Color.parseColor(value.trim())) }.getOrNull()
}
