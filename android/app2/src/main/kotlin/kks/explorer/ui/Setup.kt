package kks.explorer.ui

import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.collapse
import androidx.compose.ui.semantics.expand
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kks.explorer.App
import kks.explorer.sync.Discovery
import kks.explorer.sync.Sync
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** R13: the ways a phone joins a plant (no new plants on phones: the root key stays on a computer, PROTOCOL-v2 §10) */
@Composable
fun SetupScreen(onJoined: () -> Unit) {
    val ctx = LocalContext.current
    // (saved, with what is typed in the forms: turning the phone or the camera app in front keeps them, #366)
    var page by rememberSaveable { mutableStateOf("") }
    // Back to the list of ways: asked first when the form holds typed text (#366, D3)
    var leaving by remember { mutableStateOf(false) }
    BackHandler(enabled = page.isNotEmpty()) { if (PanelDrafts.any()) leaving = true else page = "" }
    if (leaving) Confirm("Discard what you typed?", "What you typed here has not been sent.", "Discard", { PanelDrafts.drop(); page = "" },
        { leaving = false }, no = "Keep editing")
    // (About scrolls by itself, so it stands outside the scrolling column)
    val aboutPage = remember(page) { mutableStateOf<Pair<String, String>?>(null) }
    if (page == "about") {
        Column(Modifier.safeDrawingPadding().padding(horizontal = 20.dp)) {
            // (a part's or a licence's page has its own back button, to About)
            if (aboutPage.value == null) TextButton(onClick = { page = "" }) { Text("Back") }
            AboutScreen(aboutPage)
        }
        return
    }
    Column(Modifier.safeDrawingPadding().padding(20.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Walkdown", style = MaterialTheme.typography.headlineMedium)
        when (page) {
            "" -> {
                val removed = App.removedNote(ctx)
                if (removed.isNotEmpty()) Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer)) {
                    Text("$removed Its plant data was deleted from this phone.", Modifier.padding(16.dp))
                }
                Text("This phone does not belong to a plant yet.", style = MaterialTheme.typography.bodyLarge)
                for ((id, title, sub) in listOf(
                    Triple("server", "Join through a server", "Username and password on the plant's server"),
                    Triple("code", "Join with a code", "An admin shows a QR code; scan it or paste its text"),
                    Triple("nearby", "Ask an admin on this Wi-Fi", "Compare a 6-digit code with an admin nearby"),
                    Triple("file", "Join with a file", "A bundle an admin saved for you"))) {
                    ListItem(headlineContent = { Text(title) }, supportingContent = { Text(sub) },
                        modifier = Modifier.fillMaxWidth().clickable { page = id })
                }
                TextButton(onClick = { page = "about" }) { Text("About Walkdown") }
            }
            "server" -> ServerJoin(onJoined)
            "code" -> CodeJoin(onJoined)
            "nearby" -> NearbyJoin(onJoined)
            "file" -> FileJoin(onJoined)
        }
        if (page.isNotEmpty()) TextButton(onClick = { if (PanelDrafts.any()) leaving = true else page = "" }) { Text("Back") }   // (asks, as system Back does)
    }
}

