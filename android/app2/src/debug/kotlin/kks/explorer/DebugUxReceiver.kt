package kks.explorer

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** Debug builds only: turn switched changes on for the e2e and the owner's check (ui/Status.kt Ux):
 *  `adb shell am broadcast -f 32 -a kks.explorer.DEBUG_UX -p io.github.walkdown --es on offline-state` ("" = all off).
 *  Takes effect at the app's next start. `--el offline_after N`: offline after N s without a sync (this process).
 *  `--ei waiting N`: the status line shows N changes waiting to be sent (this process; -1 = the real count, #489).
 *  `--ez looking true|false`: the status line says it is still looking for the plant's devices (this process). */
class DebugUxReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        if (intent.hasExtra("looking")) { kks.explorer.ui.SyncWords.lookingForTest = intent.getBooleanExtra("looking", false); return }
        if (intent.hasExtra("waiting")) { kks.explorer.ui.SyncWords.waitingForTest = intent.getIntExtra("waiting", -1); return }
        if (intent.hasExtra("offline_after")) { kks.explorer.ui.SyncWords.offlineAfterForTest = intent.getLongExtra("offline_after", 0); return }
        ctx.getSharedPreferences("ux", Context.MODE_PRIVATE).edit().putString("on", intent.getStringExtra("on") ?: "").commit()
    }
}
