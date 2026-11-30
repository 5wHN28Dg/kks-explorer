package kks.explorer.ui

import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.selection.triStateToggleable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import org.json.JSONArray
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.unit.dp
import kks.explorer.Qr
import kks.explorer.sync.Sync
import kks.explorer.sync.Updates
import kks.explorer.sync.SyncWorker
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

/** R10–R14 (admin.html, the GNOME app's Manage): approvals, proposals, history, people, devices, account */
@Composable
fun Manage(snack: SnackbarHostState, ui: Ui? = null) {
    var page by rememberSaveable { mutableStateOf("") }
    // Back to Manage's list: asked first when the page holds typed text (#366, D3)
    var leaving by remember { mutableStateOf(false) }
    BackHandler(enabled = page.isNotEmpty()) { if (PanelDrafts.any()) leaving = true else page = "" }
    if (leaving) Confirm("Discard your edits?", "What you typed has not been saved.", "Discard", { PanelDrafts.drop(); page = "" },
        { leaving = false }, no = "Keep editing")
    // About's part or licence page, when one is open (a new one each time About opens): it has its own back button
    val aboutPage = remember(page) { mutableStateOf<Pair<String, String>?>(null) }
    val rev = Changes.rev
    // (every list here is read again off the main thread after a change: coreRead)
    val cfg = coreRead(Unit, rev) { Sync.config() }
    val admin = cfg.optBoolean("admin")
    val say: (String) -> Unit = { m -> Changes.rev++; kotlinx.coroutines.MainScope().launch { snack.showSnackbar(m) } }
    Column(Modifier.fillMaxSize()) {
        if (page.isNotEmpty() && aboutPage.value == null) Row(verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = { if (PanelDrafts.any()) leaving = true else page = "" }) { Text("‹ Manage") }   // (asks, as system Back does)
        }
        Box(Modifier.fillMaxSize().padding(horizontal = 16.dp)) {
            when (page) {
                "" -> Column(Modifier.verticalScroll(rememberScrollState())) {
                    Text("Manage", style = MaterialTheme.typography.titleLarge, modifier = Modifier.padding(vertical = 12.dp))
                    val pages = buildList {
                        if (admin) add(Triple("approvals", "Approvals", "Proposals waiting for a decision"))
                        add(Triple("mine", "My proposals", "What you proposed, and photos to vote on"))
                        if (admin) { add(Triple("history", "History", "Every change, with revert and restore")); add(Triple("people", "People", "Accounts and roles")) }
                        add(Triple("devices", "Devices", "Your devices" + if (admin) ", all devices, joining" else ""))
                        add(Triple("leaderboard", "Leaderboard", "Who added what, and how much was approved"))
                        add(Triple("account", "Account", "Your details, sync"))
                        if (cfg.optString("role") == "manager") add(Triple("diagnostics", "Diagnostics", "Error reports from the plant's devices"))
                        add(Triple("about", "About Walkdown", "Version, licences, credits"))
                    }
                    // the number on the Manage tab is the approvals waiting: shown here too, so it's clear what it counts
                    val queue = coreRead(Unit, rev, admin) { if (admin) call("GET", "/api/queue").json.optInt("queue") else 0 }
                    for ((id, title, sub) in pages) ListItem(headlineContent = { Text(title) }, supportingContent = { Text(sub) },
                        trailingContent = if (id == "approvals" && queue > 0) ({ Badge { Text("$queue", style = MaterialTheme.typography.labelLarge) } }) else null,
                        modifier = Modifier.fillMaxWidth().clickable { page = id }
                            .semantics(mergeDescendants = true) { if (id == "approvals" && queue > 0) stateDescription = "$queue waiting" })
                    // on the top level (the user, 2026-10-08: "Move the update button outside the account section")
                    HorizontalDivider(Modifier.padding(vertical = 8.dp))
                    UpdatesCard()
                }
                "approvals" -> Approvals(rev, admin, say) { tag -> ui?.show(tag) }
                "mine" -> MyProposals(rev, say) { tag -> ui?.show(tag) }
                "history" -> History(rev, say)
                "people" -> People(rev, say)
                "devices" -> Devices(rev, admin, say)
                "account" -> Account(rev, say)
                "leaderboard" -> Leaderboard(rev)
                "diagnostics" -> DiagnosticsReports(rev)
                "about" -> AboutScreen(aboutPage)
            }
        }
    }
}

/** where the decisions and the other changes of these pages are sent from: off the main thread (the core replays its
 *  log after each change, and waiting for it froze the app for seconds on every approval), in a scope of its own, so
 *  leaving the page neither stops one half-way nor loses what it says at the end */
private val sending = kotlinx.coroutines.MainScope()

/** a decision on a proposal on its way, by the proposal's id: what is being done ("Approving…"), shown on its card
 *  (and read out) with the card's buttons off until the answer; once it is done, what was done ("Approved") until the
 *  list no longer shows the proposal waiting (Approvals drops those) */
private object Deciding {
    class Step(val text: String, val finished: Boolean)
    val steps = mutableStateMapOf<Long, Step>()
}

/** a proposal's approve, reject, pick, withdraw or vote: `doing` while it goes, then `done` (or the error) in the
 *  snackbar; `stay`: the card keeps saying `done` until the list drops it (a decided proposal leaves Approvals) */
private fun act(id: Long, action: String, body: JSONObject, doing: String, done: String, say: (String) -> Unit, stay: Boolean = false) {
    if (id in Deciding.steps) return                     // (a second tap while the first one goes)
    Deciding.steps[id] = Deciding.Step(doing, false)
    Picked.ids.remove(id)                                // (Approve selected leaves it to this one)
    sending.launch {
        val r = try { withContext(Dispatchers.IO) { call("POST", "/api/submissions/$id/$action", body) } }
                catch (t: Throwable) { Deciding.steps.remove(id); throw t }
        if (r.error == null && stay) Deciding.steps[id] = Deciding.Step(done, true) else Deciding.steps.remove(id)
        say(r.error ?: done)
    }
}

/** a change from History, People or Devices on its way: what it does, shown (and read out) on its page, whose
 *  buttons wait for the answer; `then` gets the answer on the main thread */
private object Working { val what = mutableStateOf("") }

private fun work(doing: String, send: () -> Result, then: (Result) -> Unit) {
    if (Working.what.value.isNotEmpty()) return
    Working.what.value = doing
    sending.launch {
        val r = try { withContext(Dispatchers.IO) { send() } } finally { Working.what.value = "" }
        then(r)
    }
}

/** the line saying what is on its way (Working), read out when it appears */
@Composable
private fun WorkingLine() {
    val w = Working.what.value
    Text(w, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.semantics { liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite })
}

/** R10, cleaned up (the user, 2026-10-08): one card per code (or per tag without one), the proposals inside by kind
 *  (/api/submissions?group=code); Pick and votes only where several photos of one kind compete, Approve and Reject
 *  otherwise (an equipment photo and a tag plate photo are not rivals); the full name of whoever sent it; the code opens
 *  its tag on the drawing */
