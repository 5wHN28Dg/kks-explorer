package kks.explorer.core

import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import org.json.JSONObject
import java.util.concurrent.Callable
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.Executors

/**
 * The Nim core (libkks.so, decision 0032). Every call runs on one thread ("kks-core"): the core is single-threaded.
 * Answers are the same JSON as the web pages get from the server.
 */
object Core {
    init { System.loadLibrary("kks") }

    @JvmStatic private external fun nInit()
    @JvmStatic private external fun nOpen(dir: ByteArray, key: ByteArray, handle: ByteArray, pub: ByteArray, label: ByteArray): Long
    @JvmStatic private external fun nApi(h: Long, meth: ByteArray, path: ByteArray, query: ByteArray, body: ByteArray): ByteArray
    @JvmStatic private external fun nFile(h: Long, path: ByteArray): ByteArray?
    @JvmStatic private external fun nSyncStart(h: Long, initiator: Boolean, remote: ByteArray, adopt: ByteArray): Long
    @JvmStatic private external fun nSyncFeed(s: Long, data: ByteArray): ByteArray
    @JvmStatic private external fun nSyncInfo(s: Long): ByteArray
    @JvmStatic private external fun nSyncEnd(s: Long)
    @JvmStatic private external fun nSheet(h: Long, id: ByteArray): ByteArray?
    @JvmStatic private external fun nFig(h: Long, id: Int, cmd: ByteArray): ByteArray?
    @JvmStatic private external fun nRudpNew(session: ByteArray, dead: Double, now: Double): Long
    @JvmStatic private external fun nRudpStep(id: Long, op: Int, data: ByteArray, now: Double): ByteArray

    private val thread = Executors.newSingleThreadExecutor { Thread(it, "kks-core") }
    private val main = Handler(Looper.getMainLooper())
    private var h = 0L
    val listeners = CopyOnWriteArrayList<(String) -> Unit>()

    /** the core's change notice (called on the core thread, from C) */
    @JvmStatic fun changed(why: ByteArray) {
        val w = why.toString(Charsets.UTF_8)
        main.post { listeners.forEach { it(w) } }
    }

    /** runs f on the core thread and waits for it. `what` names the call: in a debug build a wait on the main thread is
     *  logged as "KKSMainCall <what> <ms>" (the e2e checks that an approval and the reloads after it wait off the main
     *  thread: the core replays its log after a change, which froze the app for seconds on every approval) */
    private fun <T> onCore(what: String, f: () -> T): T {
        val onMain = kks.explorer.v2.BuildConfig.DEBUG && Looper.myLooper() == Looper.getMainLooper()
        val t0 = if (onMain) android.os.SystemClock.elapsedRealtime() else 0L
        try {
            return thread.submit(Callable {
                openFailed?.let { throw IllegalStateException("the core did not open: ${it.message}", it) }
                f()
            }).get()
        } finally {
            if (onMain) android.util.Log.w("KKSMainCall", "$what ${android.os.SystemClock.elapsedRealtime() - t0}")
        }
    }
    private fun b(s: String) = s.toByteArray(Charsets.UTF_8)

    /** Opens the core on its thread without waiting (decision 0061): the activity and its first frame are made
     *  meanwhile. Every later call queues behind the open on the same thread, so none sees the core unopened. */
    fun openInBackground(ctx: Context) {
        thread.submit { try { openNow(ctx) } catch (t: Throwable) { openFailed = t } }
    }
    /** why the background open failed: every later call fails with it (as the open in App.onCreate once did),
     *  never a core that answers as if this phone had joined nothing */
    @Volatile private var openFailed: Throwable? = null

    fun open(ctx: Context) = onCore("open") { openNow(ctx) }

