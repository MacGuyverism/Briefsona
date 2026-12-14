package com.macguyverism.briefsona

import android.content.ComponentName
import android.content.Context
import android.media.AudioDeviceCallback
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.net.Uri
import android.os.Bundle
import android.os.StatFs
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.emptyPreferences
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.media3.common.MediaItem
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.io.File
import java.net.URI
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.util.Locale
import java.util.concurrent.Executor

private val backgrounds = listOf(Color(0xff151517), Color(0xff141c26), Color(0xff211a16))
private val cards = listOf(Color(0xff262628), Color(0xff242f3c), Color(0xff332820))
private val accents = listOf(Color(0xffffb340), Color(0xff55caff), Color(0xffff4949),
    Color(0xff51e69a), Color(0xffb58aff), Color(0xffeeeeee))
internal val green = Color(0xff51e69a)
private val blue = Color(0xff55caff)
private val muted = Color(0xffb6b5b5)
private val shape = RoundedCornerShape(14.dp)
private val speeds = listOf(0.75f, 1f, 1.25f, 1.5f, 1.75f, 2f)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { Briefsona() }
    }
}

@Composable
private fun Briefsona() {
    val context = LocalContext.current
    val prefs by context.settings.data.collectAsState(emptyPreferences())
    val library = remember { Library.get(context).episodes() }
    val items by library.observe().collectAsState(emptyList())
    val scope = rememberCoroutineScope()
    val save: (suspend (androidx.datastore.preferences.core.MutablePreferences) -> Unit) -> Unit = { change ->
        scope.launch { context.settings.edit(change) }
    }
    val background = (prefs[Prefs.background] ?: 0).coerceIn(backgrounds.indices)
    val accent = accents[(prefs[Prefs.accent] ?: 0).coerceIn(accents.indices)]
    val wifi = prefs[Prefs.wifi] ?: false
    val endpoint = prefs[Prefs.endpoint] ?: BuildConfig.PROJECT_ORIGIN.takeIf { it.isNotBlank() }
    val status = prefs[Prefs.status].orEmpty()
    var screen by rememberSaveable { mutableStateOf("Radio") }
    val editorNavigation = remember { EditorNavigationGuard() }
    val screenState = rememberSaveableStateHolder()
    var controller by remember { mutableStateOf<MediaController?>(null) }
    var position by remember { mutableLongStateOf(0L) }
    var playing by remember { mutableStateOf(false) }
    var liveId by remember { mutableStateOf<String?>(null) }
    var today by remember { mutableStateOf(LocalDate.now()) }
    val stations = remember(context) { StationDatabase.get(context).observe() }.collectAsState(emptyList())
    val morning = remember(stations.value) {
        stations.value.firstOrNull { it.id == StationProfile.morningCommute.id }?.decode() ?: StationProfile.morningCommute
    }
    val profiles = listOf(morning) + stations.value.filter { it.id != morning.id }.map { it.decode() }
    val loaded = profiles.firstOrNull { it.id == prefs[Prefs.loadedStation] } ?: morning
    fun loadProfile(profile: StationProfile) {
        if (profile.id != loaded.id) controller?.pause()
        save { it[Prefs.loadedStation] = profile.id }
        screen = "Radio"
    }
    // The legacy archive belongs exclusively to the built-in station.
    val archive = items.filter { it.id.startsWith("private/${loaded.id}/") || (loaded.id == morning.id && !it.id.startsWith("private/")) }
    val visible = archive.filter { (it.remote || it.local != null) && it.date >= today.minusDays(6).toString() }
    val active = archive.firstOrNull { it.id == liveId }
    val selected = visible.firstOrNull { it.id == prefs[Prefs.selected] }
    val chosen = if (playing) active ?: selected ?: visible.firstOrNull() else selected ?: active ?: visible.firstOrNull()
    val segmentList = remember(chosen?.chapters) { runCatching { chapters(chosen?.chapters.orEmpty()) }.getOrDefault(emptyList()) }
    val displayedPosition = if (chosen?.id == active?.id) position else chosen?.position ?: 0

    DisposableEffect(context) {
        val token = SessionToken(context, ComponentName(context, PlaybackService::class.java))
        val future = MediaController.Builder(context, token).buildAsync()
        future.addListener({ controller = runCatching { future.get() }.getOrNull() },
            Executor { command -> context.mainExecutorCompat(command) })
        onDispose { MediaController.releaseFuture(future) }
    }
    LaunchedEffect(controller) {
        val player = controller ?: return@LaunchedEffect
        while (true) {
            position = player.currentPosition
            playing = player.isPlaying
            liveId = player.currentMediaItem?.mediaId
            today = LocalDate.now()
            delay(if (playing) 250 else 750)
        }
    }
    DisposableEffect(endpoint, wifi) {
        val manager = context.getSystemService(android.net.ConnectivityManager::class.java)
        val callback = object : android.net.ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: android.net.Network) {
                if (endpoint != null) Retrieval.request(context)
            }
        }
        manager.registerDefaultNetworkCallback(callback)
        onDispose { manager.unregisterNetworkCallback(callback) }
    }
    LaunchedEffect(loaded.id, endpoint, wifi, prefs[Prefs.auto], prefs[Prefs.retention]) {
        if (endpoint != null) {
            Retrieval.schedule(context)
            Retrieval.request(context)
        }
    }
    LaunchedEffect(Unit) { StationBackup.schedule(context) }
    LifecycleResumeEffect(endpoint, wifi) {
        if (endpoint != null && System.currentTimeMillis() - (prefs[Prefs.lastSync] ?: 0) > 300_000) {
            Retrieval.request(context)
        }
        onPauseOrDispose { }
    }

    fun select(episode: Episode) {
        save { it[Prefs.selected] = episode.id }
        if (active?.id != episode.id && episode.local?.let { !File(it).isFile } != false) {
            Retrieval.request(context, episode.id, station = loaded.id)
            return
        }
        val player = controller ?: return
        if (player.currentMediaItem?.mediaId != episode.id) {
            val file = episode.local?.let(::File)?.takeIf { it.isFile } ?: return
            val segments = runCatching { chapters(episode.chapters) }.getOrDefault(emptyList())
            val start = resumePosition(episode.position, episode.duration, prefs[Prefs.resume] ?: true)
            val media = MediaItem.Builder().setMediaId(episode.id).setUri(Uri.fromFile(file))
                .setMediaMetadata(PlaybackService.metadata(segments, start, if (episode.id.startsWith("private/")) loaded.name else "Morning Edition")).build()
            player.setMediaItem(media, start)
            player.setPlaybackSpeed(prefs[Prefs.speed] ?: 1f)
            player.prepare()
            player.pause()
        }
    }

    MaterialTheme(colorScheme = darkColorScheme(primary = accent, onPrimary = Color.Black,
        background = backgrounds[background], surface = cards[background], onSurface = Color(0xffeeeeee),
        surfaceVariant = cards[background], onSurfaceVariant = muted)) {
        Scaffold(containerColor = backgrounds[background], bottomBar = {
            NavigationBar(containerColor = backgrounds[background]) {
                listOf("Stations" to "☷", "Radio" to "◉", "Settings" to "⚙").forEach { (label, icon) ->
                    NavigationBarItem(selected = screen == label, onClick = { if (screen != label) editorNavigation.leave { screen = label } },
                        icon = { Text(icon, fontSize = 23.sp) }, label = { Text(label) },
                        colors = NavigationBarItemDefaults.colors(indicatorColor = accent.copy(alpha = .14f),
                            selectedIconColor = accent, selectedTextColor = accent))
                }
            }
        }) { insets ->
            BoxWithConstraints(Modifier.padding(insets).fillMaxSize()) {
                val viewportHeight = maxHeight
                val scroll = rememberScrollState()
                val pageModifier = if (screen == "Radio" && viewportHeight >= 570.dp &&
                    LocalDensity.current.fontScale <= 1.15f) Modifier.fillMaxSize()
                    else Modifier.fillMaxSize().verticalScroll(scroll)
                Column(pageModifier.padding(horizontal = 16.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    if (screen != "Stations") Text(screen.uppercase(), modifier = Modifier.align(Alignment.CenterHorizontally), color = accent, fontWeight = FontWeight.Bold,
                        letterSpacing = 3.sp, fontSize = 24.sp)
                    when (screen) {
                        "Radio" -> Radio(
                            loaded, profiles, ::loadProfile, today, visible, chosen, segmentList, displayedPosition, playing,
                            controller != null, prefs[Prefs.speed] ?: 1f,
                            showCaptions = prefs[Prefs.captions] ?: false,
                            onSelect = ::select,
                            onPlay = {
                                chosen?.let {
                                    if (controller?.currentMediaItem?.mediaId == it.id) {
                                        if (controller?.isPlaying == true) controller?.pause() else controller?.play()
                                    } else {
                                        select(it)
                                        if (it.local?.let { path -> File(path).isFile } == true) controller?.play()
                                    }
                                }
                            },
                            onSeek = { value ->
                                chosen?.takeIf { it.local != null }?.let {
                                    select(it)
                                    controller?.seekTo(value.coerceIn(0, it.duration))
                                }
                            },
                            onSpeed = {
                                val speed = speeds[(speeds.indexOf(prefs[Prefs.speed] ?: 1f) + 1) % speeds.size]
                                controller?.setPlaybackSpeed(speed)
                                save { it[Prefs.speed] = speed }
                            }
                        )
                        "Stations" -> screenState.SaveableStateProvider("station-pages") {
                            StationPages(scroll, viewportHeight, stations.value, morning, loaded.id,
                                status = status,
                                retrievePublished = if (endpoint != null) {
                                    { Retrieval.request(context, "", station = loaded.id) }
                                } else null,
                                loadStation = ::loadProfile, navigationGuard = editorNavigation) {
                                Stations(if (loaded.id == morning.id) status else "", visible, prefs, endpoint != null, loaded, {
                                    Retrieval.request(context, "", station = loaded.id)
                                })
                            }
                        }
                        else -> Settings(prefs, items, save, controller)
                    }
                    Spacer(Modifier.height(4.dp))
                }
            }
        }
    }
}