@Composable
private fun Approvals(rev: Int, admin: Boolean, say: (String) -> Unit, open: (String) -> Unit) {
    val r = coreRead(Unit, rev) { call("GET", "/api/submissions", query = mapOf("status" to "open", "group" to "code", "limit" to "500")) }
    if (!r.ok) { Dim(r.error!!); return }
    val groups = r.json.optJSONArray("groups").objects()
    // several at once (the user, 2026-11-15: "accept/deny multiple requests at once"): ticked ones, kept over the list's
    // reloads (the ones no longer waiting dropped), oldest first as the list shows them
    val subs = remember(r) { groups.flatMap { g -> g.optJSONArray("kinds").objects().flatMap { it.optJSONArray("items").objects() } }.sortedBy { it.optLong("created") } }
    val picked = Picked.ids
    // photos of one kind that compete for their code: chosen with "Use this one", never approved by the batch
    val competing = remember(r) { groups.flatMap { g -> g.optJSONArray("kinds").objects().filter { it.optBoolean("pick") }.flatMap { k -> k.optJSONArray("items").objects().map { it.optLong("id") } } }.toSet() }
    LaunchedEffect(subs) {
        val open = subs.map { it.optLong("id") }.toSet(); picked.retainAll(open)
        // a decided one that the list no longer shows: its "Approved" has done its job
        Deciding.steps.keys.filter { it !in open && Deciding.steps[it]?.finished == true }.forEach { Deciding.steps.remove(it) }
    }
    if (groups.isEmpty()) { Dim("Nothing waits for approval."); return }
    Column {
    // the bar above the list, in view; with little height (landscape, large text) it is the list's first item, so the
    // list keeps room
    val cfg = LocalConfiguration.current
    val roomy = cfg.screenHeightDp >= 520 && cfg.fontScale < 1.5f
    if (admin && roomy) PickBar(subs, picked, competing, say)
    LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (admin && !roomy) item { PickBar(subs, picked, competing, say) }
        item { Dim("One card per tag. Approving applies the change and records it in History, where it can be reverted. Tick several to approve or reject them at once.") }
        if (Picked.said.value.isNotEmpty()) item { Text(Picked.said.value, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        items(groups, key = { g -> g.str("code") + "|" + g.str("tag") }) { g ->
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    val tag = g.str("tag")
                    val title = g.str("code").ifEmpty { if (tag.isNotEmpty()) "Tag without a code" else "Other" }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(title, style = MaterialTheme.typography.titleMedium, fontFamily = FontFamily.Monospace,
                            modifier = Modifier.weight(1f).then(if (tag.isNotEmpty()) Modifier.clickable(onClickLabel = "Open on the drawing") { open(tag) } else Modifier))
                        if (tag.isNotEmpty()) TextButton(onClick = { open(tag) }) { Text("Open on the drawing") }
                    }
                    for (k in g.optJSONArray("kinds").objects()) {
                        val items = k.optJSONArray("items").objects()
                        val pick = k.optBoolean("pick")
                        HorizontalDivider()
                        Text(k.str("label") + if (items.size > 1) " (${items.size})" else "", style = MaterialTheme.typography.titleSmall)
                        if (pick) Dim("Several proposed. “Use this one” approves it and rejects the other ${k.str("label").lowercase()}s; votes are only a hint.")
                        // keyed by the proposal: a sync that reorders the list must not move an open question to another one
                        for (sub in items) key(sub.optLong("id")) { ApprovalItem(sub, admin, pick, say, picked, title, k.str("label"), items.size - 1) }
                    }
                }
            }
        }
    }
    }
}

/** the ticked proposals of Approvals, kept while the app runs (a sync reloads the list under the person's ticks) */
private object Picked { val ids = mutableStateListOf<Long>(); val busy = mutableStateOf(""); val said = mutableStateOf("") }

/** Above the approvals: Select all, how many are ticked, Approve selected and Reject selected (Reject asks once). Each
 *  goes as its own approve or reject, oldest first, exactly as its own button sends it; a held one (it clashes with the
 *  value as it is now) is not approved here: it needs its own "Approve anyway". */
@Composable
private fun PickBar(subs: List<JSONObject>, picked: MutableList<Long>, competing: Set<Long>, say: (String) -> Unit) {
    // the batch runs in a scope of its own, not the screen's: leaving Approvals, or the list reloading after the last
    // decision (which can remove this bar), neither stops it half-way nor loses what it says at the end
    var busy by Picked.busy
    var askReject by remember { mutableStateOf(false) }
    val n = picked.size
    // (a card whose own decision is on its way or done can't be ticked: Select all and its count leave it out)
    val free = subs.filter { it.optLong("id") !in Deciding.steps }
    val all = free.isNotEmpty() && free.all { it.optLong("id") in picked }
    fun run(action: String) {
        // (a card whose own decision is on its way or done is not sent again)
        val chosen = subs.filter { it.optLong("id") in picked && it.optLong("id") !in Deciding.steps }
        if (chosen.isEmpty()) { say("Nothing selected"); return }
        if (busy.isNotEmpty()) return            // (a second tap before the first run started)
        busy = (if (action == "approve") "Approving" else "Rejecting") + "…"
        kotlinx.coroutines.MainScope().launch {
            var done = 0; val held = mutableListOf<Long>(); val rivals = mutableListOf<Long>(); val failed = mutableListOf<String>()
            for ((i, sub) in chosen.withIndex()) {
                val id = sub.optLong("id")
                if (action == "approve" && sub.str("status") == "conflict") { held.add(id); continue }
                if (action == "approve" && id in competing) { rivals.add(id); continue }
                busy = (if (action == "approve") "Approving " else "Rejecting ") + "${i + 1} of ${chosen.size}…"
                val res = withContext(Dispatchers.IO) { call("POST", "/api/submissions/$id/$action", JSONObject()) }
                if (res.error == null) { done++; picked.remove(id) } else failed.add("#$id: ${res.error}")
                kotlinx.coroutines.yield()
            }
            busy = ""
            Picked.said.value = buildString {
                append(if (action == "approve") "Approved" else "Rejected").append(" $done of ${chosen.size}.")
                if (held.isNotEmpty()) append(" Not approved: ${held.joinToString { "#$it" }} clash${if (held.size == 1) "es" else ""} with the value as it is now; decide ${if (held.size == 1) "it" else "them"} on ${if (held.size == 1) "its" else "their"} own.")
                if (rivals.isNotEmpty()) append(" Not approved: ${rivals.joinToString { "#$it" }}: several photos of one kind compete for ${if (rivals.size == 1) "its" else "their"} code; choose with “Use this one”.")
                if (failed.isNotEmpty()) append(" Not done: ${failed.joinToString("; ")}.")
            }
            say(Picked.said.value)     // (and it stays above the list until the next batch)
        }
    }
    Surface(tonalElevation = 3.dp, shape = MaterialTheme.shapes.medium, modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp)) {
        Column(Modifier.padding(horizontal = 8.dp, vertical = 4.dp)) {
            // (tri-state: TalkBack says "partly checked" when some are ticked, as the box shows)
            val state = if (all) androidx.compose.ui.state.ToggleableState.On else if (n > 0) androidx.compose.ui.state.ToggleableState.Indeterminate
                else androidx.compose.ui.state.ToggleableState.Off
            Row(Modifier.fillMaxWidth().heightIn(min = 48.dp).triStateToggleable(state = state, role = androidx.compose.ui.semantics.Role.Checkbox, enabled = busy.isEmpty() && (free.isNotEmpty() || n > 0)) {
                    val on = !all; picked.clear(); if (on) picked.addAll(free.map { it.optLong("id") }) },
                verticalAlignment = Alignment.CenterVertically) {
                TriStateCheckbox(state = if (all) androidx.compose.ui.state.ToggleableState.On else if (n > 0) androidx.compose.ui.state.ToggleableState.Indeterminate
                    else androidx.compose.ui.state.ToggleableState.Off, onClick = null)
                Text("Select all (${free.size})", Modifier.padding(start = 8.dp).weight(1f))
                Text(busy.ifEmpty { if (n > 0) "$n selected" else "None selected" }, style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.semantics { liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite })
            }
            // (8 dp above: Reject selected's touch area did not keep off Select all's)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 8.dp, bottom = 4.dp)) {
                // (half the width each, the label wrapping inside: large text never pushes one off the screen)
                Button(onClick = { run("approve") }, enabled = n > 0 && busy.isEmpty(), modifier = Modifier.weight(1f)) {
                    Text("Approve selected" + if (n > 0) " ($n)" else "", textAlign = androidx.compose.ui.text.style.TextAlign.Center) }
                OutlinedButton(onClick = { askReject = true }, enabled = n > 0 && busy.isEmpty(), modifier = Modifier.weight(1f)) {
                    Text("Reject selected" + if (n > 0) " ($n)" else "", textAlign = androidx.compose.ui.text.style.TextAlign.Center) }
            }
        }
    }
    if (askReject) AlertDialog(onDismissRequest = { askReject = false },
        title = { Text("Reject ${if (n == 1) "1 proposal" else "$n proposals"}?") },
        text = { Text("Each one is rejected as its own Reject button does. The submitters see that it was rejected.") },
        // the button names the action, in the error colour; Cancel first in reading order
        confirmButton = { TextButton(onClick = { askReject = false; run("reject") },
            colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.error)) { Text("Reject " + if (n == 1) "1 proposal" else "$n proposals") } },
        dismissButton = { TextButton(onClick = { askReject = false }) { Text("Cancel") } })
}