    private fun openNow(ctx: Context) {
        nInit()
        if (h == 0L) {
            val dir = ctx.filesDir.resolve("core").absolutePath
            val t0 = android.os.SystemClock.elapsedRealtime()
            h = nOpen(b(dir), Keys.storageKey(ctx), b("ks:" + Keys.DEVICE), Keys.devicePublic(), b(Build.MODEL ?: "phone"))
            // measurements (docs/m6/MEASUREMENTS.md): the core's open, which reads the saved replayed state or
            // replays the whole log (PROTOCOL-v2 §15b)
            val how = if (h != 0L && JSONObject(nApi(h, b("GET"), b("/native/config"), b("{}"), b("")).toString(Charsets.UTF_8))
                    .optJSONObject("json")?.optBoolean("state_from_saved") == true) "saved state read" else "replayed"
            android.util.Log.i("KKSTime", "core open + replay ${android.os.SystemClock.elapsedRealtime() - t0} ms ($how), " +
                "${android.os.SystemClock.uptimeMillis() - android.os.Process.getStartUptimeMillis()} ms after process start")
            // the program's KKS decode tables (data/kks.json, shipped in the app)
            val tables = ctx.assets.open("data/kks.json").readBytes()
            nApi(h, b("POST"), b("/native/tables"), b("{}"), tables)
            // the app's own courses (data/courses, used when the plant has published none): JSON in, pictures by name
            val names = ctx.assets.list("data/courses")?.toList() ?: emptyList()
            val files = org.json.JSONArray()
            for (n in names.filter { it.endsWith(".json") })
                files.put(org.json.JSONArray().put(n).put(ctx.assets.open("data/courses/$n").readBytes().toString(Charsets.UTF_8)))
            val body = JSONObject().put("files", files).put("images", org.json.JSONArray(names.filter { it.endsWith(".jxl") }))
            nApi(h, b("POST"), b("/native/course-files"), b("{}"), b(body.toString()))
        }
    }

    /** keeps the replayed state for the next start, when it changed (PROTOCOL-v2 §15b); does not wait */
    fun saveState() { thread.submit { if (h != 0L) runCatching { nApi(h, b("POST"), b("/native/save-state"), b("{}"), b("")) } } }

    data class Answer(val status: Int, val json: JSONObject, val bytes: ByteArray? = null)

    /** a request to the local API (or /native/… for the phone's own needs) */
    fun api(meth: String, path: String, body: JSONObject? = null, query: Map<String, String> = emptyMap()): Answer = onCore(path) {
        val q = JSONObject(query)
        val raw = nApi(h, b(meth), b(path), b(q.toString()), b(body?.toString() ?: ""))
        val r = JSONObject(raw.toString(Charsets.UTF_8))
        val j = r.opt("json") as? JSONObject ?: JSONObject()
        Answer(r.getInt("status"), j, r.optString("bytes", "").takeIf { it.isNotEmpty() }?.let { android.util.Base64.decode(it, 0) })
    }

    fun file(path: String): ByteArray? = onCore("file $path") { nFile(h, b(path)) }

    /** the reliable UDP stream of the direct path (core/src/kks/rudp.nim; the socket is sync/Direct.kt's) */
    fun rudpNew(session: ByteArray, dead: Double, now: Double): Long = onCore("rudp") { nRudpNew(session, dead, now) }
    /** op 1 datagram in, 2 timers, 3 bytes out, 4 finish, 5 free → the packed result (Direct.Step) */
    fun rudpStep(id: Long, op: Int, data: ByteArray, now: Double): ByteArray = onCore("rudp") { nRudpStep(id, op, data, now) }
    /** one frame of a course figure: u32 + state JSON + drawing ops (kksa/figops.nim); null when it is gone */
    fun fig(id: Int, cmd: JSONObject): ByteArray? = onCore("fig") { nFig(h, id, b(cmd.toString())) }
    /** a sheet's path store, decoded (views.flat layout) */
    fun sheet(id: String): ByteArray? = onCore("sheet") { nSheet(h, b(id)) }

    // §15 sessions: the Kotlin side owns the TLS connection and feeds the plaintext through
    fun syncStart(initiator: Boolean, remote: String, adoptRoot: String = ""): Long = onCore("sync") { nSyncStart(h, initiator, b(remote), b(adoptRoot)) }
    fun syncFeed(s: Long, data: ByteArray): ByteArray = onCore("sync") { nSyncFeed(s, data) }
    fun syncInfo(s: Long): JSONObject = onCore("sync") { JSONObject(nSyncInfo(s).toString(Charsets.UTF_8)) }
    fun syncEnd(s: Long) = onCore("sync") { nSyncEnd(s) }
}
