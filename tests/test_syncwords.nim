## #372, #487: the desktop apps' sync state words (apps/common/syncwords.nim), the same as Android's ui/Status.kt and
## the web's K.syncWords (tests/test_sync_words.py compares the sentences).
##   nim r --hints:off --path:core/src --path:apps/common tests/test_syncwords.nim
import std/unittest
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