@Composable
private fun ApprovalItem(sub: JSONObject, admin: Boolean, pick: Boolean, say: (String) -> Unit, picked: MutableList<Long>,
                         code: String = "", kindLabel: String = "", others: Int = 0) {
    val id = sub.optLong("id")
    val conflict = sub.str("status") == "conflict"
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        if (admin) Row(Modifier.heightIn(min = 48.dp).toggleable(value = id in picked, role = androidx.compose.ui.semantics.Role.Checkbox,
                enabled = id !in Deciding.steps) { on ->
                if (on) picked.add(id) else picked.remove(id) }
            .semantics { contentDescription = "Select #$id, " + proposalTitle(sub) }.padding(end = 8.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Checkbox(checked = id in picked, onCheckedChange = null)
            Text("Select", Modifier.padding(start = 4.dp))
        }
        if (sub.str("kind") == "link") Text(proposalTitle(sub).substringBefore(" · "), style = MaterialTheme.typography.bodyMedium)
        Dim("#$id · by " + sub.str("by_name").ifEmpty { sub.str("by") } + " · " + whenText(sub.optLong("created")) +
            if (pick) " · ${sub.optInt("votes")} vote${if (sub.optInt("votes") == 1) "" else "s"}" else "")
        sub.str("request_note").let { if (it.isNotEmpty()) Text("“$it”", fontStyle = androidx.compose.ui.text.font.FontStyle.Italic) }
        if (conflict) Text("Held: it clashes with the current value or another proposal. " + sub.str("note"), color = MaterialTheme.colorScheme.error)
        ProposalBody(sub)
        if (sub.str("kind") == "photo") PhotoOf(sub.optJSONObject("payload")?.str("file").orEmpty(), height = 160)
        // #365: Reject and Use this one (which rejects the rivals) are final: asked first, naming what and how many
        var asking by remember(id) { mutableStateOf("") }
        // a decision on its way (or done, until the list drops the card): said here, the buttons off meanwhile; and
        // off while Approve selected or Reject selected runs
        val step = Deciding.steps[id]
        val free = step == null && Picked.busy.value.isEmpty()
        if (admin) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (pick) {
                Button(onClick = { asking = "pick" }, enabled = free) { Text("Use this one") }
                OutlinedButton(onClick = { act(id, "approve", JSONObject(), "Adding…", "Added", say, stay = true) }, enabled = free) { Text("Add") }
            } else Button(onClick = { act(id, "approve", JSONObject().put("force", conflict), "Approving…", "Approved", say, stay = true) }, enabled = free) {
                Text(if (conflict) "Approve anyway" else "Approve") }
            OutlinedButton(onClick = { asking = "reject" }, enabled = free) { Text("Reject") }
        }
        // (below the buttons, so the button just tapped stays where it was)
        if (step != null) Text(step.text, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.semantics { liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite })
        val kind = kindLabel.lowercase()
        if (asking == "pick") Confirm("Reject the other " + (if (others == 1) "photo?" else "$others photos?"),
            "Using #$id for $code rejects the other " + (if (others == 1) kind else "$others ${kind}s") +
                " proposed for it. The submitters see that " + (if (others == 1) "it was" else "they were") + " rejected; this can't be undone.",
            "Use this one and reject " + (if (others == 1) "the other" else "the other $others"),
            { act(id, "pick", JSONObject(), "Choosing this photo…", "Photo chosen, the others of this kind rejected", say, stay = true) }, { asking = "" })
        if (asking == "reject") Confirm("Reject " + proposalTitle(sub) + "?",
            "The proposal" + sub.str("by_name").ifEmpty { sub.str("by") }.let { if (it.isEmpty()) "" else " by \u2068$it\u2069" } + " is discarded; the submitter sees that it was rejected. This can't be undone.",
            "Reject", { act(id, "reject", JSONObject(), "Rejecting…", "Rejected", say, stay = true) }, { asking = "" })
    }
}

/** what the person proposed (the user, 2026-10-08: "My proposals: filters and groups"): chips for the status and the
 *  kind (filtered by the core: /api/submissions?mine=1&status=…&kind=…), the list grouped by code; then others' photos
 *  to vote on */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun MyProposals(rev: Int, say: (String) -> Unit, open: (String) -> Unit) {
    var status by remember { mutableStateOf("all") }
    var kind by remember { mutableStateOf("") }
    val r = coreRead(status to kind, rev) {
        call("GET", "/api/submissions", query = buildMap {
            put("status", status); put("mine", "1"); put("limit", "300"); if (kind.isNotEmpty()) put("kind", kind)
        })
    }
    val votes = coreRead(Unit, rev) { call("GET", "/api/submissions", query = mapOf("status" to "open", "kind" to "photo", "limit" to "200")) }
    val mine = r.json.optJSONArray("submissions").objects()
    val groups = mine.groupBy { it.str("code").ifEmpty { it.str("tag").let { t -> if (t.isNotEmpty()) "tag:$t" else "" } } }
    val photos = votes.json.optJSONArray("submissions").objects().filter { !it.optBoolean("mine") }
    var withdraw by remember { mutableStateOf<Long?>(null) }
    withdraw?.let { id -> Confirm("Withdraw this proposal?", "", "Withdraw", { act(id, "withdraw", JSONObject(), "Withdrawing…", "Withdrawn", say) }, { withdraw = null }) }
    LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        item {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                for ((k, lab) in listOf("all" to "All", "open" to "Waiting", "approved" to "Approved", "rejected" to "Rejected", "withdrawn" to "Withdrawn"))
                    FilterChip(status == k, { status = k }, label = { Text(lab) }, modifier = Modifier.semantics { contentDescription = "Status: $lab" + if (status == k) ", chosen" else "" })
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                for ((k, lab) in listOf("" to "All kinds", "equipment_photo" to "Equipment photos", "plate_photo" to "Tag plate photos",
                        "equipment" to "Location and notes", "link" to "Procedure links", "review" to "Tag readings",
                        "tag_add" to "Marked tags", "tag_remove,photo_delete" to "Removals"))
                    FilterChip(kind == k, { kind = k }, label = { Text(lab) }, modifier = Modifier.semantics { contentDescription = "Kind: $lab" + if (kind == k) ", chosen" else "" })
            }
        }
        if (!r.ok) item { Dim(r.error!!) }
        else if (mine.isEmpty()) item { Dim(if (status == "all" && kind.isEmpty()) "You have proposed nothing yet." else "Nothing matches these filters.") }
        items(groups.entries.toList()) { (key, subs) ->
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    val tag = subs.first().str("tag")
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(when { key.startsWith("tag:") -> "Tag without a code"; key.isEmpty() -> "Other"; else -> key },
                            style = MaterialTheme.typography.titleMedium, fontFamily = FontFamily.Monospace, modifier = Modifier.weight(1f))
                        if (tag.isNotEmpty()) TextButton(onClick = { open(tag) }) { Text("Open on the drawing") }
                    }
                    subs.forEachIndexed { i, sub ->
                        if (i > 0) HorizontalDivider()
                        Text(proposalTitle(sub).substringBefore(" · ") + if (sub.str("photo_kind") == "plate") " (tag plate)" else "", style = MaterialTheme.typography.titleSmall)
                        Dim(statusText(sub.str("status")) + " · " + whenText(sub.optLong("created")) + sub.str("note").let { if (it.isNotEmpty()) " · $it" else "" })
                        ProposalBody(sub)
                        if (sub.str("kind") == "photo") PhotoOf(sub.optJSONObject("payload")?.str("file").orEmpty())
                        Deciding.steps[sub.optLong("id")]?.takeIf { !it.finished }?.let { st -> Text(st.text, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.semantics { liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite }) }
                        if (sub.str("status") in setOf("pending", "conflict")) OutlinedButton(onClick = { withdraw = sub.optLong("id") },
                            enabled = sub.optLong("id") !in Deciding.steps) { Text("Withdraw") }
                    }
                }
            }
        }
        if (photos.isNotEmpty()) item { Section("Photos waiting for approval", "Vote for the ones you find useful; an admin decides.") {} }
        items(photos) { sub ->
            ListItem(headlineContent = { Text(sub.str("code").ifEmpty { sub.str("target") } + " · by " + sub.str("by_name")) },
                supportingContent = { Text("${sub.optInt("votes")} votes" + (if (sub.optBoolean("voted")) " (yours)" else "") +
                    (Deciding.steps[sub.optLong("id")]?.takeIf { !it.finished }?.let { " · " + it.text } ?: "")) },
                trailingContent = { TextButton(onClick = { act(sub.optLong("id"), "vote", JSONObject(), "Voting…", "Vote changed", say) },
                    enabled = sub.optLong("id") !in Deciding.steps) { Text(if (sub.optBoolean("voted")) "Unvote" else "Vote") } })
        }
    }
}

