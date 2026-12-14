package com.macguyverism.briefsona

import android.media.MediaPlayer
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.time.Instant
import kotlin.math.roundToInt

@Composable
internal fun StationPages(scroll: ScrollState, viewportHeight: androidx.compose.ui.unit.Dp, records: List<StationRecord>, morning: StationProfile,
    loadedId: String, status: String, retrievePublished: (() -> Unit)?, loadStation: (StationProfile) -> Unit, navigationGuard: EditorNavigationGuard, content: @Composable () -> Unit) {
    val context = LocalContext.current
    val templates = remember(context) { BroadcastTemplates(context.assets) }
    val dao = remember(context) { StationDatabase.get(context) }
    val scope = rememberCoroutineScope()
    var draftJson by rememberSaveable { mutableStateOf<String?>(null) }
    var initialDraftJson by rememberSaveable { mutableStateOf<String?>(null) }
    var lineupJson by rememberSaveable { mutableStateOf<String?>(null) }
    var segmentJson by rememberSaveable { mutableStateOf<String?>(null) }
    var reportersOpen by rememberSaveable { mutableStateOf(false) }
    var soundBitesOpen by rememberSaveable { mutableStateOf(false) }
    var cueDraft by rememberSaveable { mutableStateOf<String?>(null) }
    val segment = remember(segmentJson) { segmentJson?.let { StationSegment.from(JSONObject(it)) } }
    var scheduleMode by rememberSaveable { mutableStateOf<StationMode?>(null) }
    val editingSchedule = scheduleMode != null
    val editingSegments = lineupJson != null
    var error by rememberSaveable { mutableStateOf<String?>(null) }
    var saving by remember { mutableStateOf(false) }
    val draft = remember(draftJson) { draftJson?.let { StationProfile.from(JSONObject(it)) } }
    LaunchedEffect(draft?.id, editingSegments, segment?.id, editingSchedule, soundBitesOpen, reportersOpen) { scroll.scrollTo(0) }

    fun edit(profile: StationProfile) {
        draftJson = profile.json().toString()
        error = null
    }

    fun open(profile: StationProfile) {
        initialDraftJson = profile.json().toString()
        edit(profile)
    }

    fun goBack() {
        error = null
        if (soundBitesOpen) {
            soundBitesOpen = false
            cueDraft = null
        } else if (segmentJson != null) {
            segmentJson = null
        } else if (editingSchedule) {
            scheduleMode = null
        } else if (editingSegments) {
            lineupJson = null
        } else {
            draftJson = null
        }
    }

    fun save(profile: StationProfile, copy: Boolean = false, onSuccess: () -> Unit = {}) {
        error = profile.validationError()
        if (error != null || saving) return
        saving = true
        scope.launch {
            try {
                dao.save(profile.copy(name = profile.name.trim()))
                StationBackup.request(context)
                if (copy) open(profile) else goBack()
                onSuccess()
            } catch (failure: CancellationException) {
                throw failure
            } catch (_: Exception) {
                error = "Could not save the station. Try again."
            } finally {
                saving = false
            }
        }
    }

    if (draft == null) {
        Box(Modifier.fillMaxWidth()) {
            Text("STATIONS", Modifier.align(Alignment.Center), style = MaterialTheme.typography.headlineSmall,
                color = MaterialTheme.colorScheme.primary)
            var choosing by remember { mutableStateOf(false) }
            Box(Modifier.align(Alignment.CenterEnd)) {
            IconButton(onClick = { choosing = true }, modifier = Modifier
                .semantics { contentDescription = "Add station" }) {
                Text("+", color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.headlineSmall)
            }
            DropdownMenu(choosing, { choosing = false }, modifier = Modifier.align(Alignment.CenterEnd)) {
                DropdownMenuItem(text = { Text("Blank station") }, onClick = { choosing = false; open(StationProfile()) })
                templates.stationNames.forEach { name ->
                    DropdownMenuItem(text = { Text(name) }, onClick = { choosing = false; open(templates.station(name)) })
                }
            }
        }
        }
        val profiles = listOf(morning) + records.filter { it.id != morning.id }.map { it.decode() }
        val summary = productionSummary(status)
        val releaseTime = remember(status) {
            runCatching { localTime(JSONObject(status).getString("release_at")) }.getOrNull()
                ?.takeIf { it.isNotBlank() } ?: "7:00 AM Eastern"
        }
        Text("YOUR STATIONS", color = MaterialTheme.colorScheme.onSurfaceVariant)
        profiles.forEach { profile ->
            val loaded = profile.id == loadedId
            val colors = MaterialTheme.colorScheme
            OutlinedCard(onClick = { open(profile) }, modifier = Modifier.fillMaxWidth(),
                colors = CardDefaults.outlinedCardColors(containerColor = colors.surface),
                border = BorderStroke(1.dp, if (loaded) colors.primary else colors.outlineVariant)) {
                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        Box(Modifier.size(46.dp).background(colors.primary.copy(alpha = .12f), RoundedCornerShape(8.dp)),
                            contentAlignment = Alignment.Center) { StationIcon(profile.icon, profile.iconColor) }
                        Column(Modifier.weight(1f)) {
                            Text(profile.name, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                            Text("${profile.minutes} minutes · ${profile.segments.size} segments", color = colors.onSurfaceVariant)
                        }
                        Chevron()
                    }
                    HorizontalDivider()
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        val schedule = if (profile.id == morning.id && profile.mode == StationMode.SCHEDULED) " · Daily · $releaseTime" else ""
                        Text("Production mode · ${profile.mode.label}$schedule", Modifier.weight(1f))
                        if (profile.id == morning.id) Text(summary, color = if (summary == "Ready") green else colors.primary)
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(if (loaded) "✓  Currently loaded" else "", Modifier.weight(1f))
                        TextButton(onClick = { loadStation(profile) }) { Text(if (loaded) "Open Radio" else "Load station") }
                    }
                    records.firstOrNull { it.id == profile.id }?.let { Text(it.backup, style = MaterialTheme.typography.bodySmall) }
                }
            }
        }
        content()
        return
    }

    if (reportersOpen) {
        Column(Modifier.fillMaxWidth().height(viewportHeight)) { ReporterLibrary(scroll, navigationGuard) { reportersOpen = false } }
        return
    }
    val lineup = remember(lineupJson) { lineupJson?.let { StationProfile.from(JSONObject(it)) } }
    fun saveSchedule(onSuccess: () -> Unit = {}) {
        val mode = checkNotNull(scheduleMode)
        saving = true
        scope.launch {
            try {
                dao.saveSchedule(draft, mode)
                edit(draft.copy(mode = mode))
                scheduleMode = null
                StationBackup.request(context)
                onSuccess()
            } catch (failure: CancellationException) {
                throw failure
            } catch (failure: IllegalArgumentException) {
                error = failure.message
            } catch (_: Exception) {
                error = "Could not save the schedule. Try again."
            } finally {
                saving = false
            }
        }
    }
    fun saveCue(onSuccess: () -> Unit = {}) {
        val lineup = checkNotNull(lineup)
        val segment = checkNotNull(segment)
        val cue = cueDraft
        saving = true
        scope.launch {
            try {
                val committed = dao.saveSoundBite(draft, segment.id, cue)
                edit(draft.copy(segments = committed.segments))
                lineupJson = lineup.withSegment(lineup.segments.first { it.id == segment.id }.copy(cue = cue))
                    .json().toString()
                segmentJson = segment.copy(cue = cue).json().toString()
                soundBitesOpen = false
                cueDraft = null
                StationBackup.request(context)
                onSuccess()
            } catch (failure: CancellationException) {
                throw failure
            } catch (_: Exception) {
                error = "Could not save the sound bite. Try again."
            } finally {
                saving = false
            }
        }
    }
    fun saveSegment(onSuccess: () -> Unit = {}) {
        val lineup = checkNotNull(lineup)
        val segment = checkNotNull(segment)
        saving = true
        scope.launch {
            try {
                val committed = dao.saveSegment(lineup, segment)
                edit(draft.copy(minutes = committed.minutes, segments = committed.segments))
                lineupJson = committed.json().toString()
                segmentJson = null
                StationBackup.request(context)
                onSuccess()
            } catch (failure: CancellationException) {
                throw failure
            } catch (failure: IllegalArgumentException) {
                error = failure.message
            } catch (_: Exception) {
                error = "Could not save the segment. Try again."
            } finally {
                saving = false
            }
        }
    }
    fun saveLineup(onSuccess: () -> Unit = {}) {
        val lineup = checkNotNull(lineup)
        saving = true
        scope.launch {
            try {
                dao.saveLineup(lineup)
                StationBackup.request(context)
                edit(draft.copy(minutes = lineup.minutes, segments = lineup.segments))
                lineupJson = null
                onSuccess()
            } catch (failure: CancellationException) {
                throw failure
            } catch (failure: IllegalArgumentException) {
                error = failure.message
            } catch (_: Exception) {
                error = "Could not save the lineup. Try again."
            } finally {
                saving = false
            }
        }
    }
    val savedProfile = records.find { it.id == draft.id }?.decode()
        ?: initialDraftJson?.let { StationProfile.from(JSONObject(it)) }
    val hasChanges = when {
        soundBitesOpen -> cueDraft != segment?.cue
        segment != null -> segment != lineup?.segments?.firstOrNull { it.id == segment.id }
        lineup != null -> lineup.minutes != draft.minutes || lineup.segments != draft.segments
        editingSchedule -> scheduleMode != draft.mode
        else -> draft != savedProfile
    }
    val requestLeave = rememberEditorLeave(navigationGuard, hasChanges, saving, save = { done ->
        when {
            soundBitesOpen -> saveCue(done)
            segment != null -> saveSegment(done)
            lineup != null -> saveLineup(done)
            editingSchedule -> saveSchedule(done)
            else -> save(draft, onSuccess = done)
        }
    }, discard = ::goBack)
    fun back() { requestLeave {} }
    BackHandler { back() }
    val heading = when {
        soundBitesOpen -> "Sound bites"
        segment != null -> "Edit Segment"
        editingSchedule -> "Schedule"
        editingSegments -> "Segments"
        else -> "Station Profile"
    }
    val backLabel = when {
        soundBitesOpen -> "Back to Edit Segment"
        segment != null -> "Back to Segments"
        editingSchedule || editingSegments -> "Back to Station Profile"
        else -> "Back to Stations"
    }
    if (editingSegments && !soundBitesOpen) {
        Box(Modifier.fillMaxWidth()) {
            IconButton(onClick = ::back, enabled = !saving, modifier = Modifier.align(Alignment.CenterStart)
                .semantics { contentDescription = backLabel }) { Text("←", color = MaterialTheme.colorScheme.primary) }
            Text(heading.uppercase(), Modifier.align(Alignment.Center), color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.Bold, letterSpacing = 2.sp, style = MaterialTheme.typography.titleLarge)
            if (segment == null && lineup != null) {
                var chooseSegment by remember { mutableStateOf(false) }
                Box(Modifier.align(Alignment.CenterEnd)) {
                    IconButton(onClick = { chooseSegment = true }, enabled = !saving && lineup.canAddSegment,
                        modifier = Modifier.semantics { contentDescription = "Add segment" }) { Text("⊕") }
                    DropdownMenu(chooseSegment, { chooseSegment = false }) {
                        DropdownMenuItem(text = { Text("Create new segment") }, onClick = {
                            chooseSegment = false
                            segmentJson = StationSegment(name = "").json().toString()
                        })
                        templates.segmentNames.forEach { name ->
                            DropdownMenuItem(text = { Text("Template · $name") }, onClick = {
                                chooseSegment = false
                                segmentJson = templates.segment(name).json().toString()
                            })
                        }
                        val stations = (listOf(lineup, morning) + records.map { it.decode() }).distinctBy { it.id }
                        stations.forEach { source ->
                            source.segments.drop(1).dropLast(1).forEach { existing ->
                                DropdownMenuItem(text = { Text(existing.name + " · " + source.name) }, onClick = {
                                    chooseSegment = false
                                    segmentJson = existing.copy(id = java.util.UUID.randomUUID().toString(), durationSeconds = null)
                                        .json().toString()
                                })
                            }
                        }
                    }
                }
            }
        }
    } else if (!editingSchedule && !soundBitesOpen) {
        Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
            Text(heading, color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.headlineSmall)
            IconButton(onClick = ::back, modifier = Modifier.align(Alignment.CenterStart)
                .semantics { contentDescription = backLabel }) { Text("<", color = MaterialTheme.colorScheme.primary) }
        }
    } else {
        TextButton(onClick = ::back, enabled = !saving) {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Text("←", color = MaterialTheme.colorScheme.primary)
                Text(backLabel)
            }
        }
        Text(heading, modifier = Modifier.fillMaxWidth(), textAlign = androidx.compose.ui.text.style.TextAlign.Center,
            style = MaterialTheme.typography.headlineSmall)
    }
    error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    val savedRecord = records.find { it.id == draft.id }
    val canProduce = !saving && savedRecord?.decode() == draft &&
        BuildConfig.STATION_BACKUP_KEY.isNotBlank() && draft.mode != StationMode.PAUSED
    var requestId by rememberSaveable(draft.id, savedRecord?.revision) { mutableStateOf(java.util.UUID.randomUUID().toString()) }
    var productionNotice by rememberSaveable(draft.id) { mutableStateOf("") }
    fun produceNow() {
        val record = savedRecord ?: return
        saving = true
        scope.launch {
            try {
                kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                    val api = StationBackupApi(context, BuildConfig.STATION_BACKUP_ORIGIN, BuildConfig.STATION_BACKUP_KEY)
                    api.queue(api.session(), record, requestId)
                }
                productionNotice = "Waiting for production…"
                Retrieval.request(context, station = draft.id)
                requestId = java.util.UUID.randomUUID().toString()
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (_: Exception) {
                productionNotice = "Could not queue production. Check station sync and the release interval."
            } finally {
                saving = false
            }
        }
    }
    if (productionNotice.isNotEmpty()) Text(productionNotice)
    val mode = scheduleMode
    if (mode != null) {
        val isBroadcastStation = draft.id == morning.id
        StationSchedule(draft.name, mode, saving, if (isBroadcastStation) status else "",
            if (draft.id == loadedId) retrievePublished else null, if (canProduce) ::produceNow else null, onMode = {
                scheduleMode = it
                error = null
            }, onSave = { saveSchedule() })
        return
    }
    if (lineup != null) {
        if (segment != null && soundBitesOpen) {
            SoundBites(segment.name, cueDraft, saving, update = { cueDraft = it }, onSave = { saveCue() })
            return
        }
        if (segment != null) {
            val pinned = segment.id == lineup.segments.first().id || segment.id == lineup.segments.last().id
            val openSoundBites: (() -> Unit)? = if (draft.segments.any { it.id == segment.id }) {
                {
                    cueDraft = segment.cue
                    soundBitesOpen = true
                    error = null
                }
            } else null
            EditSegment(segment, lineup.withSegment(segment), pinned, saving, openSoundBites, update = {
                if (!saving) {
                    segmentJson = it.json().toString()
                    error = null
                }
            }, onSave = { saveSegment() })
            return
        }
        SegmentLineup(lineup, openSegment = {
            error = null
            segmentJson = it.json().toString()
        }, edit = {
            if (!saving) {
                lineupJson = it.json().toString()
                error = null
            }
        }, saving = saving, saveLineup = { saveLineup() })
        return
    }

    OutlinedTextField(draft.name, { edit(draft.copy(name = it)) }, label = { RequiredNameLabel("Station name") },
        singleLine = true, modifier = Modifier.fillMaxWidth(), enabled = !saving)
    StationIconPicker(draft) { edit(it) }
    StationPromptEditor(draft.instructions) { edit(draft.copy(instructions = it)) }
    DurationSlider("Target duration", draft.minutes, 5..60, 54, !saving,
        format = { "$it minutes" }, formatEndpoint = { "$it min" }) { minutes ->
        if (minutes != draft.minutes) edit(draft.copy(minutes = minutes))
    }
    OutlinedButton(onClick = { scheduleMode = draft.mode; error = null },
        modifier = Modifier.fillMaxWidth(), enabled = !saving) {
        Text("Schedule · ${draft.mode.label}")
    }
    OutlinedButton(onClick = { lineupJson = draft.json().toString() }, modifier = Modifier.fillMaxWidth(), enabled = !saving) {
        Text("Segments · ${draft.segments.size}")
    }
    Button(onClick = { save(draft) }, modifier = Modifier.fillMaxWidth(), enabled = !saving) {
        Text("Save station")
    }
    if (draft.id == morning.id || records.any { it.id == draft.id }) {
        OutlinedButton(onClick = { save(draft.duplicate(), copy = true) }, enabled = !saving) { Text("Create a copy") }
    }
    OutlinedButton(onClick = { reportersOpen = true }, enabled = !saving) { Text("Reporter library") }
    OutlinedButton(onClick = ::produceNow, enabled = canProduce) { Text("Produce broadcast now") }
    OutlinedButton(onClick = {}, enabled = false) { Text("Delete station") }
}