@Composable
private fun ServerJoin(onJoined: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var url by rememberSaveable(PanelDrafts.reset) { mutableStateOf("") }
    var user by rememberSaveable(PanelDrafts.reset) { mutableStateOf("") }
    // the password in the saved state only sealed with this phone's key (Android may write the saved state to storage)
    var pw by rememberSaveable(PanelDrafts.reset, saver = SealedText) { mutableStateOf("") }
    DraftFlag("join", url.isNotBlank() || user.isNotBlank() || pw.isNotEmpty())
    var busy by remember { mutableStateOf(false) }
    var msg by remember { mutableStateOf("") }
    Text("Join through the plant's server", style = MaterialTheme.typography.titleMedium)
    Dim("The server's name or IP, with its sync port if it isn't 8421.")
    OutlinedTextField(url, { url = it }, label = { Text("Server address") }, singleLine = true, modifier = Modifier.fillMaxWidth(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri))
    OutlinedTextField(user, { user = it }, label = { Text("Username") }, singleLine = true, modifier = Modifier.fillMaxWidth())
    OutlinedTextField(pw, { pw = it }, label = { Text("Password") }, singleLine = true, modifier = Modifier.fillMaxWidth(),
        visualTransformation = PasswordVisualTransformation(), keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password))
    Button(enabled = !busy, onClick = {
        busy = true; msg = "Joining…"
        scope.launch {
            val err = withContext(Dispatchers.IO) { Sync.joinServer(ctx.applicationContext, url.trim(), user.trim(), pw) }
            busy = false
            if (err.isEmpty()) onJoined() else msg = err
        }
    }) { Text("Join") }
    if (msg.isNotEmpty()) Text(msg)
    Spacer(Modifier.height(8.dp))
    Dim(FORGOT_PASSWORD)
    // the details behind "How?" (the owner, 2026-11-22, on #462: "Shorten"); a screen reader hears it as a button
    // that expands or collapses them
    var how by rememberSaveable { mutableStateOf(false) }
    TextButton(onClick = { how = !how }, modifier = Modifier.semantics {
        stateDescription = if (how) "Expanded" else "Collapsed"
        if (how) collapse { how = false; true } else expand { how = true; true }
    }) { Text(if (how) FORGOT_HOW_HIDE else FORGOT_HOW) }
    if (how) androidx.compose.foundation.text.selection.SelectionContainer { Dim(FORGOT_PASSWORD_HOW) }   // (the command can be copied)
}

/** the way back in after a forgotten password, under "Join through a server" (#449; the web's sign-in, GNOME and
 *  Windows say the same words: tests/test_forgot_password.py): one plain sentence, the details behind "How?". The
 *  manager (or an admin, for a member) makes a one-time password link (admin.html → Users → Password link); the
 *  manager's own comes from the server's command line */
const val FORGOT_PASSWORD = "Forgot your password? Ask your plant's manager for a password link."
const val FORGOT_PASSWORD_HOW = "An admin can also make a password link for a member. Use the link within 3 days to set a new password. If you are the manager, whoever runs the plant's server makes the link with kks-server reset-password --user NAME."
const val FORGOT_HOW = "How?"
const val FORGOT_HOW_HIDE = "Hide details"

/** asks until the admin decides; in the lobby the person confirms the code before the first sync (§16) */
@Composable
private fun JoinProgress(join: Sync.Join, needCode: Boolean, onJoined: () -> Unit, onGiveUp: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var status by remember(join) { mutableStateOf("Asking…") }
    var accepted by remember(join) { mutableStateOf(false) }
    var done by remember(join) { mutableStateOf(false) }
    var cancelled by remember(join) { mutableStateOf(false) }
    fun finish() {
        status = "Accepted. Syncing…"
        scope.launch {
            val err = withContext(Dispatchers.IO) { join.finish(ctx.applicationContext) }
            if (err.isEmpty()) onJoined() else status = err
        }
    }
    LaunchedEffect(join) {
        val ack = withContext(Dispatchers.IO) { join.await({ s -> scope.launch { status = s } }, { cancelled }) }
        done = true
        when (ack.optString("state")) {
            "accepted" -> if (needCode) { accepted = true; status = "Accepted. Does the admin's screen show ${withContext(Dispatchers.IO) { join.code }}?" } else finish()
            "cancelled" -> {}
            // in plain words (#371): the admin's own reason when it is a sentence; the state word goes to the log
            else -> { android.util.Log.i("KKSErrors", "join: ${ack.optString("state")} ${ack.optString("why")}")
                status = ack.optString("why").takeIf { it.isNotBlank() }?.let { Errors.asSentence(it) }
                    ?: "Not joined: the admin refused, or the request ended. Ask the admin to try again." }   // (errwords.nim notJoined)
        }
    }
    Text(status, style = MaterialTheme.typography.bodyLarge)
    if (accepted) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Button(onClick = { accepted = false; finish() }) { Text("Yes, the same code") }
        OutlinedButton(onClick = { accepted = false; status = "Not joined: the codes differ. Ask the admin to refuse the request."; }) { Text("No") }
    }
    if (!done) OutlinedButton(onClick = { cancelled = true; onGiveUp() }) { Text("Stop asking") }
}