private fun statusText(s: String) = when (s) {
    "pending" -> "Waiting"; "conflict" -> "Held (clashes)"; "approved" -> "Approved"; "rejected" -> "Rejected"; "withdrawn" -> "Withdrawn"; else -> s
}

/** a History row in words (the same rules as apps/common/histline.nim): the line is the core's `summary`
 *  (api.historySummary). Before 2026-11-15 this read fields /api/revisions never sent (n, summary, by_name, at). */
internal fun historyTitle(x: JSONObject): String {
    val rev = if (x.has("rev") && !x.isNull("rev")) "#" + x.optLong("rev") + " " else ""
    val note = x.str("note")
    val showNote = note.isNotEmpty() && x.str("entity") !in setOf("user", "sheet")
    // the note isolated for direction (U+2068 … U+2069), as the core isolates the values in the summary
    return (rev + x.str("summary") + if (showNote) " (\u2068${note.replace('\n', ' ')}\u2069)" else "").trim()
}

internal fun historyBy(x: JSONObject): String {
    val who = x.str("full_name").ifEmpty { x.str("username") }.ifEmpty { "server console" }
    val ts = x.optLong("ts")
    return who + if (ts > 0) " · " + whenText(ts) else ""
}

internal fun historyUndoable(x: JSONObject): Boolean =
    x.has("hid") && !x.isNull("hid") && x.str("entity") !in setOf("user", "sheet")

@Composable
private fun History(rev: Int, say: (String) -> Unit) {
    val r = coreRead(Unit, rev) { call("GET", "/api/revisions", query = mapOf("limit" to "200")) }
    if (!r.ok) { Dim(r.error!!); return }
    val revs = r.json.optJSONArray("revisions").objects()
    var ask by remember { mutableStateOf<Pair<String, Any>?>(null) }
    ask?.let { (what, hid) ->
        if (what == "revert") Confirm("Revert this change?", "This writes a new change that undoes it; History keeps both.", "Revert", {
            work("Reverting…", { call("POST", "/api/revisions/$hid/revert", JSONObject()) }) { res -> say(res.error ?: "Reverted") }
        }, { ask = null })
        else Confirm("Restore to just after this change?", "Every later change is undone by new changes.", "Restore", {
            work("Restoring…", { call("POST", "/api/restore", JSONObject().put("hid", hid)) }) { res -> say(res.error ?: "Restored") }
        }, { ask = null })
    }
    // (the line saying what is on its way stays above the list: Revert and Restore further down are off meanwhile)
    Column {
    WorkingLine()
    LazyColumn(Modifier.weight(1f)) {
        item { Dim("Newest first. Revert undoes one change; Restore goes back to the state just after a change.") }
        if (revs.isEmpty()) item { Dim("No changes yet.") }
        items(revs) { x ->
            val hid = x.opt("hid")
            ListItem(headlineContent = { SelectionContainer { Text(historyTitle(x)) } },   // the line holds the code
                supportingContent = { Text(historyBy(x)) },
                trailingContent = {
                    if (historyUndoable(x)) Row {
                        val free = Working.what.value.isEmpty()
                        TextButton(onClick = { ask = "revert" to hid }, enabled = free) { Text("Revert") }
                        TextButton(onClick = { ask = "restore" to hid }, enabled = free) { Text("Restore") }
                    }
                })
        }
    }
    }
}

/** hide removed devices and people from the lists (the user, 2026-10-08: "Remove deleted users and devices"): a local
 *  setting of this device (POST /api/hidden); the log and History keep them */
private fun hide(ids: List<String>, on: Boolean, say: (String) -> Unit) =
    work(if (on) "Hiding…" else "Showing again…", { call("POST", "/api/hidden", JSONObject().put("ids", JSONArray(ids)).put("hide", on)) }) { r ->
        say(r.error ?: if (on) "Hidden" else "Shown again") }

private fun clearRemoved(say: (String) -> Unit) =
    work("Clearing removed…", { call("POST", "/api/hidden", JSONObject().put("clear_removed", true)) }) { r ->
        say(r.error ?: r.json.optInt("changed").let { n -> if (n == 0) "Nothing removed to clear" else "Cleared $n removed" }) }