@Composable
private fun StationSchedule(name: String, mode: StationMode, saving: Boolean, status: String,
    retrievePublished: (() -> Unit)?, produce: (() -> Unit)?, onMode: (StationMode) -> Unit, onSave: () -> Unit) {
    if (name.isNotBlank()) Text(name, style = MaterialTheme.typography.titleMedium)
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        FilterChip(mode == StationMode.MANUAL, { onMode(StationMode.MANUAL) },
            label = { Text("Manual") }, enabled = !saving)
        FilterChip(mode != StationMode.MANUAL, {
            if (mode == StationMode.MANUAL) onMode(StationMode.SCHEDULED)
        }, label = { Text("Automatic") }, enabled = !saving)
    }
    if (mode != StationMode.MANUAL) {
        Text(mode.label)
        val paused = mode == StationMode.PAUSED
        OutlinedButton(onClick = { onMode(if (paused) StationMode.SCHEDULED else StationMode.PAUSED) },
            enabled = !saving) { Text(if (paused) "Resume schedule" else "Pause schedule") }
    }
    listOf("Broadcast days", "Release time", "Time zone").forEach { label ->
        OutlinedButton(onClick = {}, enabled = false) { Text(label) }
    }
    if (mode == StationMode.SCHEDULED && status.isNotBlank()) {
        val json = remember(status) { runCatching { JSONObject(status) }.getOrNull() }
        val now = Instant.now()
        val next = listOf("", "next_").firstOrNull { prefix ->
            runCatching { Instant.parse(json?.optString("${prefix}release_at")).isAfter(now) }.getOrDefault(false)
        }
        if (next != null && json != null) {
            Text("Next broadcast · " + localTime(json.optString("${next}release_at")))
            val start = localTime(json.optString("${next}production_at"))
            if (start.isNotEmpty()) Text("Production start · $start")
        }
    }
    if (mode == StationMode.MANUAL) {
        OutlinedButton(onClick = { produce?.invoke() }, enabled = produce != null) { Text("Produce broadcast now") }
        OutlinedButton(onClick = {}, enabled = false) { Text("Retry production") }
    }
    OutlinedButton(onClick = { retrievePublished?.invoke() }, enabled = retrievePublished != null && !saving) {
        Text("Retrieve existing broadcast")
    }
    Button(onClick = onSave, enabled = !saving) { Text("Save schedule") }
}