private fun Context.mainExecutorCompat(command: Runnable) {
    android.os.Handler(mainLooper).post(command)
}

@Composable
internal fun Panel(content: @Composable ColumnScope.() -> Unit) {
    Column(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface, shape).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp), content = content)
}

@Composable
private fun StationSelector(station: StationProfile, profiles: List<StationProfile>, select: (StationProfile) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    Panel {
        Box {
            Row(Modifier.fillMaxWidth().clickable { expanded = true }, verticalAlignment = Alignment.CenterVertically) {
                StationIcon(station.icon, station.iconColor)
                Text(station.name, Modifier.weight(1f).padding(horizontal = 12.dp),
                    style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                Text("⌄")
            }
            DropdownMenu(expanded, { expanded = false }) {
                profiles.forEach { item -> DropdownMenuItem(text = { Text(item.name) }, onClick = { expanded = false; select(item) }) }
            }
        }
    }
}

@Composable
private fun Radio(
    station: StationProfile, profiles: List<StationProfile>, selectStation: (StationProfile) -> Unit, today: LocalDate, items: List<Episode>, episode: Episode?, segments: List<Chapter>, position: Long,
    playing: Boolean, connected: Boolean, speed: Float, showCaptions: Boolean, onSelect: (Episode) -> Unit,
    onPlay: () -> Unit, onSeek: (Long) -> Unit, onSpeed: () -> Unit
) {
    val accent = MaterialTheme.colorScheme.primary
    val duration = episode?.duration ?: 0
    val index = chapterIndex(segments.map { it.start }, position)
    val captions = remember(episode?.chapters, showCaptions) {
        val array = if (showCaptions) runCatching { JSONObject(episode?.chapters.orEmpty()).optJSONArray("captions") }.getOrNull() else null
        if (array == null) emptyList() else List(array.length()) { array.optJSONObject(it) }.filterNotNull()
    }
    val chapter = segments.getOrNull(index)
    var dayMenu by remember { mutableStateOf<List<Episode>>(emptyList()) }
    var all by rememberSaveable { mutableStateOf(false) }
    StationSelector(station, profiles, selectStation)
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        for (days in 6 downTo 0) {
            val date = today.minusDays(days.toLong())
            val editions = items.filter { it.date == date.toString() }
            val selected = episode?.date == date.toString()
            val label = date.format(DateTimeFormatter.ofPattern("EEE")).uppercase()
            val card = if (selected) accent.copy(alpha = .18f) else MaterialTheme.colorScheme.surface
            Column(Modifier.weight(1f).background(card, shape)
                .border(1.dp, if (selected) accent else muted.copy(alpha = .18f), shape)
                .clickable(enabled = editions.isNotEmpty()) {
                    if (editions.size == 1) onSelect(editions.first()) else dayMenu = editions
                }.padding(vertical = 8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Text(label, fontSize = 10.sp, color = if (selected) accent else muted, maxLines = 1)
                Text(date.dayOfMonth.toString(), fontSize = 19.sp, color = if (selected) accent else Color.White)
                val local = editions.any { it.local != null }
                val remote = editions.any { it.remote }
                Row {
                    if (local) Text("●", color = green, fontSize = 9.sp)
                    if (remote) Text("●", color = blue, fontSize = 9.sp)
                    if (!local && !remote) Text("–", color = muted, fontSize = 9.sp)
                }
            }
        }
    }
    if (dayMenu.isNotEmpty()) AlertDialog(onDismissRequest = { dayMenu = emptyList() },
        title = { Text("Select edition") }, text = {
            Column {
                dayMenu.forEach { item ->
                    TextButton(onClick = { onSelect(item); dayMenu = emptyList() }) {
                        Text("${if (item.id.startsWith("private/")) station.name else "Morning Edition"} · ${localTime(item.published)}")
                    }
                }
            }
        }, confirmButton = { TextButton(onClick = { dayMenu = emptyList() }) { Text("Close") } })

    val display: @Composable () -> Unit = {
        Column(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface, shape)
            .border(1.dp, muted.copy(alpha = .18f), shape).padding(15.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(episode?.date?.let { LocalDate.parse(it).format(DateTimeFormatter.ofPattern("MMM d")).uppercase() + " · " + (if (episode.id.startsWith("private/")) station.name.uppercase() else "MORNING EDITION") }
                    ?: station.name.uppercase(), color = accent, fontSize = 13.sp)
                if (bluetoothConnected()) Text("Bluetooth", color = blue, fontSize = 13.sp)
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(chapter?.title ?: if (episode != null) "Morning Edition" else "No broadcast available",
                        color = accent, fontWeight = FontWeight.Bold, fontSize = 26.sp, maxLines = 2)
                    chapter?.let { Text(it.reporter, color = muted) }
                }
                chapter?.let { OnAirPortrait(it.reporter) }
            }
            val fraction = if (duration > 0) (position.toFloat() / duration).coerceIn(0f, 1f) else 0f
            captions.lastOrNull { position >= it.optLong("start_ms") && position < it.optLong("end_ms") }?.let { cue ->
                key(cue) { Text(cue.optString("text"), Modifier.heightIn(max = 72.dp).verticalScroll(rememberScrollState()),
                    color = MaterialTheme.colorScheme.onSurface) }
            }
            var seek by remember { mutableStateOf<Float?>(null) }
            Slider(value = seek ?: fraction, onValueChange = { seek = it },
                onValueChangeFinished = { seek?.let { onSeek((it * duration).toLong()) }; seek = null },
                enabled = duration > 0 && episode?.local != null,
                modifier = Modifier.height(32.dp).semantics { contentDescription = "Playback position" })
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(clock(position), color = accent)
                Text(clock(duration), color = accent)
            }
        }
    }
    val controls: @Composable () -> Unit = {
        Column(verticalArrangement = Arrangement.spacedBy(9.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically) {
                Control("│◀", "Previous segment", index > 0) { onSeek(segments[index - 1].start) }
                Control("↶ 15", "Rewind 15 seconds", episode?.local != null) { onSeek(position - 15_000) }
                FilledTonalButton(colors = ButtonDefaults.filledTonalButtonColors(containerColor = accent.copy(alpha = .18f)), onClick = onPlay, enabled = connected && episode != null,
                    modifier = Modifier.size(76.dp).semantics {
                        contentDescription = if (playing) "Pause" else if (episode?.local == null) "Download" else "Play"
                    }, shape = CircleShape, contentPadding = PaddingValues(0.dp)) {
                    Text(if (playing) "Ⅱ" else if (episode?.local == null) "↓" else "▶", color = accent, fontSize = 30.sp)
                }
                Control("30 ↷", "Forward 30 seconds", episode?.local != null) { onSeek(position + 30_000) }
                Control("▶│", "Next segment", index + 1 < segments.size) { onSeek(segments[index + 1].start) }
            }
            if (segments.isNotEmpty()) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically) {
                    Text("SEGMENT ${index + 1} OF ${segments.size}", fontSize = 12.sp, color = muted)
                    TextButton(onClick = { all = !all }) { Text(if (all) "Hide" else "All (${segments.size})") }
                }
                BoxWithConstraints {
                    val width = maxWidth * .43f
                    val gap = if (segments.size == 2) maxWidth - width * 2 else 8.dp
                    val scroll = rememberScrollState()
                    val centeredOffset = with(LocalDensity.current) {
                        ((width + gap) * index - (maxWidth - width) / 2).roundToPx()
                    }
                    LaunchedEffect(episode?.id, segments, index, centeredOffset) {
                        snapshotFlow { scroll.maxValue }.collect { limit ->
                            if (limit != Int.MAX_VALUE) {
                                val target = when (index) {
                                    0 -> 0
                                    segments.lastIndex -> limit
                                    else -> centeredOffset.coerceIn(0, limit)
                                }
                                scroll.animateScrollTo(target)
                            }
                        }
                    }
                    Row(Modifier.horizontalScroll(scroll), horizontalArrangement = Arrangement.spacedBy(gap)) {
                        segments.forEachIndexed { i, segment ->
                            val selected = i == index
                            Column(Modifier.width(width).heightIn(min = 64.dp)
                                .background(if (selected) accent.copy(alpha = .17f) else MaterialTheme.colorScheme.surface, shape)
                                .border(1.dp, if (selected) accent else muted.copy(alpha = .25f), shape)
                                .clickable(enabled = episode?.local != null) { onSeek(segment.start) }.padding(8.dp),
                                verticalArrangement = Arrangement.Center) {
                                Text("${i + 1} · ${clock(segment.start)}", fontSize = 11.sp,
                                    color = if (selected) accent else muted)
                                Text(segment.title, fontSize = 13.sp, maxLines = 2,
                                    overflow = TextOverflow.Ellipsis)
                            }
                        }
                    }
                }
                if (all) AlertDialog(onDismissRequest = { all = false }, title = { Text("Segments") },
                    text = { Column(Modifier.verticalScroll(rememberScrollState())) {
                        segments.forEach { segment ->
                            TextButton(onClick = { onSeek(segment.start); all = false }) {
                                Text("${clock(segment.start)}  ${segment.title} · ${segment.reporter}")
                            }
                        }
                    } }, confirmButton = { TextButton(onClick = { all = false }) { Text("Close") } })
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = onSpeed) { Text("${speed}×") }
                Text(if (episode?.local != null) "● OFFLINE READY" else if (episode != null) "● DOWNLOAD REQUIRED" else "",
                    color = if (episode?.local != null) green else blue, fontSize = 12.sp)
            }
        }
    }
    display()
    controls()
}