@Composable
private fun People(rev: Int, say: (String) -> Unit) {
    var showHidden by remember { mutableStateOf(false) }
    val r = coreRead(showHidden, rev) { call("GET", "/api/users", query = if (showHidden) mapOf("show_hidden" to "1") else emptyMap()) }
    val nHidden = coreRead(Unit, rev) { call("GET", "/api/users", query = mapOf("show_hidden" to "1")).json.optJSONArray("users").objects().count { it.optBoolean("hidden") } }
    val free = Working.what.value.isEmpty()
    var un by rememberSaveable(PanelDrafts.reset) { mutableStateOf("") }
    var fn by rememberSaveable(PanelDrafts.reset) { mutableStateOf("") }
    var pos by rememberSaveable(PanelDrafts.reset) { mutableStateOf("") }
    if (un.isNotBlank() || fn.isNotBlank() || pos.isNotBlank()) HoldLinks()       // (a person being added)
    DraftFlag("people", un.isNotBlank() || fn.isNotBlank() || pos.isNotBlank())
    // (the line saying what is on its way stays above the page, which scrolls)
    Column {
    WorkingLine()
    Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
        if (!r.ok) Dim(r.error!!)
        Section("People", "Everyone who has an identity in this plant. Devices are added under Devices.") {
            val users = r.json.optJSONArray("users").objects()
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (users.any { it.has("active") && !it.optBoolean("active") && it.optInt("devices") > 0 && !it.optBoolean("hidden") })
                    OutlinedButton(onClick = { clearRemoved(say) }, enabled = free) { Text("Clear removed") }
                if (nHidden > 0 || showHidden) TextButton(onClick = { showHidden = !showHidden }) { Text(if (showHidden) "Hide hidden" else "Show hidden ($nHidden)") }
            }
            for (u in users) {
                val removed = u.has("active") && !u.optBoolean("active") && u.optInt("devices") > 0
                val waiting = u.has("active") && !u.optBoolean("active") && u.optInt("devices") == 0
                ListItem(headlineContent = { Text(u.str("full_name") + " (" + u.str("username") + ")") },
                    supportingContent = { Text(u.str("role") + u.str("position").let { if (it.isNotEmpty()) " · $it" else "" } +
                        (if (removed) " · removed" else "") + (if (waiting) " · no device yet" else "") + (if (u.optBoolean("hidden")) " · hidden" else "")) },
                    trailingContent = {
                        val pid = u.str("person")
                        if ((removed || u.optBoolean("hidden")) && pid.isNotEmpty()) TextButton(onClick = { hide(listOf(pid), !u.optBoolean("hidden"), say) }, enabled = free) {
                            Text(if (u.optBoolean("hidden")) "Show" else "Hide")
                        }
                    })
            }
        }
        Section("Add a person", "For someone whose device will join later (by QR code, request file or nearby admin).") {
            OutlinedTextField(un, { un = it }, label = { Text("Username") }, singleLine = true, enabled = free, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(fn, { fn = it }, label = { Text("Full name") }, singleLine = true, enabled = free, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(pos, { pos = it }, label = { Text("Position (job title)") }, singleLine = true, enabled = free, modifier = Modifier.fillMaxWidth())
            Button(onClick = {
                if (pos.isBlank()) { say("Enter the position (job title): every new member needs one."); return@Button }
                val name = un.trim()
                val body = JSONObject().put("username", name.lowercase()).put("full_name", fn.trim()).put("position", pos.trim()).put("role", "user")
                work("Adding \u2068$name\u2069…", { call("POST", "/api/users", body) }) { res ->
                    if (res.ok) { say("Added \u2068$name\u2069"); un = ""; fn = ""; pos = "" } else say(res.error!!) }
            }, enabled = free) { Text("Add") }
            // (also here, beside the button: the line above the page can be out of view after scrolling down to Add)
            if (!free) Dim(Working.what.value)
        }
    }
    }
}

@Composable
private fun Devices(rev: Int, admin: Boolean, say: (String) -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var showHidden by remember { mutableStateOf(false) }
    val r = coreRead(showHidden, rev) { call("GET", "/api/devices", query = if (showHidden) mapOf("show_hidden" to "1") else emptyMap()) }
    var poll by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) { while (true) { delay(3000); poll++ } }      // join requests arrive without a log change
    val reqs = coreRead(Unit, rev, poll, admin) { if (admin) call("GET", "/api/join-requests").json.optJSONArray("requests").objects() else emptyList() }
    var remove by remember { mutableStateOf<JSONObject?>(null) }
    var invite by remember { mutableStateOf(false) }
    remove?.let { d -> Confirm("Remove this device?", "It stops receiving data, and wipes the plant from itself if it ever connects again.", "Remove device", {
        val dev = d.str("device")
        work("Removing the device…", { call("POST", "/api/devices/revoke", JSONObject().put("device", dev)) }) { res -> say(res.error ?: "Removed") }
    }, { remove = null }) }
    if (invite) { InviteDialog(say) { invite = false } }
    val openReq = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        val req = runCatching { JSONObject(ctx.contentResolver.openInputStream(uri)!!.use { it.readBytes() }.toString(Charsets.UTF_8)) }.getOrNull()
        if (req == null) { say("That is not a join request"); return@rememberLauncherForActivityResult }
        work("Adding the device…", { call("POST", "/api/devices/import-request", JSONObject().put("request", req).put("existing_ok", true)) }) { res ->
            say(res.error ?: "The device is certified; it joins with its next sync (or send it a bundle).") }
    }
    val saveBundle = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/gzip")) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        scope.launch {
            val msg = withContext(Dispatchers.IO) {
                val a = kks.explorer.core.Core.api("GET", "/api/bundle")
                if (a.status >= 400 || a.bytes == null) a.json.optString("error", "could not make a bundle")
                else { ctx.contentResolver.openOutputStream(uri)?.use { it.write(a.bytes) }; "Saved. The bundle holds the plant's data unencrypted: hand it over directly." }
            }
            say(msg)
        }
    }
    // (every change here is sent off the main thread: the core replays its log after one; its buttons wait meanwhile)
    val free = Working.what.value.isEmpty()
    @Composable fun rows(list: List<JSONObject>) = list.forEach { x ->
        val dev = x.str("device")
        ListItem(headlineContent = { Text(x.str("label").ifEmpty { "device" } + " · " + x.str("username") + if (x.optBoolean("this_computer")) " (this phone)" else "") },
            supportingContent = { Text(dev.take(16) + "…" + (if (x.optBoolean("revoked")) " · removed" else "") + if (x.optBoolean("hidden")) " · hidden" else "") },
            trailingContent = {
                if (!x.optBoolean("revoked") && !x.optBoolean("this_computer")) TextButton(onClick = { remove = x }, enabled = free) { Text("Remove") }
                else if (admin && x.optBoolean("revoked")) TextButton(onClick = { hide(listOf(dev), !x.optBoolean("hidden"), say) }, enabled = free) {
                    Text(if (x.optBoolean("hidden")) "Show" else "Hide")
                }
            })
    }
    // (the line saying what is on its way stays above the page, which scrolls)
    Column {
    WorkingLine()
    Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
        if (!r.ok) Dim(r.error!!)
        Section("Your devices") { rows(r.json.optJSONArray("mine").objects()) }
        if (admin) {
            Section("All devices") {
                val all = r.json.optJSONArray("all").objects()
                val nHidden = r.json.optInt("hidden")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (all.any { it.optBoolean("revoked") && !it.optBoolean("hidden") }) OutlinedButton(onClick = { clearRemoved(say) }, enabled = free) { Text("Clear removed") }
                    if (nHidden > 0 || showHidden) TextButton(onClick = { showHidden = !showHidden }) { Text(if (showHidden) "Hide hidden" else "Show hidden ($nHidden)") }
                }
                rows(all)
            }
            if (reqs.isNotEmpty()) Section("Waiting to join", "Accept only if the code on the other device is the same.") {
                for (x in reqs) key(x.str("device")) {
                    val q = x.optJSONObject("request") ?: JSONObject()
                    ListItem(headlineContent = { Text(q.str("full_name") + " (" + q.str("username") + ") · " + q.str("label")) },
                        supportingContent = { Column {
                            Text("code " + x.str("code"), fontFamily = FontFamily.Monospace)
                            if (q.str("position").isNotEmpty()) Text(q.str("position"))
                            if (x.optBoolean("needs_position")) Text("No position: a new member needs one. Refuse, and ask them to send a new request with their job title.",
                                color = MaterialTheme.colorScheme.error)
                        } },
                        trailingContent = { Row {
                            val decide = { a: String ->
                                val d = x.str("device")
                                work(if (a == "accept") "Accepting…" else "Refusing…", {
                                    call("POST", "/api/join-requests/$d", JSONObject().put("action", a).put("existing_ok", true)) }) { res ->
                                    say(res.error ?: if (a == "accept") "Accepted" else "Refused") }
                            }
                            // (Refuse acts at once, as on the other clients: the device can ask again; #365 left it so)
                            TextButton(onClick = { decide("accept") }, enabled = free) { Text("Accept") }
                            TextButton(onClick = { decide("refuse") }, enabled = free) { Text("Refuse") }
                        } })
                }
            }
            Section("Add a device with a QR code", "The new device scans it, or you copy its text over.") {
                Button(onClick = { invite = true }) { Text("Show an invite") }
            }
            Section("Add a device from a request file", "Someone made a join request (.kksjoin) on their device and sent it to you.") {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { openReq.launch(arrayOf("*/*")) }, enabled = free) { Text("Open a join request…") }
                    OutlinedButton(onClick = { saveBundle.launch("plant.kksbundle") }) { Text("Save a bundle…") }
                }
            }
        }
    }
    }
}