@Composable
private fun SoundBites(segmentName: String, cue: String?, saving: Boolean,
    update: (String?) -> Unit, onSave: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val latestUpdate by rememberUpdatedState(update)
    var importing by remember { mutableStateOf(false) }
    var feedback by remember { mutableStateOf<String?>(null) }
    var playing by remember { mutableStateOf(false) }
    var bundled by remember { mutableStateOf(false) }
    val preview = remember { CuePreview() }
    fun choose(value: String?) {
        preview.stop()
        playing = false
        feedback = null
        latestUpdate(value)
    }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            importing = true
            feedback = null
            scope.launch {
                try {
                    choose(importStationCue(context, uri))
                } catch (failure: CancellationException) {
                    throw failure
                } catch (_: Exception) {
                    feedback = "Could not import this clip. Choose a supported audio file under 45 MB."
                } finally {
                    importing = false
                }
            }
        }
    }
    DisposableEffect(preview) { onDispose { preview.stop() } }
    Text(segmentName, style = MaterialTheme.typography.titleMedium)
    feedback?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    Text(when {
        cue == null -> "No sound bite"
        cue.startsWith("file:") -> "Imported sound bite"
        else -> bundledCueTitle(cue.removePrefix("bundled:"))
    })
    val available = !saving && !importing
    Box {
        OutlinedButton(onClick = { bundled = true }, enabled = available) { Text("Bundled library") }
        DropdownMenu(bundled, { bundled = false }) {
            bundledCueGroups.forEach { (group, cues) ->
                DropdownMenuItem(text = { Text(group) }, onClick = {}, enabled = false)
                cues.forEach { id ->
                    DropdownMenuItem(text = { Text(bundledCueTitle(id)) }, onClick = {
                        bundled = false
                        choose("bundled:$id")
                    })
                }
            }
        }
    }
    Text("My uploads", style = MaterialTheme.typography.titleSmall)
    OutlinedButton(onClick = { picker.launch(arrayOf("audio/*")) }, enabled = available) {
        Text(if (cue?.startsWith("file:") == true) "Replace imported audio" else "Import audio")
    }
    if (cue != null) {
        Row {
            TextButton(onClick = {
                feedback = null
                preview.stop()
                playing = !playing
                if (playing) preview.play({
                    if (cue.startsWith("file:")) {
                        setDataSource(importedCueFile(context, cue).absolutePath)
                    } else {
                        context.assets.openFd("station-cues/${cue.removePrefix("bundled:")}.mp3").use {
                            setDataSource(it.fileDescriptor, it.startOffset, it.length)
                        }
                    }
                }, finished = { playing = false }, failed = {
                    playing = false
                    feedback = "Could not play this sound bite."
                })
            }, enabled = available) { Text(if (playing) "Stop preview" else "Preview") }
            TextButton(onClick = { choose(null) }, enabled = available) { Text("Detach") }
        }
    }
    Button(onClick = onSave, enabled = available) { Text("Save sound bite") }
}