@Composable
private fun Control(text: String, label: String, enabled: Boolean, action: () -> Unit) {
    TextButton(onClick = action, enabled = enabled, contentPadding = PaddingValues(2.dp),
        modifier = Modifier.sizeIn(minWidth = 48.dp, minHeight = 48.dp).semantics { contentDescription = label }) {
        Text(text, fontSize = 15.sp)
    }
}

@Composable
private fun bluetoothConnected(): Boolean {
    val context = LocalContext.current
    val manager = remember { context.getSystemService(AudioManager::class.java) }
    fun connected() = manager.getDevices(AudioManager.GET_DEVICES_OUTPUTS).any {
        it.type in intArrayOf(AudioDeviceInfo.TYPE_BLUETOOTH_A2DP, AudioDeviceInfo.TYPE_BLUETOOTH_SCO,
            AudioDeviceInfo.TYPE_BLE_HEADSET, AudioDeviceInfo.TYPE_BLE_SPEAKER)
    }
    var found by remember { mutableStateOf(connected()) }
    DisposableEffect(manager) {
        val callback = object : AudioDeviceCallback() {
            override fun onAudioDevicesAdded(addedDevices: Array<out AudioDeviceInfo>) { found = connected() }
            override fun onAudioDevicesRemoved(removedDevices: Array<out AudioDeviceInfo>) { found = connected() }
        }
        manager.registerAudioDeviceCallback(callback, android.os.Handler(context.mainLooper))
        onDispose { manager.unregisterAudioDeviceCallback(callback) }
    }
    return found
}