/** an invite as a QR code + text; the admin accepts the device that uses it (§16) */
@Composable
private fun InviteDialog(say: (String) -> Unit, onClose: () -> Unit) {
    val clip = LocalClipboardManager.current
    // (made, decided and ended off the main thread: an accept certifies the device, a write to the log like any
    // approval's)
    var made by remember { mutableStateOf<Result?>(null) }
    LaunchedEffect(Unit) { made = withContext(Dispatchers.IO) { call("POST", "/api/invites", JSONObject()) } }
    val m = made
    if (m == null) {
        AlertDialog(onDismissRequest = onClose, title = { Text("Add a device") }, text = { Text("Making an invite…",
            Modifier.semantics { liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite }) },
            confirmButton = { TextButton(onClick = onClose) { Text("Close") } })
        return
    }
    if (!m.ok) { LaunchedEffect(Unit) { say(m.error!!); onClose() }; return }
    val code = m.json.str("code")
    val token = m.json.optJSONObject("invite")?.str("token").orEmpty()
    val qr = remember(code) { Qr.bitmap(code, 6) }
    var state by remember { mutableStateOf<JSONObject?>(null) }
    var decided by remember { mutableStateOf("") }
    var deciding by remember { mutableStateOf("") }
    var ended by remember { mutableStateOf(false) }      // (accepted or refused: nothing to cancel)
    LaunchedEffect(token) {
        while (decided.isEmpty()) {
            val s = withContext(Dispatchers.IO) { call("GET", "/api/invites/$token") }
            if (!s.ok) break
            state = s.json
            if (s.json.str("state") in setOf("accepted", "refused", "expired")) break
            delay(2000)
        }
    }
    fun send(action: String) {
        if (deciding.isNotEmpty() || decided.isNotEmpty()) return       // (a second tap while the first one goes)
        deciding = if (action == "accept") "Accepting…" else "Refusing…"
        sending.launch {
            val res = try { withContext(Dispatchers.IO) { call("POST", "/api/invites/$token", JSONObject().put("action", action).put("existing_ok", true)) } }
                      finally { deciding = "" }
            if (res.error == null) ended = true
            decided = res.error ?: if (action == "accept") "Accepted: the device syncs now." else "Refused."
            say(decided)        // (also when the dialog was closed meanwhile: the answer is never lost)
        }
    }
    // Back and Close end an invite still open (not while a decision is on its way, which ends it itself)
    fun close() {
        if (deciding.isEmpty() && !ended && state?.str("state") !in setOf("accepted", "refused"))
            sending.launch(Dispatchers.IO) { call("POST", "/api/invites/$token", JSONObject().put("action", "cancel")) }
        onClose()
    }
    // (a tap beside it does nothing: it ended the invite, maybe while the new phone was scanning it; Back and Close still do)
    AlertDialog(onDismissRequest = { close() }, properties = androidx.compose.ui.window.DialogProperties(dismissOnClickOutside = false), title = { Text("Add a device") }, text = {
        Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            if (qr != null) Image(qr.asImageBitmap(), "QR code of the invite", Modifier.fillMaxWidth().aspectRatio(1f), filterQuality = FilterQuality.None)
            Dim("Scan this with the new phone, or copy the text to the new computer (Join with a code). Valid for 15 minutes, for one device.")
            SelectionContainer { Text(code, fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodySmall) }
            TextButton(onClick = { clip.setText(AnnotatedString(code)); say("Copied") }) { Text("Copy the text") }
            val st = state
            when {
                decided.isNotEmpty() -> Text(decided)
                st?.str("state") == "asked" -> {
                    val q = st.optJSONObject("request") ?: JSONObject()
                    Text("A device asks to join: ${q.str("full_name")} (${q.str("username")}), ${q.str("label")}" +
                        q.str("position").let { if (it.isNotEmpty()) ", $it" else "" } +
                        if (st.opt("existing") != null && st.opt("existing") != JSONObject.NULL) ". That username exists: it becomes their new device." else "")
                    if (st.optBoolean("needs_position")) Text("No position: a new member needs one. Refuse, and ask them to join again with their job title.",
                        color = MaterialTheme.colorScheme.error)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                        Button(onClick = { send("accept") }, enabled = deciding.isEmpty()) { Text("Accept") }
                        OutlinedButton(onClick = { send("refuse") }, enabled = deciding.isEmpty()) { Text("Refuse") }
                    }
                    Text(deciding, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.semantics { liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite })
                }
                st?.str("state") == "expired" -> Text("Expired. Close this and make a new one.")
                else -> Text("Waiting for a device…")
            }
        }
    }, confirmButton = { TextButton(onClick = { close() }) { Text("Close") } })
}