/** who joins: username, full name and position (job title). A new member needs all three (the user, 2026-10-08:
 *  "Require the position field for new users"; the core refuses a new person without a position). */
class Names {
    val username = mutableStateOf("")
    val fullName = mutableStateOf("")
    val position = mutableStateOf("")
    fun ok() = username.value.trim().length >= 2 && fullName.value.trim().isNotEmpty() && position.value.trim().isNotEmpty()
    val user get() = username.value.trim().lowercase()
    val full get() = fullName.value.trim()
    val pos get() = position.value.trim()
    companion object {
        val Saver = androidx.compose.runtime.saveable.listSaver<Names, String>(
            save = { listOf(it.username.value, it.fullName.value, it.position.value) },
            restore = { l -> Names().apply { username.value = l[0]; fullName.value = l[1]; position.value = l[2] } })
    }
}

const val NAMES_MISSING = "Fill in a username (2+ characters), your full name and your position (job title)."

@Composable
private fun NameFields(n: Names) {
    OutlinedTextField(n.username.value, { n.username.value = it }, label = { Text("Your username") }, singleLine = true, modifier = Modifier.fillMaxWidth())
    OutlinedTextField(n.fullName.value, { n.fullName.value = it }, label = { Text("Your full name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
    OutlinedTextField(n.position.value, { n.position.value = it }, label = { Text("Your position (job title)") }, singleLine = true,
        modifier = Modifier.fillMaxWidth(), supportingText = { Text("Required, e.g. I&C technician") })
}

@Composable
private fun CodeJoin(onJoined: () -> Unit) {
    val scope = rememberCoroutineScope()
    var text by rememberSaveable(PanelDrafts.reset, saver = SealedText) { mutableStateOf("") }      // (an invite: sealed, as the password)
    DraftFlag("join", text.isNotBlank())
    val names = rememberSaveable(saver = Names.Saver) { Names() }
    DraftFlag("names", names.username.value.isNotBlank() || names.fullName.value.isNotBlank() || names.position.value.isNotBlank())
    var join by remember { mutableStateOf<Sync.Join?>(null) }
    var msg by remember { mutableStateOf("") }
    val scan = rememberLauncherForActivityResult(ScanQr.Contract()) { r -> if (r != null) text = r }
    Text("Join with a code", style = MaterialTheme.typography.titleMedium)
    Dim("An admin shows a QR code under Manage → Devices. Scan it, or paste its text.")
    val j = join
    if (j != null) { JoinProgress(j, needCode = false, onJoined = onJoined, onGiveUp = { join = null }); return }
    OutlinedButton(onClick = { scan.launch(Unit) }) { Text("Scan the QR code") }
    OutlinedTextField(text, { text = it }, label = { Text("Invite text") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
    NameFields(names)
    Button(onClick = {
        val inv = Sync.parseInvite(text)
        when {
            inv == null -> msg = "That is not an invite. Copy the whole text the admin's device shows."
            !names.ok() -> msg = NAMES_MISSING
            else -> scope.launch {
                msg = ""
                join = withContext(Dispatchers.IO) { Sync.inviteJoin(inv, names.user, names.full, names.pos) }
            }
        }
    }) { Text("Join with this code") }
    if (msg.isNotEmpty()) Text(msg, color = MaterialTheme.colorScheme.error)
}

@Composable
private fun NearbyJoin(onJoined: () -> Unit) {
    val scope = rememberCoroutineScope()
    val names = rememberSaveable(saver = Names.Saver) { Names() }
    DraftFlag("names", names.username.value.isNotBlank() || names.fullName.value.isNotBlank() || names.position.value.isNotBlank())
    var found by remember { mutableStateOf(listOf<Discovery.Found>()) }
    var join by remember { mutableStateOf<Sync.Join?>(null) }
    var msg by remember { mutableStateOf("") }
    LaunchedEffect(Unit) { while (true) { found = withContext(Dispatchers.IO) { Sync.adminsNearby() }; delay(2000) } }
    Text("Ask an admin on this Wi-Fi", style = MaterialTheme.typography.titleMedium)
    Dim("Admins' devices nearby. You and the admin compare a 6-digit code.")
    val j = join
    if (j != null) { JoinProgress(j, needCode = true, onJoined = onJoined, onGiveUp = { join = null }); return }
    NameFields(names)
    if (found.isEmpty()) Dim("No admin's device found yet. The admin's device must be on the same Wi-Fi with Walkdown open.")
    for (f in found) ListItem(headlineContent = { Text("Ask ${f.label}") }, supportingContent = { Text("${f.plant} · ${f.host}") },
        modifier = Modifier.fillMaxWidth().clickable {
            if (!names.ok()) { msg = NAMES_MISSING; return@clickable }
            scope.launch { msg = ""; join = withContext(Dispatchers.IO) { Sync.lobbyJoin(f, names.user, names.full, names.pos) } }
        })
    if (msg.isNotEmpty()) Text(msg, color = MaterialTheme.colorScheme.error)
}

@Composable
private fun FileJoin(onJoined: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var msg by remember { mutableStateOf("") }
    val open = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        msg = "Reading the bundle…"
        scope.launch {
            val err = withContext(Dispatchers.IO) {
                val raw = ctx.contentResolver.openInputStream(uri)?.use { it.readBytes() }
                if (raw == null) "Could not read that file" else Sync.importBundle(ctx.applicationContext, raw)
            }
            if (err.isEmpty()) onJoined() else msg = err
        }
    }
    val names = rememberSaveable(saver = Names.Saver) { Names() }
    DraftFlag("names", names.username.value.isNotBlank() || names.fullName.value.isNotBlank() || names.position.value.isNotBlank())
    val save = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        scope.launch {
            msg = withContext(Dispatchers.IO) {
                val req = call("POST", "/native/join-request", org.json.JSONObject().put("username", names.user).put("full_name", names.full).put("position", names.pos)).json
                ctx.contentResolver.openOutputStream(uri)?.use { it.write(req.toString().toByteArray()) }
                "Saved. Send it to an admin; they open it under Manage → Devices and send you a bundle back."
            }
        }
    }
    Text("Join with a file", style = MaterialTheme.typography.titleMedium)
    Dim("1. Make a join request and send it to an admin (it is signed by this phone's key).")
    NameFields(names)
    OutlinedButton(onClick = {
        if (!names.ok()) msg = NAMES_MISSING
        else { msg = ""; save.launch("join-${names.user}.kksjoin") }
    }) { Text("Save a join request…") }
    Dim("2. Open the bundle the admin saved for you. It holds the plant's data unencrypted: get it directly from the admin.")
    Button(onClick = { open.launch(arrayOf("*/*")) }) { Text("Open a bundle…") }
    if (msg.isNotEmpty()) Text(msg)
}

/** a secret typed into a form (a password, an invite's one-time token) in the saved state: sealed with this phone's
 *  key, like the photo queue (decision 0049); one that can't be opened comes back empty (#366) */
val SealedText = androidx.compose.runtime.saveable.Saver<MutableState<String>, ByteArray>(
    save = { st -> runCatching { kks.explorer.core.Keys.seal(st.value.toByteArray(), "kks-saved-form".toByteArray()) }.getOrNull() },
    restore = { b -> mutableStateOf(runCatching { String(kks.explorer.core.Keys.open(b, "kks-saved-form".toByteArray())) }.getOrDefault("")) })
