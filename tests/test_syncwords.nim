## #372, #487: the desktop apps' sync state words (apps/common/syncwords.nim), the same as Android's ui/Status.kt and
## the web's K.syncWords (tests/test_sync_words.py compares the sentences).
##   nim r --hints:off --path:core/src --path:apps/common tests/test_syncwords.nim
import std/[os, unittest]
import kks/json
import syncwords

proc snap(rounds: bool, roundOk = false, lastOk = -1'i64, waiting = 0'i64): JNode =
  newObj(@[("rounds", newBool(rounds)), ("last_round_ok", newBool(roundOk)),
           ("last_ok", if lastOk >= 0: newInt(lastOk) else: newNull()), ("waiting", newInt(waiting))])

suite "the sync state in the same words on every client":
  test "looking before the first round, then online or offline":
    check stateWord(snap(false), 1000) == "Looking for the plant's devices…"
    check stateWord(snap(true, roundOk = true, lastOk = 990), 1000) == "Online"
    check stateWord(snap(true, roundOk = false, lastOk = 990), 1000) == "Online"      # (a failed round, synced 10 s ago)
    check stateWord(snap(true, roundOk = false, lastOk = 1000 - OfflineAfter), 1000) == "Offline"
    check stateWord(snap(true, roundOk = false), 1000) == "Offline"                   # (never synced)
  test "the state, then the changes waiting to be sent":
    check stateLine(OfflineWord, waitingWords(3)) == "Offline · 3 changes waiting to be sent"
    check stateLine(OnlineWord, waitingWords(1)) == "Online · 1 change waiting to be sent"
    check stateLine(OfflineWord, waitingWords(1834)) == "Offline · 1,834 changes waiting to be sent"
    check stateLine(LookingWord, waitingWords(0)) == "Looking for the plant's devices…"
    check stateLine(OnlineWord, "") == "Online"
    check stateLine(LookingWord, waitingWords(3)) == "Looking for the plant's devices…"   # (no count while looking)
  test "GNOME's banner: offline always, online the count, nothing while looking":
    check bannerWords(OfflineWord, "") == "Offline"
    check bannerWords(OfflineWord, waitingWords(2)) == "Offline · 2 changes waiting to be sent"
    check bannerWords(OnlineWord, waitingWords(1)) == "Online · 1 change waiting to be sent"
    check bannerWords(OnlineWord, "") == ""
    check bannerWords(LookingWord, waitingWords(3)) == ""        # (the subtitle says it is looking)
  test "Windows' status line: the state first; still looking, not Syncing or Not synced yet as well":
    check statusHead(OnlineWord, "", false, "10:30") == ("Online · Last sync 10:30", false)
    check statusHead(OfflineWord, waitingWords(3), true, "10:30") == ("Offline · 3 changes waiting to be sent · Syncing…", true)
    check statusHead(LookingWord, waitingWords(3), true, "") == (LookingWord, false)
    check statusHead(LookingWord, "", false, "10:30") == ("Looking for the plant's devices… · Last sync 10:30", false)
    check statusHead(OnlineWord, "", false, "") == ("Online · Not synced yet", false)
  test "Windows' status line switched off: as before":
    check statusHead("", "", true, "10:30") == ("Syncing…", true)
    check statusHead("", "", false, "10:30") == ("Last sync 10:30", false)
    check statusHead("", "", false, "") == ("Not synced yet", false)
  test "switched on by the release (UxOn), with no KKS_UX":
    delEnv("KKS_UX")
    check uxOn("offline-state")