@Composable
private fun Account(rev: Int, say: (String) -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val me = remember(rev) { call("GET", "/api/me").json.optJSONObject("user") ?: JSONObject() }
    // (saved, and not put back by a sync while something is typed: #366)
    // (fn0, pos0: the values the fields started from; a change that arrives follows into a field not typed in)
    var fn0 by rememberSaveable(PanelDrafts.reset) { mutableStateOf(me.str("full_name")) }
    var pos0 by rememberSaveable(PanelDrafts.reset) { mutableStateOf(me.str("position")) }
    var fn by rememberSaveable(PanelDrafts.reset) { mutableStateOf(fn0) }
    var pos by rememberSaveable(PanelDrafts.reset) { mutableStateOf(pos0) }
    LaunchedEffect(me) {
        val f = me.str("full_name"); if (fn.trim() == fn0.trim()) fn = f; fn0 = f
        val p = me.str("position"); if (pos.trim() == pos0.trim()) pos = p; pos0 = p
    }
    var addr by rememberSaveable(PanelDrafts.reset) { mutableStateOf("") }
    var metered by remember { mutableStateOf(SyncWorker.metered(ctx)) }
    val relay0 = remember(rev) { Sync.config().optString("relay_url") }
    var relayFrom by rememberSaveable(PanelDrafts.reset) { mutableStateOf(relay0) }
    var relay by rememberSaveable(PanelDrafts.reset) { mutableStateOf(relayFrom) }
    LaunchedEffect(relay0) { if (relay.trim().trimEnd('/') == relayFrom.trim().trimEnd('/')) relay = relay0; relayFrom = relay0 }
    // (as saved: the name and position trimmed, the relay without a trailing "/", so a saved value is not "typed")
    val accountTyped = fn.trim() != fn0.trim() || pos.trim() != pos0.trim() || addr.isNotBlank() ||
        relay.trim().trimEnd('/') != relayFrom.trim().trimEnd('/')
    if (accountTyped) HoldLinks()   // (typed, not saved)
    DraftFlag("account", accountTyped)
    var tick by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) { while (true) { delay(5000); tick++ } }
    Column(Modifier.verticalScroll(rememberScrollState())) {
        Section("Your details") {
            Text("${me.str("username")} · ${me.str("role")}")
            OutlinedTextField(fn, { fn = it }, label = { Text("Full name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(pos, { pos = it }, label = { Text("Position") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            Button(onClick = { val r = call("POST", "/api/profile", JSONObject().put("full_name", fn.trim()).put("position", pos.trim())); say(r.error ?: "Saved") }) { Text("Save") }
        }
        Section("Sync", "Devices on the same Wi-Fi find each other; others can be reached by address.") {
            key(tick) {
                val last = Sync.peers.values.maxOfOrNull { it.lastOk } ?: 0L
                Text("This phone: ${Sync.device().take(16)}… · sync port ${if (Sync.port > 0) Sync.port else "off"}")
                Dim(if (Sync.syncing) "Syncing…" else if (last > 0) "Last sync ${whenText(last / 1000)}" else "Not synced yet")
                if (Ux.on(ctx, "offline-state")) SyncStateLine(indent = 0.dp)   // #372
                val st = kks.explorer.sync.Internet.state
                val on = kks.explorer.sync.Internet.online.size
                val how = when (kks.explorer.sync.Internet.lastHow) { "direct" -> " · last sync direct"; "relay" -> " · last sync through the relay"; else -> "" }
                if (st != "off") Dim(if (st == "online") "Internet: on the relay, $on other device${if (on == 1) "" else "s"} online$how" else "Internet: $st")
            }
            key(tick) {
                Sync.backgroundLimit(ctx)?.let { why ->
                    Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer), modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp)) {
                            Text("This phone limits background sync", style = MaterialTheme.typography.titleSmall)
                            Text("It syncs when the app is open, when you press Sync now, and often while charging, but not every 15 minutes on its own ($why). " +
                                 "Some phones (Honor, Huawei, Xiaomi and others) do this whatever the app asks. If you want, allow background activity for Walkdown in its settings (Battery, App launch).",
                                 style = MaterialTheme.typography.bodySmall)
                            TextButton(onClick = {
                                ctx.startActivity(android.content.Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                                    android.net.Uri.fromParts("package", ctx.packageName, null)).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK))
                            }) { Text("Open the app's settings") }
                        }
                    }
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Sync on metered networks (mobile data)", Modifier.weight(1f))
                Switch(metered, { metered = it; SyncWorker.setMetered(ctx, it) })
            }
            if (me.str("role") == "manager") {
                // §18: the plant's relay, a setting every device learns at its next sync (the manager only)
                OutlinedTextField(relay, { relay = it }, label = { Text("Internet relay (wss://…), empty = off") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                Button(onClick = {
                    val r = call("POST", "/api/settings/relay", JSONObject().put("url", relay.trim()))
                    if (r.error == null) kks.explorer.sync.Internet.restart()
                    say(r.error ?: if (relay.isBlank()) "Relay removed" else "Relay saved: every device learns it at its next sync")
                }) { Text("Save relay") }
            }
            OutlinedTextField(addr, { addr = it }, label = { Text("Sync with an address (host:port@device)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            Button(onClick = {
                val t = addr.trim()
                scope.launch {
                    val msg = withContext(Dispatchers.IO) {
                        if (t.isEmpty()) Sync.syncAll(ctx.applicationContext, wait = true).let { n -> if (n > 0) "Synced with $n device${if (n == 1) "" else "s"}" else "No other device reached" }
                        else {
                            val at = t.lastIndexOf('@'); val colon = t.lastIndexOf(':', maxOf(0, at))
                            if (at < 0 || colon < 0) "Write it as host:port@device"
                            else try {
                                kks.explorer.core.Net.syncWith(t.substring(0, colon), t.substring(colon + 1, at).toInt(), t.substring(at + 1))
                                Sync.remember(ctx, t.substring(0, colon), t.substring(colon + 1, at).toInt(), t.substring(at + 1)); "Synced"
                            } catch (e: Exception) { Errors.syncFailed(t.substring(0, colon), t.substring(colon + 1, at).toIntOrNull() ?: 0, e) }
                        }
                    }
                    say(msg)
                }
            }) { Text("Sync now") }
        }
        DiagnosticsCard(rev, say)
    }
}

/** the leaderboard (the user, 2026-10-08), /api/leaderboard: a name and numbers per person, nothing else (the core
 *  leaves out IDs, usernames, roles); a row opens the counts per kind */
@Composable
private fun Leaderboard(rev: Int) {
    val r = coreRead(Unit, rev) { call("GET", "/api/leaderboard") }
    if (!r.ok) { Dim(r.error!!); return }
    val kinds = r.json.optJSONObject("kinds") ?: JSONObject()
    val people = r.json.optJSONArray("people").objects()
    var open by remember { mutableStateOf("") }
    LazyColumn(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        item { Dim("Everyone's proposals and direct changes, counted from the whole plant log. Sorted by approved, then total.") }
        if (people.isEmpty()) item { Dim("Nobody has proposed anything yet.") }
        items(people) { p ->
            val key = p.str("key")
            val rate = if (p.isNull("approval_rate")) "" else " · ${(p.optDouble("approval_rate") * 100).toInt()} % approved"
            Card(Modifier.fillMaxWidth().clickable(onClickLabel = if (open == key) "Hide the details" else "Show the details") { open = if (open == key) "" else key }) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("${p.optInt("rank")}.", style = MaterialTheme.typography.titleMedium, modifier = Modifier.width(36.dp))
                        Text(p.str("name"), style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                        Text("${p.optInt("approved")}", style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.primary)
                    }
                    Dim("${p.optInt("approved")} approved · ${p.optInt("pending")} waiting · ${p.optInt("rejected")} rejected · ${p.optInt("total")} in all$rate")
                    if (open == key) {
                        if (p.optInt("direct") > 0) Dim("${p.optInt("direct")} made directly as an admin")
                        if (p.optInt("withdrawn") > 0) Dim("${p.optInt("withdrawn")} withdrawn")
                        if (p.optInt("decided") > 0) Dim("${p.optInt("decided")} decided as an approver")
                        if (p.optInt("votes") > 0 || p.optInt("comments") > 0) Dim("${p.optInt("votes")} votes · ${p.optInt("comments")} comments")
                        val ks = p.optJSONObject("kinds") ?: JSONObject()
                        for (k in kinds.keys()) ks.optJSONObject(k)?.takeIf { it.optInt("total") > 0 }?.let { c ->
                            Text("${kinds.str(k)}: ${c.optInt("approved")} approved of ${c.optInt("total")}" +
                                (if (c.optInt("pending") > 0) ", ${c.optInt("pending")} waiting" else "") +
                                (if (c.optInt("rejected") > 0) ", ${c.optInt("rejected")} rejected" else ""), style = MaterialTheme.typography.bodyMedium)
                        }
                        if (p.optLong("last") > 0) Dim("Last: " + whenText(p.optLong("last")))
                    }
                }
            }
        }
    }
}

/** decision 0044: this version, the newest release, Check now / Install */
@Composable
private fun UpdatesCard() {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    Section("Updates", "This is Walkdown ${Updates.current(ctx)}. New versions are checked once a day and installed only when you tap Install.") {
        val l = Updates.latest
        when {
            Updates.busy != null -> Text(Updates.busy!!)
            l != null && Updates.available(ctx) -> {
                Text("Version ${l.version} is out.")
                if (l.notes.isNotBlank()) Dim(l.notes.take(600))
                Button(onClick = { scope.launch(Dispatchers.IO) { Updates.install(ctx.applicationContext) } }) { Text("Download and install") }
            }
            Updates.checked > 0 && Updates.error == null -> Dim("Up to date.")
        }
        Updates.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        TextButton(onClick = { scope.launch(Dispatchers.IO) { Updates.check(ctx.applicationContext) } }, enabled = Updates.busy == null) { Text("Check now") }
    }
}