@Composable
internal fun productionSummary(status: String): String {
    val json = remember(status) { runCatching { JSONObject(status) }.getOrNull() }
    val state = json?.optString("state")
    val idle = state in listOf("Ready", "Failed", "Expired")
    val heartbeat = json?.optString("heartbeat_at").orEmpty()
    var now by remember { mutableStateOf(Instant.now()) }
    LaunchedEffect(Unit) { while (true) { delay(15_000); now = Instant.now() } }
    val heartbeatStale = runCatching { Instant.parse(heartbeat).plusSeconds(120) < now }.getOrDefault(false)
    val releasedDay = runCatching { LocalDate.parse(json?.optString("date")) }.getOrNull()
    val nextStart = runCatching { Instant.parse(json?.optString("next_production_at")) }.getOrNull()
    return when {
        releasedDay != null && releasedDay < LocalDate.now().minusDays(6) -> "Expired"
        state in listOf("In progress", "Awaiting release") && heartbeatStale -> "Delayed"
        idle && nextStart != null && now >= nextStart -> "Delayed"
        else -> state ?: "Scheduled"
    }
}

@Composable
private fun Stations(status: String, episodes: List<Episode>, prefs: Preferences, configured: Boolean, station: StationProfile,
    retrieve: () -> Unit) {
    val json = remember(status) { runCatching { JSONObject(status) }.getOrNull() }
    val idle = json?.optString("state") in listOf("Ready", "Failed", "Expired")
    val next = json?.optString(if (idle) "next_release_at" else "release_at").orEmpty()
    val production = json?.optString(if (idle) "next_production_at" else "production_at").orEmpty()
    val latest = episodes.firstOrNull()
    Text("LATEST BROADCAST", color = muted)
    Panel {
        if (latest != null) Text(if (latest.id.startsWith("private/")) station.name else "Morning Edition", style = MaterialTheme.typography.titleLarge)
        Text(latest?.let { "${it.date} · ${clock(it.duration)}" } ?: "No broadcast available", color = muted)
        if (latest?.local != null) Text("Downloaded", color = green)
        OutlinedButton(onClick = retrieve, enabled = configured, modifier = Modifier.fillMaxWidth()) {
            Text("Retrieve broadcast")
        }
        var transcript by remember { mutableStateOf<String?>(null) }
        episodes.forEach { edition ->
            val body = remember(edition.chapters) { runCatching { JSONObject(edition.chapters).optString("transcript") }.getOrDefault("") }
            if (body.isNotBlank()) TextButton(onClick = { transcript = body }) { Text("Transcript · ${edition.date}") }
        }
        transcript?.let { body ->
            AlertDialog(onDismissRequest = { transcript = null }, title = { Text("Broadcast transcript") },
                text = { Text(body, Modifier.verticalScroll(rememberScrollState())) },
                confirmButton = { TextButton(onClick = { transcript = null }) { Text("Close") } })
        }
        prefs[Prefs.retrieval]?.takeUnless { it == "Connected" }?.let { Text(it, color = muted) }
        if (!configured) Text("Set the Supabase project URL in Settings.", color = muted)
    }
    prefs[Prefs.productionState(station.id)]?.takeIf { it.isNotBlank() }?.let { Text(it) }
    if (station.id != StationProfile.morningCommute.id) return
    Text("PRODUCTION STATUS", color = muted)
    Panel {
        Text("Next backend broadcast", style = MaterialTheme.typography.titleMedium)
        Text(if (next.isBlank()) "Daily at 7:00 AM Eastern" else localTime(next))
        if (production.isNotBlank()) Text("Production begins ${localTime(production)}", color = muted)
        SettingValue("Automatic download (all stations)", if (prefs[Prefs.auto] ?: true) "Enabled" else "Disabled", green)
    }
}

