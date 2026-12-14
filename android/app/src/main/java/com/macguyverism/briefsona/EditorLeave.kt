package com.macguyverism.briefsona

import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*

internal class EditorNavigationGuard {
    var onLeave: ((() -> Unit) -> Unit)? = null

    fun leave(navigate: () -> Unit) {
        val handler = onLeave
        if (handler == null) navigate() else handler(navigate)
    }
}

@Composable
internal fun rememberEditorLeave(
    guard: EditorNavigationGuard,
    dirty: Boolean,
    saving: Boolean = false,
    save: (() -> Unit) -> Unit,
    discard: () -> Unit,
): (() -> Unit) -> Unit {
    var pending by remember { mutableStateOf<(() -> Unit)?>(null) }
    val request: (() -> Unit) -> Unit = { navigate ->
        if (!saving && pending == null) {
            if (dirty) pending = navigate else {
                discard()
                navigate()
            }
        }
    }
    val currentRequest by rememberUpdatedState(request)
    DisposableEffect(guard) {
        val handler: (() -> Unit) -> Unit = { currentRequest(it) }
        guard.onLeave = handler
        onDispose { if (guard.onLeave === handler) guard.onLeave = null }
    }

    pending?.let { navigate ->
        AlertDialog(
            onDismissRequest = { pending = null },
            title = { Text("Save changes?") },
            text = { Text("You have unsaved changes.") },
            confirmButton = {
                TextButton(onClick = { pending = null; save(navigate) }) { Text("Save") }
            },
            dismissButton = {
                TextButton(onClick = { pending = null; discard(); navigate() }) { Text("Discard") }
            }
        )
    }
    return request
}
