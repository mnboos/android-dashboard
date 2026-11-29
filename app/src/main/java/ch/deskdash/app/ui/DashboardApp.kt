package ch.deskdash.app.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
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
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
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
import ch.deskdash.app.data.RepoTerminals
import ch.deskdash.app.data.ScreenMessage
import ch.deskdash.app.data.Tile
import java.util.UUID
import kotlinx.coroutines.delay

private val Background = Color(0xFF020617)
private val TileDefault = Color(0xFF1E293B)
private val Muted = Color(0xFF94A3B8)
private val Accent = Color(0xFF38BDF8)
private val TileHeight = 140.dp
private val TileSpacing = 10.dp
private val PageIndicatorHeight = 20.dp
private val TerminalButtonHeight = 64.dp
private val TerminalButtonSpacing = 4.dp
private val PathTitlePrefix = Regex("""^(?:[A-Za-z]:[\\/]|[\\/]|~[\\/]|\.{1,2}[\\/]|file:)""", RegexOption.IGNORE_CASE)

@Composable
fun DashboardApp(viewModel: DashboardViewModel) {
    val settings by viewModel.settings.collectAsStateWithLifecycle()
    val state by viewModel.state.collectAsStateWithLifecycle()
    val screen by viewModel.screen.collectAsStateWithLifecycle()
    val repoTerminals by viewModel.repoTerminals.collectAsStateWithLifecycle()
    var showSettings by rememberSaveable { mutableStateOf(false) }
    var repoDialog by remember { mutableStateOf<Pair<String, String>?>(null) }
    var repoError by remember { mutableStateOf("") }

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
                    onPress = { viewModel.press(it, current.rev) },
                    onRepoLongPress = { tile ->
                        val request = UUID.randomUUID().toString()
                        repoDialog = request to tile.repository
                        repoError = if (viewModel.requestRepoTerminals(tile, current.rev, request)) {
                            ""
                        } else {
                            "The desktop agent is disconnected."
                        }
                    },
                    onPin = viewModel::pin,
                    onRefresh = viewModel::refresh,
                    onSettings = { showSettings = true },
                )
            }
        }
        repoDialog?.let { (request, repository) ->
            val result = repoTerminals?.takeIf { it.request == request }
            LaunchedEffect(request, result) {
                if (result?.done == true) repoDialog = null
                if (result == null && repoError.isBlank()) {
                    delay(15_000)
                    repoError = "The desktop agent did not respond."
                }
            }
            if (result?.done != true) {
                RepoTerminalsDialog(
                    repository = repository,
                    result = result,
                    error = repoError,
                    onDismiss = { repoDialog = null },
                    onAction = { tab ->
                        repoError = if (viewModel.repoTerminalAction(request, tab)) {
                            ""
                        } else {
                            "The desktop agent is disconnected."
                        }
                    },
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

@Composable
private fun Dashboard(
    screen: ScreenMessage,
    state: ConnectionState,
    onPress: (Tile) -> Unit,
    onRepoLongPress: (Tile) -> Unit,
    onPin: (String?) -> Unit,
    onRefresh: () -> Unit,
    onSettings: () -> Unit,
) {
    val columns = screen.columns.coerceIn(1, 8)
    Column(Modifier.fillMaxSize()) {
        Row(
            Modifier
                .fillMaxWidth()
                .padding(horizontal = 4.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Row(
                Modifier.weight(1f).horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (screen.screens.isNotEmpty() || screen.pinned) {
                    FilterChip(
                        selected = !screen.pinned,
                        onClick = { onPin(null) },
                        label = { Text("Auto", maxLines = 1) },
                    )
                    for (ref in screen.screens) {
                        val title = ref.title.ifBlank { ref.id }
                        val label = if (ref.icon.isBlank()) title else "${ref.icon} $title"
                        FilterChip(
                            selected = screen.pinned && screen.id == ref.id,
                            onClick = { onPin(ref.id) },
                            label = { Text(label, maxLines = 1) },
                        )
                    }
                }
            }
            TextButton(onClick = onRefresh) { Text("Refresh") }
            ConnectionDot(state)
            Text("⚙", color = Muted, fontSize = 24.sp, modifier = Modifier.padding(start = 12.dp).clickable(onClick = onSettings))
        }

        Spacer(Modifier.size(8.dp))

        if (screen.id == "terminal") {
            TerminalPages(screen.tiles, onPress, Modifier.weight(1f))
            return@Column
        }

        BoxWithConstraints(Modifier.weight(1f).fillMaxWidth()) {
            val rows = remember(screen.tiles, columns) { tileRows(screen.tiles, columns) }
            val rowHeight = TileHeight + TileSpacing
            val fixedRowCount = ((maxHeight + TileSpacing) / rowHeight).toInt().coerceAtLeast(1)
            val minimumRows = if (screen.id == "github" && rows.size >= 2) 2 else 1
            val rowsWithoutIndicator = fixedRowCount.coerceAtLeast(minimumRows)
            val indicatorHeight = if (rows.size > rowsWithoutIndicator) PageIndicatorHeight else 0.dp
            val pageHeight = maxHeight - indicatorHeight
            val rowsPerPage = ((pageHeight + TileSpacing) / rowHeight).toInt().coerceAtLeast(minimumRows)
            val availableTileHeight = (pageHeight - TileSpacing * (rowsPerPage - 1)) / rowsPerPage
            val tileHeight = TileHeight.coerceAtMost(availableTileHeight).coerceAtLeast(0.dp)
            val columnWidth = ((maxWidth - TileSpacing * (columns - 1)) / columns).coerceAtLeast(0.dp)
            val pages = remember(rows, rowsPerPage) { rows.chunked(rowsPerPage) }
            key(screen.id) {
                val pager = rememberPagerState { pages.size }
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    HorizontalPager(
                        state = pager,
                        modifier = Modifier.weight(1f).fillMaxWidth(),
                        verticalAlignment = Alignment.Top,
                    ) { page ->
                        Column(verticalArrangement = Arrangement.spacedBy(TileSpacing)) {
                            for (tiles in pages[page]) {
                                Row(horizontalArrangement = Arrangement.spacedBy(TileSpacing)) {
                                    for (tile in tiles) {
                                        val span = tile.span.coerceIn(1, columns)
                                        val width = columnWidth * span + TileSpacing * (span - 1)
                                        TileView(
                                            tile, onPress, Modifier.width(width).height(tileHeight),
                                            repoMetadata = screen.id == "github" &&
                                                (tile.badge.isNotBlank() || tile.sublabel == "🔒"),
                                            onLongPress = onRepoLongPress.takeIf { tile.repository.isNotBlank() },
                                        )
                                    }
                                }
                            }
                        }
                    }
                    if (pages.size > 1) {
                        Box(Modifier.height(PageIndicatorHeight), contentAlignment = Alignment.Center) {
                            Text("${(pager.currentPage + 1).coerceAtMost(pages.size)} / ${pages.size}",
                                color = Muted, fontSize = 12.sp)
                        }
                    }
                }
            }
        }

    }
}

@Composable
private fun RepoTerminalsDialog(
    repository: String,
    result: RepoTerminals?,
    error: String,
    onDismiss: () -> Unit,
    onAction: (Tile?) -> Unit,
) {
    val message = error.ifBlank { result?.error.orEmpty() }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(repository) },
        text = {
            Column(
                Modifier.heightIn(max = 320.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                if (result?.folder.orEmpty().isNotBlank()) Text(result?.folder.orEmpty(), color = Muted)
                when {
                    message.isNotBlank() -> Text(message)
                    result == null -> Text("Finding terminals…")
                    result.tabs.isEmpty() -> Text("No terminals open in this folder.")
                }
                for (tab in result?.tabs.orEmpty()) {
                    FilledTonalButton(onClick = { onAction(tab) }, modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.fillMaxWidth()) {
                            Text(terminalTabLabel(tab))
                            if (tab.sublabel.isNotBlank()) {
                                Text(tab.sublabel, style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            if (result?.folder.orEmpty().isNotBlank()) {
                TextButton(onClick = { onAction(null) }) { Text("Open new terminal") }
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Close") } },
    )
}

@Composable
private fun TerminalPages(tiles: List<Tile>, onPress: (Tile) -> Unit, modifier: Modifier = Modifier) {
    val folders = remember(tiles) {
        tiles.groupBy { tile ->
            tile.folder.ifBlank {
                if (tile.enabled) tile.label.substringAfterLast(" | ", "").trim() else ""
            }
        }.mapValues { (_, tabs) ->
            tabs.sortedBy(::isPathTitle)
        }.toSortedMap(
            compareBy<String> { it.isBlank() }.thenBy(String.CASE_INSENSITIVE_ORDER) { it }.thenBy { it },
        )
    }
    var expandedFolder by rememberSaveable { mutableStateOf<String?>(null) }
    val expandedTabs = expandedFolder?.let(folders::get)
    BackHandler(enabled = expandedTabs != null) { expandedFolder = null }
    LaunchedEffect(expandedFolder, expandedTabs == null) {
        if (expandedTabs == null) expandedFolder = null
    }
    BoxWithConstraints(modifier.fillMaxWidth()) {
        val capacity = ((maxWidth + TileSpacing) / (260.dp + TileSpacing)).toInt().coerceAtLeast(1)
        val groupsPerPage = capacity.coerceAtMost(folders.size.coerceAtLeast(1))
        val pages = remember(folders, groupsPerPage) { folders.entries.chunked(groupsPerPage) }
        val groupWidth = (maxWidth - TileSpacing * (groupsPerPage - 1)) / groupsPerPage
        val pager = rememberPagerState { pages.size }
        val folder = expandedFolder
        if (folder != null && expandedTabs != null) {
            key(folder) {
                TerminalGroup(
                    folder, expandedTabs,
                    onTitleClick = { expandedFolder = null },
                    onPress = { tile ->
                        expandedFolder = null
                        onPress(tile)
                    },
                    modifier = Modifier.fillMaxWidth(),
                    expanded = true,
                )
            }
            return@BoxWithConstraints
        }
        Column(Modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
            HorizontalPager(
                state = pager,
                key = { pages[it].first().key },
                modifier = Modifier.weight(1f).fillMaxWidth(),
                verticalAlignment = Alignment.Top,
            ) { page ->
                Row(Modifier.fillMaxSize(), horizontalArrangement = Arrangement.spacedBy(TileSpacing)) {
                    for ((folder, tabs) in pages[page]) {
                        key(folder) {
                            TerminalGroup(
                                folder, tabs,
                                onTitleClick = { expandedFolder = folder },
                                onPress = onPress,
                                modifier = Modifier.width(groupWidth),
                            )
                        }
                    }
                }
            }
            if (pages.size > 1) {
                Box(Modifier.height(PageIndicatorHeight), contentAlignment = Alignment.Center) {
                    Text(
                        "${(pager.currentPage + 1).coerceAtMost(pages.size)} / ${pages.size}",
                        color = Muted,
                        fontSize = 12.sp,
                    )
                }
            }
        }
    }
}

@Composable
private fun TerminalGroup(
    folder: String,
    tabs: List<Tile>,
    onTitleClick: () -> Unit,
    onPress: (Tile) -> Unit,
    modifier: Modifier,
    expanded: Boolean = false,
) {
    Surface(
        modifier = modifier.fillMaxHeight(),
        color = TileDefault,
        shape = RoundedCornerShape(16.dp),
    ) {
        Column(Modifier.padding(12.dp)) {
            if (folder.isNotBlank() || tabs.any { it.enabled }) {
                val newTab = tabs.firstOrNull { it.newTerminalAction.isNotBlank() }
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    TextButton(onClick = onTitleClick, modifier = Modifier.weight(1f)) {
                        if (expanded) Text("‹", modifier = Modifier.padding(end = 8.dp))
                        Text(
                            text = folderName(folder).ifBlank { "Unknown folder" },
                            style = MaterialTheme.typography.titleLarge,
                            modifier = Modifier.weight(1f),
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    if (newTab != null) {
                        IconButton(
                            onClick = { onPress(newTab.copy(id = newTab.newTerminalAction, enabled = true)) },
                            modifier = Modifier.semantics { contentDescription = "Open new terminal tab in $folder" },
                        ) {
                            Text("+", fontSize = 24.sp, color = Accent)
                        }
                    }
                }
            }
            TerminalTabButtons(tabs, onPress, Modifier.weight(1f), expanded)
        }
    }
}

private fun folderName(path: String): String {
    val trimmed = path.trimEnd('/', '\\')
    return trimmed.substringAfterLast('/').substringAfterLast('\\').ifBlank { path }
}

private fun terminalTabLabel(tile: Tile): String {
    val title = tile.label.substringBeforeLast(" | ").trim()
    val project = tile.label.substringAfterLast(" | ", "").trim()
    if (title.isNotBlank() && project.isNotBlank() &&
        (tile.folder.isBlank() || project.equals(folderName(tile.folder), ignoreCase = true))
    ) {
        return title
    }
    return tile.label
}

private fun isPathTitle(tile: Tile): Boolean {
    val title = terminalTabLabel(tile).trim().trim('"', '\'')
    return tile.enabled && (PathTitlePrefix.containsMatchIn(title) ||
        title.replace('\\', '/').trimEnd('/').equals(
            tile.folder.replace('\\', '/').trimEnd('/'), ignoreCase = true,
        ))
}

@Composable
private fun TerminalTabButtons(tiles: List<Tile>, onPress: (Tile) -> Unit, modifier: Modifier, expanded: Boolean) {
    BoxWithConstraints(modifier.fillMaxWidth()) {
        val columns = if (expanded) ((maxWidth + TileSpacing) / (240.dp + TileSpacing)).toInt().coerceAtLeast(1) else 1
        val rowHeight = TerminalButtonHeight + TerminalButtonSpacing
        val rowsWithoutIndicator = ((maxHeight + TerminalButtonSpacing) / rowHeight).toInt().coerceAtLeast(1)
        val indicatorHeight = if (tiles.size > rowsWithoutIndicator * columns) PageIndicatorHeight else 0.dp
        val availableHeight = (maxHeight - indicatorHeight).coerceAtLeast(0.dp)
        val rows = ((availableHeight + TerminalButtonSpacing) / rowHeight).toInt().coerceAtLeast(1)
        val buttonHeight = TerminalButtonHeight.coerceAtMost(availableHeight)
        val pages = remember(tiles, rows, columns) { tiles.chunked(rows * columns) }
        val pager = rememberPagerState { pages.size }
        Column(Modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
            HorizontalPager(
                state = pager,
                modifier = Modifier.weight(1f).fillMaxWidth(),
                verticalAlignment = Alignment.Top,
            ) { page ->
                Column(verticalArrangement = Arrangement.spacedBy(TerminalButtonSpacing)) {
                    for (row in pages[page].chunked(columns)) {
                        Row(horizontalArrangement = Arrangement.spacedBy(TileSpacing)) {
                            for (tile in row) {
                                TerminalTabButton(tile, onPress, Modifier.weight(1f).height(buttonHeight))
                            }
                            repeat(columns - row.size) { Spacer(Modifier.weight(1f)) }
                        }
                    }
                }
            }
            if (pages.size > 1) {
                Box(Modifier.height(PageIndicatorHeight), contentAlignment = Alignment.Center) {
                    Text("${(pager.currentPage + 1).coerceAtMost(pages.size)} / ${pages.size}", color = Muted, fontSize = 12.sp)
                }
            }
        }
    }
}

@Composable
private fun TerminalTabButton(
    tile: Tile,
    onPress: (Tile) -> Unit,
    modifier: Modifier,
) {
    val haptics = LocalHapticFeedback.current
    if (tile.enabled) {
        FilledTonalButton(
            onClick = {
                haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                onPress(tile)
            },
            modifier = modifier,
            shape = RoundedCornerShape(12.dp),
        ) {
            Text(
                terminalTabLabel(tile),
                modifier = Modifier.fillMaxWidth(),
                style = MaterialTheme.typography.titleSmall,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
        }
    } else {
        Column(modifier.padding(horizontal = 12.dp, vertical = 8.dp)) {
            Text(tile.label, color = Muted)
            if (tile.sublabel.isNotBlank()) Text(tile.sublabel, color = Muted)
        }
    }
}

private fun tileRows(tiles: List<Tile>, columns: Int): List<List<Tile>> = buildList {
    var row = mutableListOf<Tile>()
    var remaining = columns
    for (tile in tiles) {
        val span = tile.span.coerceIn(1, columns)
        if (span > remaining) {
            add(row)
            row = mutableListOf()
            remaining = columns
        }
        row.add(tile)
        remaining -= span
    }
    if (row.isNotEmpty()) add(row)
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun TileView(
    tile: Tile,
    onPress: (Tile) -> Unit,
    modifier: Modifier = Modifier,
    repoMetadata: Boolean = false,
    onLongPress: ((Tile) -> Unit)? = null,
) {
    val haptics = LocalHapticFeedback.current
    val color = parseColor(tile.color) ?: TileDefault
    val content = if (color.luminance() > 0.5f) Color.Black else Color.White
    Surface(
        shape = RoundedCornerShape(20.dp),
        color = color,
        contentColor = content,
        modifier = modifier.fillMaxWidth(),
    ) {
        Box(
            Modifier.combinedClickable(
                enabled = tile.enabled || onLongPress != null,
                role = Role.Button,
                onLongClickLabel = onLongPress?.let { "Show repository terminals" },
                onLongClick = onLongPress?.let { { it(tile) } },
                onClick = {
                    if (tile.enabled) {
                        haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                        onPress(tile)
                    }
                },
            ).padding(12.dp),
        ) {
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
                if (!repoMetadata && tile.sublabel.isNotBlank()) {
                    Text(
                        tile.sublabel, fontSize = 12.sp, color = content.copy(alpha = 0.7f), textAlign = TextAlign.Center,
                        maxLines = 2, overflow = TextOverflow.Ellipsis,
                    )
                }
            }
            if (repoMetadata) {
                if (tile.badge.isNotBlank()) {
                    Text(
                        tile.badge, color = content.copy(alpha = 0.8f), fontSize = 12.sp,
                        fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.align(Alignment.TopStart),
                    )
                }
                if (tile.sublabel.isNotBlank()) {
                    Text(tile.sublabel, fontSize = 12.sp, modifier = Modifier.align(Alignment.TopEnd))
                }
            } else if (tile.badge.isNotBlank()) {
                Text(
                    tile.badge,
                    color = Color.White,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Bold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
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