/** decision 0040: everyone sees whether reports are on; the manager switches them from their own device */
@Composable
private fun DiagnosticsCard(rev: Int, say: (String) -> Unit) {
    val d = remember(rev) { call("GET", "/api/diagnostics").json }
    val on = d.optBoolean("on")
    Section("Diagnostics reports", if (on) "On: this phone sends the manager short error reports (crashes, failed syncs, app errors). Never plant data or passwords."
                                   else "Off: this phone sends no error reports.") {
        if (d.optBoolean("can_switch")) Button(onClick = {
            val r = call("POST", "/api/diagnostics", JSONObject().put("on", !on))
            say(r.error ?: if (on) "Reports off" else "Reports on: every device learns it at its next sync")
        }) { Text(if (on) "Switch reports off" else "Switch reports on") }
    }
}

/** the manager's reports, newest first, each with Copy (for Claude); "Copy all" on top */
@Composable
private fun DiagnosticsReports(rev: Int) {
    val d = remember(rev) { call("GET", "/api/diagnostics").json }
    val reports = d.optJSONArray("reports") ?: JSONArray()
    val clip = androidx.compose.ui.platform.LocalClipboardManager.current
    val fmt = remember { SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.getDefault()) }
    LazyColumn(Modifier.fillMaxSize()) {
        if (!d.optBoolean("on")) item { Dim("Reports are off (Account → Diagnostics reports).") }
        if (d.has("can_read") && !d.optBoolean("can_read")) item { Dim("This phone holds no report key yet. Reports open on the device you switched them on from, and on your other devices after they synced with it.") }
        if (reports.length() == 0) item { Dim("No reports yet.") }
        else item { Button(onClick = { clip.setText(androidx.compose.ui.text.AnnotatedString(reports.toString())) }) { Text("Copy all reports (for Claude)") } }
        items((0 until reports.length()).toList()) { i ->
            val r = reports.getJSONObject(i)
            val rep = r.optJSONObject("report")
            Card(Modifier.fillMaxWidth().padding(vertical = 6.dp)) { Column(Modifier.padding(12.dp)) {
                Text(r.optString("username").ifEmpty { "?" } + " · " + r.optString("label").ifEmpty { "device" } + " · " + fmt.format(Date(r.optLong("at"))),
                     style = MaterialTheme.typography.titleSmall)
                if (rep == null) Dim("Not readable here: sealed to a report key this phone doesn't hold.")
                else {
                    Dim(rep.optString("app") + " " + rep.optString("version") + " · " + rep.optString("platform") + " · " + rep.optString("model"))
                    val evs = rep.optJSONArray("events") ?: JSONArray()
                    for (j in 0 until minOf(evs.length(), 30)) {
                        val ev = evs.getJSONObject(j)
                        val n = ev.optInt("n", 1)
                        Text(ev.optString("kind") + (if (n > 1) " ×$n" else "") + " · " + fmt.format(Date(ev.optLong("at"))) + " · " + ev.optString("text").lineSequence().first(),
                             style = MaterialTheme.typography.bodySmall)
                    }
                }
                TextButton(onClick = { clip.setText(androidx.compose.ui.text.AnnotatedString(r.toString())) }) { Text("Copy") }
            } }
        }
    }
}

/** what a proposal is about, in words: "Location and notes · 10LCE29AA109" (not the raw kind and entity key) */
fun proposalTitle(sub: JSONObject): String {
    val p = sub.optJSONObject("payload") ?: JSONObject()
    val what = when (sub.str("kind")) {
        "equipment" -> "Location and notes"; "photo" -> "New photo"; "photo_delete" -> "Remove a photo"
        "link" -> if (p.optBoolean("on", true)) "Link to a procedure step" else "Unlink from a procedure step"
        "review" -> "Tag reading"; "tag_add" -> "Missing tag"; "tag_remove" -> "Remove a marked tag"; else -> sub.str("kind")
    }
    val about = p.str("kks").ifEmpty { sub.str("target").substringAfter(':') }
    return if (about.isNotEmpty()) "$what · $about" else what
}

/** a proposal's content as label/value rows: for equipment, each changed field as old → new (and the value now, when
 *  it changed since); before 2026-10-05 this was the raw payload ("changes: {"area":…}") and a "Now: … null" line */
@Composable
fun ProposalBody(sub: JSONObject) {
    val p = sub.optJSONObject("payload") ?: JSONObject()
    val rows = ArrayList<Triple<String, String, String>>()        // label, old (or ""), new
    when (sub.str("kind")) {
        "equipment" -> {
            val ch = p.optJSONObject("changes") ?: JSONObject(); val base = p.optJSONObject("base") ?: JSONObject()
            val live = sub.optJSONArray("live").objects().firstOrNull()?.optJSONObject("value")
            val names = FIELDS.toMap()
            for (k in ch.keys()) {
                fun txt(o: JSONObject?, key: String): String = when (val v = o?.opt(key)) {
                    null, JSONObject.NULL -> ""; is JSONArray -> v.objects().joinToString("; ") { it.str("k") + ": " + it.str("v") }; else -> v.toString() }
                val old = txt(base, k); val now = txt(live, k)
                rows.add(Triple(names[k] ?: if (k == "custom") "Other fields" else k, if (now != old && now.isNotEmpty()) "$old (now: $now)" else old, txt(ch, k)))
            }
        }
        "photo" -> { p.str("caption").let { if (it.isNotEmpty()) rows.add(Triple("Caption", "", it)) } }
        "link" -> { rows.add(Triple("Procedure", "", p.str("proc"))); rows.add(Triple("Step", "", p.str("step"))) }
        "review" -> p.optJSONObject("data")?.let { d ->
            rows.add(Triple("Decision", "", if (d.str("status") == "rejected") "Not a tag" else "Confirmed"))
            if (d.str("kks").isNotEmpty()) rows.add(Triple("KKS", "", d.str("kks") + d.str("suffix")))
            if (d.str("isa").isNotEmpty()) rows.add(Triple("Function letters", "", d.str("isa")))
        }
        "tag_add" -> {
            rows.add(Triple("Sheet", "", p.str("sheet")))
            if (p.str("isa").isNotEmpty()) rows.add(Triple("Function letters", "", p.str("isa")))
            if (p.str("note").isNotEmpty()) rows.add(Triple("Note", "", p.str("note")))
        }
        "photo_delete" -> {}
        else -> { val t = summary(p); if (t.isNotEmpty()) rows.add(Triple("", "", t)) }
    }
    if (rows.isEmpty()) return
    Surface(color = MaterialTheme.colorScheme.surfaceContainerHighest, shape = MaterialTheme.shapes.small, modifier = Modifier.fillMaxWidth()) {
        Column {
            rows.forEachIndexed { i, (label, old, new) ->
                if (i > 0) HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                Column(Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 8.dp).semantics(mergeDescendants = true) {}) {
                    if (label.isNotEmpty()) Text(label, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    if (old.isNotEmpty()) Text(old, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textDecoration = androidx.compose.ui.text.style.TextDecoration.LineThrough,
                        modifier = Modifier.semantics { contentDescription = "was: $old" })
                    SelectionContainer { Text(new.ifEmpty { "(empty)" }, style = MaterialTheme.typography.bodyLarge) }
                }
            }
        }
    }
}