@Composable
private fun Settings(prefs: Preferences, episodes: List<Episode>,
    save: (suspend (androidx.datastore.preferences.core.MutablePreferences) -> Unit) -> Unit,
    player: MediaController?) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var details by rememberSaveable { mutableStateOf("") }
    var endpoint by rememberSaveable(prefs[Prefs.endpoint]) { mutableStateOf(prefs[Prefs.endpoint] ?: BuildConfig.PROJECT_ORIGIN) }
    var invalid by rememberSaveable { mutableStateOf(false) }
    Panel {
        Text("Appearance", fontWeight = FontWeight.Bold)
        Text("Background", color = muted)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf("Charcoal", "Midnight Blue", "Dark Espresso").forEachIndexed { i, label ->
                Column(Modifier.weight(1f).clickable { save { it[Prefs.background] = i } },
                    horizontalAlignment = Alignment.CenterHorizontally) {
                    Box(Modifier.fillMaxWidth().height(34.dp).background(backgrounds[i], shape).border(1.dp,
                        if ((prefs[Prefs.background] ?: 0) == i) MaterialTheme.colorScheme.primary else muted, shape))
                    Text(label, fontSize = 11.sp)
                }
            }
        }
        Text("Illumination", color = muted)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            accents.forEachIndexed { i, color ->
                val name = listOf("Amber", "Ice Blue", "Sport Red", "Emerald", "Purple", "White")[i]
                Box(Modifier.size(44.dp).semantics { contentDescription = name }
                    .clickable { save { it[Prefs.accent] = i } }, contentAlignment = Alignment.Center) {
                    Box(Modifier.size(27.dp).background(color, CircleShape), contentAlignment = Alignment.Center) {
                        if ((prefs[Prefs.accent] ?: 0) == i) Text("✓", color = Color.Black)
                    }
                }
            }
        }
    }
    Panel {
        Text("Playback", fontWeight = FontWeight.Bold)
        SettingValue("Default speed", "${prefs[Prefs.speed] ?: 1f}×", action = { details = "Default speed" })
        Toggle("Closed captions", prefs[Prefs.captions] ?: false) { value -> save { it[Prefs.captions] = value } }
        Toggle("Resume playback", prefs[Prefs.resume] ?: true) { value -> save { it[Prefs.resume] = value } }
        SettingValue("Rewind / forward", "15s / 30s")
    }
    Panel {
        Text("Downloads", fontWeight = FontWeight.Bold)
        Toggle("Automatic download", prefs[Prefs.auto] ?: true) { value -> save { it[Prefs.auto] = value } }
        Toggle("Download by Wi-Fi only", prefs[Prefs.wifi] ?: false) { value -> save { it[Prefs.wifi] = value } }
        SettingValue("Local retention", "${prefs[Prefs.retention] ?: 7} days", action = { details = "Local retention" })
    }
    Panel {
        Text("Storage", fontWeight = FontWeight.Bold)
        val stats = StatFs(context.filesDir.absolutePath)
        val bytes = episodes.sumOf { it.local?.let { path -> File(path).length() } ?: 0 }
        SettingValue("Device storage", "${size(stats.availableBytes)} free")
        SettingValue("Broadcast storage", size(bytes), action = { details = "Broadcast storage" })
    }
    Panel {
        Text("Connection", fontWeight = FontWeight.Bold)
        SettingValue("Server status", prefs[Prefs.retrieval] ?: "Pending")
        val sync = prefs[Prefs.lastSync]
        SettingValue("Last synchronization", sync?.let { localTime(Instant.ofEpochMilli(it).toString()) } ?: "Pending")
        OutlinedTextField(endpoint, { endpoint = it; invalid = false }, isError = invalid, singleLine = true,
            label = { Text("Supabase project URL") }, modifier = Modifier.fillMaxWidth(),
            supportingText = if (invalid) { { Text("Enter an HTTPS project origin without a path or credentials.") } } else null)
        OutlinedButton(onClick = {
            val raw = endpoint.trim().trimEnd('/')
            val uri = runCatching { URI(raw) }.getOrNull()
            invalid = uri == null || uri.scheme != "https" || uri.host.isNullOrBlank() || uri.userInfo != null ||
                uri.query != null || uri.fragment != null || uri.path.isNotEmpty()
            if (!invalid) save { it[Prefs.endpoint] = raw }
        }) { Text("Save connection") }
    }
    Panel {
        Text("About", fontWeight = FontWeight.Bold)
        Text("Briefsona", style = MaterialTheme.typography.titleLarge)
        Text("The ultimate news experience")
        Text("Version ${BuildConfig.VERSION_NAME} · MacGuyverism", color = muted)
        Text("Broadcast scripts and voices are generated with AI. Downloads and listening position are stored on this device.",
            color = muted, style = MaterialTheme.typography.bodySmall)
    }
    if (details.isNotBlank()) AlertDialog(onDismissRequest = { details = "" }, title = { Text(details) },
        text = {
            Column(Modifier.heightIn(max = 380.dp).verticalScroll(rememberScrollState())) {
                when (details) {
                    "Default speed" -> speeds.forEach { speed -> TextButton(onClick = {
                        save { it[Prefs.speed] = speed }; player?.setPlaybackSpeed(speed); details = ""
                    }) { Text("${speed}×") } }
                    "Local retention" -> (1..7).forEach { days -> TextButton(onClick = {
                        save { it[Prefs.retention] = days }; details = ""
                    }) { Text("$days ${if (days == 1) "day" else "days"}") } }
                    else -> episodes.filter { it.local != null }.forEach { episode ->
                        SettingValue(episode.date, "Delete download", action = {
                            if (episode.id != PlaybackService.activeId) scope.launch(kotlinx.coroutines.Dispatchers.IO) {
                                if (episode.local?.let { File(it).delete() || !File(it).exists() } == true) {
                                    Library.get(context).episodes().downloaded(episode.id, null, "")
                                }
                            }
                        })
                    }
                }
            }
        }, confirmButton = { TextButton(onClick = { details = "" }) { Text("Close") } })
}

@Composable
private fun SettingValue(label: String, value: String, color: Color = MaterialTheme.colorScheme.primary,
    action: (() -> Unit)? = null) {
    Row(Modifier.fillMaxWidth().then(if (action == null) Modifier else Modifier.clickable(onClick = action))
        .padding(vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(label, Modifier.weight(1f))
        Text(value, color = color)
    }
}

@Composable
private fun Toggle(label: String, value: Boolean, action: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f))
        Switch(checked = value, onCheckedChange = action, modifier = Modifier.semantics { contentDescription = label })
    }
}

private fun clock(ms: Long): String = "%d:%02d".format(Locale.ROOT, ms / 60_000, ms / 1000 % 60)
private fun size(bytes: Long): String = "%.1f MB".format(bytes / 1_048_576.0)
internal fun localTime(text: String): String = runCatching {
    DateTimeFormatter.ofLocalizedDateTime(FormatStyle.SHORT).withZone(ZoneId.systemDefault()).format(Instant.parse(text))
}.getOrDefault("")