private class CuePreview {
    private var player: MediaPlayer? = null

    fun stop() {
        player?.release()
        player = null
    }

    fun play(source: MediaPlayer.() -> Unit, finished: () -> Unit, failed: () -> Unit) {
        val media = MediaPlayer()
        player = media
        try {
            media.source()
            media.setOnCompletionListener {
                stop()
                finished()
            }
            media.setOnErrorListener { _, _, _ ->
                stop()
                failed()
                true
            }
            media.setOnPreparedListener { it.start() }
            media.prepareAsync()
        } catch (_: Exception) {
            stop()
            failed()
        }
    }
}


@Composable
internal fun RequiredNameLabel(label: String) {
    val highlight = MaterialTheme.colorScheme.primary
    Text(androidx.compose.ui.text.buildAnnotatedString {
        append(label)
        append(" ")
        pushStyle(androidx.compose.ui.text.SpanStyle(color = highlight))
        append("*")
        pop()
    })
}

@Composable
internal fun DurationSlider(
    label: String,
    value: Int,
    range: IntRange,
    steps: Int,
    enabled: Boolean,
    format: (Int) -> String,
    formatEndpoint: (Int) -> String = format,
    onChange: (Int) -> Unit
) {
    Column(Modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(label, Modifier.weight(1f))
            Text(format(value), color = MaterialTheme.colorScheme.primary)
        }
        Slider(value = value.toFloat(), onValueChange = { onChange(it.roundToInt()) },
            valueRange = range.first.toFloat()..maxOf(range.last, range.first + 1).toFloat(), steps = steps, enabled = enabled,
            modifier = Modifier.fillMaxWidth().semantics {
                contentDescription = label
                stateDescription = format(value)
            })
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(formatEndpoint(range.first), style = MaterialTheme.typography.bodySmall)
            Text(formatEndpoint(range.last), style = MaterialTheme.typography.bodySmall)
        }
    }
}
