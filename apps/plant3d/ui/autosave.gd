## Saved runs (the user, 2026-10-19; the file: ui/run_save.gd, apps/plant3d/README.md "Saved runs"): the whole run
## is saved to user:// every few seconds of real time while it changes, and at once when the app goes to the
## background, loses the focus or is closed, so that it continues after Android has killed the app. At start, a
## saved run is offered: Continue or New run. A save of another build (an update) is made again in this one from its
## inputs when the trainee continues it (ui/run_migrate.gd, issue #447); the file as saved is kept aside. A save
## that can't be continued says why and is kept aside under a name of its own (never deleted), and a new run starts.
##
## Off the frame: a periodic save copies the state on the main thread (about 0.1 ms on a laptop, so about half a
## millisecond on the Note 9: tests/bench_save.gd) and encodes and writes it on a worker thread. The save on going to
## the background is made on the main thread at once (the app may be stopped right after). While the offer is up,
## the plant waits paused behind it and nothing can be walked or worked: nothing is saved until the trainee chooses.
extends Node

const Cost = preload("res://app/script_cost.gd")   # where the scripts' time goes (a measured walk)

const RunSave = preload("res://ui/run_save.gd")
const Migrate = preload("res://ui/run_migrate.gd")
const PlantEngine = preload("res://sim/engine.gd")
const WoSim = preload("res://sim/workorders.gd")   # the work order actions (REALISM.md §2.20)
const SimClock = preload("res://ui/sim_clock.gd")
const Tracker = preload("res://ui/procedure_tracker.gd")
const W = preload("res://ui/widgets.gd")
const Pendant = preload("res://ui/pendant.gd")
const Hse = preload("res://sim/hse.gd")
const Disc = preload("res://sim/discuss.gd")    # the discussions' state (REALISM.md §6.3.1)

const INTERVAL := 5.0           # seconds of real time between saves while the run changes
static var migrate_budget_us := 20000   # a save of another build is made again in pieces of this much time a frame

static var default_path := "user://run.save"   # tests/run_tests.gd points it elsewhere

## The switch for issue #447's change (a tier-2 change, UI-UX policy 8.5): saves of another build made again, and saves
## that can't be continued kept aside, only when the project setting `walkdown/carry_saves_over` is on (on since the
## owner's OK of 2026-11-23, #474; off, the offer is plant-v0.3.0's; the switch goes in the first release after the
## OK). `switch_override` for the tests (-1: the project setting).
static var switch_override := -1
static func carries() -> bool:
	return switch_override == 1 if switch_override >= 0 else bool(ProjectSettings.get_setting("walkdown/carry_saves_over", true))

var ui                          # ui/plant_ui.gd
var path := ""
var content := ""               # the content's hash (RunSave.content_hash)
var armed := false              # saving; not before the trainee has chosen Continue or New run
var offer_panel: PanelContainer
var _offer_layer: CanvasLayer   # over everything: the plant can't be walked or worked until the trainee chooses
var last_error := ""            # why the last load was refused ("" when it was not)
var kept := ""                  # the name the offered save is (or will be) kept aside under ("" for none)
var migrating = null            # ui/run_migrate.gd while a save of another build is made again
var _read_file := ""            # the file the offered save was read from (run.save, or a .tmp beside it)
var _offer_text: Label
var _offer_title: Label
var _differences_seen := false  # the run made again's different outcomes were shown (Continue anyway then goes on)
var _offer_row: HBoxContainer
var saves := 0                  # saves written (tests)
var capture_us := 0             # the main thread's part of the last periodic save
var _t := 0.0
var _lt := 0.0
var _sig := ""
var _thread: Thread
## A save that fails (issue #473; the user's UI-UX policy S3, W3): said once on screen in plain words, then shown in the
## HUD's status line for as long as it lasts (app/hud.gd save_note), and said again when a save succeeds after it. Tried
## again by itself, less often the longer it fails (INTERVAL doubled each time, at most RETRY_MAX s).
const RETRY_MAX := 60.0
const TELL_AGAIN_MS := 5 * 60 * 1000   # a failure that comes back sooner after one was said is only shown, not said again
var failing := false            # the last save failed
var _retry := INTERVAL          # seconds until the next periodic try (INTERVAL while saves succeed)
var _told_ms := -1              # when a failure was last said on screen (-1: never)
var _told := false              # the failure now going on was said (its end is said too)
var _ok_step := -1              # the model step of the last save that succeeded (-1: none in this run yet)
var _thread_step := 0           # the model step the periodic save being written was taken at
var _run_no := 0                # counts new runs: a save written for an earlier one sets no step of this one
var _thread_run := 0


func setup(u, content_dir: String, save_path := "") -> void:
	ui = u
	path = save_path if save_path != "" else default_path
	content = RunSave.content_hash(content_dir)


## At start: offers a saved run (the plant waits, paused), or arms the saving at once when there is none.
func begin(offer := true) -> void:
	if other_window():
		# a second window (a link opened on a desktop starts one): its run is kept apart, the first one's is untouched
		path = path.get_base_dir().path_join("run-second.save")
		offer = false
		ui.toast("Walkdown Plant is open in another window: this window's run is saved apart and not offered again.", 8.0)
	_claim()
	if not offer:
		armed = true
		return
	var r := RunSave.read(path)
	if not r["ok"] and r["why"] == "missing":
		armed = true
		return
	ui.clock.set_speed(SimClock.Speed.PAUSED)
	if not carries():
		var why0: String = (check(r["payload"]) if r["ok"] else r["text"])
		_show_offer(r["payload"] if r["ok"] and why0 == "" else {}, why0)
		return
	_read_file = r.get("file", path)
	var mine := RunSave.app_version()
	if not r["ok"]:
		if r["why"] == "format" and r.get("format", 0) > RunSave.FORMAT:
			_show_kept(r["text"], "newer", "A newer version of the app can continue it.")
		else:
			_show_kept(r["text"], "older" if r["why"] == "format" else "damaged", "")
		return
	var p: Dictionary = r["payload"]
	var theirs := RunSave.version_of(p["app"])
	if p["app"] == mine and p["content"] == content:
		var why := check(p)
		if why == "":
			_show_offer(p, "")
		else:
			_show_kept(why, theirs, "")
		return
	# another build's save (an update): made again in this one from its inputs, when the trainee continues it
	if RunSave.compare_versions(theirs, RunSave.version_of(mine)) > 0:
		_show_kept("it was saved by a newer version of the app (%s)" % theirs, theirs,
				"Version %s or later can continue it." % theirs)
		return
	var why := Migrate.why_not(ui.model, p)
	if why == "":
		# the parts check() refuses after the replay, refused before its wait (an older save has no task record)
		var probe := {"clock": p["clock"], "ui": p["ui"].duplicate(), "player": p["player"]}
		if typeof(probe["ui"]) == TYPE_DICTIONARY and not probe["ui"].has("task_given"):
			probe["ui"]["task_given"] = {}
		why = parts_why(probe)
	if why != "":
		_show_kept(why, theirs, "")
		return
	kept = RunSave.kept_name(path, theirs)
	_show_offer(p, "")


## Another instance of the app saves to this path now: its pid is in path.lock, it runs, and it renewed the lock
## lately (a pid alone can be reused). Android runs one instance only: never there.
func other_window() -> bool:
	if OS.has_feature("mobile"):
		return false
	var lp := path + ".lock"
	if not FileAccess.file_exists(lp):
		return false
	var pid := FileAccess.get_file_as_string(lp).strip_edges().to_int()
	var age := Time.get_unix_time_from_system() - FileAccess.get_modified_time(lp)
	return pid > 0 and pid != OS.get_process_id() and age < 3.0 * INTERVAL and OS.is_process_running(pid)


func _claim() -> void:
	if OS.has_feature("mobile"):
		return
	var f := FileAccess.open(path + ".lock", FileAccess.WRITE)
	if f != null:
		f.store_string(str(OS.get_process_id()))


func _release() -> void:
	var lp := path + ".lock"
	if FileAccess.file_exists(lp) and FileAccess.get_file_as_string(lp).strip_edges().to_int() == OS.get_process_id():
		DirAccess.remove_absolute(ProjectSettings.globalize_path(lp))


func offering() -> bool:
	return offer_panel != null


# ------------------------------------------------------------------ what is saved

func payload() -> Dictionary:
	var e = ui.clock.engine
	var tr = ui.tracker
	var pl = ui.player
	var pid := ""
	var td := {}
	if tr != null and typeof(tr.proc.get("id")) == TYPE_STRING and ui.model.procedures.has(tr.proc["id"]):
		pid = tr.proc["id"]
		td = RunSave.capture(tr, RunSave.tracker_fields(tr))
	# the last procedure followed, kept for the debrief after it was closed (ui/plant_ui.gd run_tracker)
	var run := {}
	var rt = ui.run_tracker
	if rt != null and typeof(rt.proc.get("id")) == TYPE_STRING and ui.model.procedures.has(rt.proc["id"]):
		run = {"procedure": rt.proc["id"], "same": rt == tr,
				"tracker": {} if rt == tr else RunSave.capture(rt, RunSave.tracker_fields(rt))}
	return {
		"app": RunSave.app_version(), "content": content, "scenario": ui.clock.scenario,
		"saved_unix": int(Time.get_unix_time_from_system()),
		"engine": RunSave.capture(e, RunSave.engine_fields(e)),
		"clock": {"speed": _speed(), "ff_want": ui.clock.ff_want, "pause_on_hold": ui.clock.pause_on_hold},
		"procedure": pid, "tracker": td, "run": run,
		"ui": {"results": ui.results.duplicate(true), "pending": ui._pending.duplicate(true),
				"task_given": ui.task_given.duplicate(),
				"drive_log": ui.bus_drive.log.duplicate(true) if ui.bus_drive != null else []},
		"player": {"pos": pl.global_position, "yaw": pl.rotation.y, "pitch": pl.pivot.rotation.x,
				"fly": pl.mode == pl.Mode.FLY},
	}


## Why this payload can't be continued here, or "".
func check(p: Dictionary) -> String:
	if p["app"] != RunSave.app_version():
		return "it was saved by another version of the app (%s)" % p["app"]
	if p["content"] != content:
		return "the plant's content has changed since"
	if not ui.model.scenarios.has(p["scenario"]):
		return "its scenario is not in this plant"
	var fresh = PlantEngine.new(ui.model, p["scenario"])
	var bad := RunSave.check(fresh, RunSave.engine_fields(fresh), p["engine"])
	if bad == "":
		bad = _engine_contents(fresh, p["engine"])
	if bad != "":
		return "the plant's state does not fit this version: " + bad
	var why_parts := parts_why(p)
	if why_parts != "":
		return why_parts
	if p["procedure"] != "":
		if not ui.model.procedures.has(p["procedure"]):
			return "its procedure is not in this plant"
		var t = Tracker.new()
		bad = RunSave.check(t, RunSave.tracker_fields(t), p["tracker"])
		if bad != "":
			return "its procedure's progress does not fit this version: " + bad
		var nsteps: int = ui.model.procedures[p["procedure"]].get("steps", []).size()
		if p["tracker"]["index"] < -1 or p["tracker"]["index"] >= nsteps or not _tracker_contents(p["tracker"], p["engine"]):
			return "its procedure's progress is damaged"
	elif not p["tracker"].is_empty():
		return "its procedure's progress is damaged"
	var run: Dictionary = p["run"]
	if not run.is_empty():
		if run.size() != 3 or typeof(run.get("procedure")) != TYPE_STRING or typeof(run.get("same")) != TYPE_BOOL \
				or typeof(run.get("tracker")) != TYPE_DICTIONARY or not ui.model.procedures.has(run["procedure"]):
			return "its debrief's procedure is damaged"
		if run["same"]:
			if run["procedure"] != p["procedure"] or not run["tracker"].is_empty():
				return "its debrief's procedure is damaged"
		else:
			var t2 = Tracker.new()
			bad = RunSave.check(t2, RunSave.tracker_fields(t2), run["tracker"])
			if bad != "" or not _tracker_contents(run["tracker"], p["engine"]) \
					or run["tracker"]["index"] >= ui.model.procedures[run["procedure"]].get("steps", []).size():
				return "its debrief's procedure is damaged"
	return ""


## The clock's, the panels' and the trainee's parts of a saved run: why they don't fit, or "" (check(), and before a save
## of another build is made again: its wait is not spent on a save these refuse).
static func parts_why(p: Dictionary) -> String:
	if typeof(p.get("clock")) != TYPE_DICTIONARY or typeof(p.get("ui")) != TYPE_DICTIONARY \
			or typeof(p.get("player")) != TYPE_DICTIONARY:
		return "its panels' state is damaged"
	var c: Dictionary = p["clock"]
	if c.size() != 3 or typeof(c.get("speed")) != TYPE_INT or not c["speed"] in [0, 1, 2] \
			or typeof(c.get("ff_want")) != TYPE_FLOAT or not (c["ff_want"] >= 1.0 and c["ff_want"] <= SimClock.FF_MAX) \
			or typeof(c.get("pause_on_hold")) != TYPE_BOOL:
		return "its clock is damaged"
	var u: Dictionary = p["ui"]
	# (a save before the driver steered, §21.16, has no drive_log)
	if not (u.size() == 3 or u.size() == 4 and typeof(u.get("drive_log")) == TYPE_ARRAY) \
			or typeof(u.get("results")) != TYPE_DICTIONARY or typeof(u.get("pending")) != TYPE_ARRAY \
			or typeof(u.get("task_given")) != TYPE_DICTIONARY or not _ui_contents(u):
		return "its panels' state is damaged"
	var pl: Dictionary = p["player"]
	if pl.size() != 4 or typeof(pl.get("pos")) != TYPE_VECTOR3 or not pl["pos"].is_finite() \
			or typeof(pl.get("yaw")) != TYPE_FLOAT or not is_finite(pl["yaw"]) \
			or typeof(pl.get("pitch")) != TYPE_FLOAT or not is_finite(pl["pitch"]) or typeof(pl.get("fly")) != TYPE_BOOL:
		return "the trainee's place is damaged"
	return ""


## The hands-on engine's state (REALISM.md §2.13): the counts per place, the tools carried, the hand actions under way,
## the causes and the streams name what the content has. "" when it fits.
static func _hands_contents(fresh, d: Dictionary) -> String:
	var tools = fresh.m.tools
	if d.has("tool_n"):
		var at: Array = tools["at"] if tools != null and fresh._hw else []
		if typeof(d["tool_n"]) != TYPE_ARRAY or d["tool_n"].size() != at.size():
			return "a damaged count of tools"
		for k in at.size():
			var c = d["tool_n"][k]
			if typeof(c) != TYPE_ARRAY or c.size() != at[k].size():
				return "a damaged count of tools"
			for x in c:
				if typeof(x) != TYPE_INT or x < 0:
					return "a damaged count of tools"
	var people: Dictionary = fresh._sm.person_ix if fresh._sm != null else {}
	if d.has("carried"):
		for pid in d["carried"]:
			var have = d["carried"][pid]
			if typeof(pid) != TYPE_STRING or not people.has(pid) or typeof(have) != TYPE_ARRAY or have.is_empty() \
					or have.size() > 12:
				return "tools carried by nobody"
			for j in have.size():
				if typeof(have[j]) != TYPE_STRING or tools == null or not tools["ix"].has(have[j]) \
						or have.slice(0, j).has(have[j]):
					return "a tool carried that doesn't exist"
	if d.has("tool_n") and d.has("carried") and tools != null and fresh._hw:
		# no tool made or lost: each tool's counts and those carried add up to tools.json's
		for k in tools["at"].size():
			var n := 0
			for a in tools["at"][k]:
				n += int(a[1])
			var got := 0
			for x in d["tool_n"][k]:
				got += int(x)
			for pid in d["carried"]:
				if d["carried"][pid].has(tools["list"][k]["id"]):
					got += 1
			if got != n:
				return "tools made or lost"
	if d.has("npc_queue"):
		# the NPCs' inputs the engine indexes with (REALISM.md §2.13): a person of the staff, a slip of a hand step
		for q in d["npc_queue"]:
			if typeof(q) != TYPE_ARRAY or q.is_empty() or typeof(q[0]) != TYPE_STRING:
				return "a damaged NPC input"
			var who = null
			match q[0]:
				"slip":
					if q.size() != 4 or typeof(q[2]) != TYPE_STRING or typeof(q[3]) != TYPE_INT \
							or fresh._sm == null or not fresh._sm.tasks.has(q[2]) or q[3] < 0 \
							or q[3] >= fresh._sm.tasks[q[2]]["steps"].size() \
							or not fresh._sm.tasks[q[2]]["steps"][q[3]].has("slip"):
						return "a damaged NPC input"
					who = q[1]
				"hand":
					if q.size() != 6:
						return "a damaged NPC input"
					who = q[5]
				"tool":
					if q.size() != 4:
						return "a damaged NPC input"
					who = q[3]
				"issue", "order":
					# the stores (REALISM.md §2.23): a part of the content, an issue's whole qty and work of the model
					# or null (a "$" step of a task given without a work: the engine answers it `unknown`), an order's
					# qty whole or null (up to the part's max, worked out in step 1)
					var sr = fresh._sr
					var iss: bool = q[0] == "issue"
					if q.size() != (5 if iss else 4) or sr == null or typeof(q[1]) != TYPE_STRING \
							or not sr["ix"].has(q[1]) or not (typeof(q[2]) == TYPE_INT or (not iss and q[2] == null)) \
							or (iss and q[3] != null and (typeof(q[3]) != TYPE_STRING or not fresh.m.work_ix.has(q[3]))):
						return "a damaged NPC input"
					who = q[q.size() - 1]
				"wo":
					# a work order's action (REALISM.md §2.20): a work of the model, an action, data a list or null
					# (null: the NPC's defaults, a completion's from the work's codes)
					if q.size() != 5 or typeof(q[1]) != TYPE_STRING or not fresh.m.work_ix.has(q[1]) \
							or typeof(q[2]) != TYPE_STRING or not WoSim.AUTH.has(q[2]) \
							or (q[4] != null and typeof(q[4]) != TYPE_ARRAY) \
							or (q[4] == null and q[2] == "complete" \
								and not fresh.m.works[fresh.m.work_ix[q[1]]].has("codes")):
						return "a damaged NPC input"
					who = q[3]
				_:
					continue
			if typeof(who) != TYPE_STRING or not people.has(who):
				return "a damaged NPC input"
	if d.has("busy"):
		var nplaces: int = fresh._sm.places.size() if fresh._sm != null else 0
		for pid in d["busy"]:
			var b = d["busy"][pid]
			if typeof(pid) != TYPE_STRING or not people.has(pid) or typeof(b) != TYPE_ARRAY or not b.size() in [6, 7] \
					or typeof(b[0]) != TYPE_STRING or typeof(b[1]) != TYPE_STRING \
					or not fresh._hands.has(b[0] + "|" + b[1]) or not typeof(b[2]) in [TYPE_STRING, TYPE_NIL] \
					or (b.size() == 7) != fresh._hands[b[0] + "|" + b[1]].has("part") \
					or (b.size() == 7 and (typeof(b[6]) != TYPE_STRING or not fresh.m.work_ix.has(b[6]))) \
					or not typeof(b[3]) in [TYPE_FLOAT, TYPE_NIL] or typeof(b[4]) != TYPE_INT \
					or typeof(b[5]) != TYPE_INT or b[5] < -1 or b[5] >= nplaces \
					or (b[3] == null) == fresh._hands[b[0] + "|" + b[1]].has("input"):
				return "a hand action under way that doesn't exist"
	if d.has("cause_of"):
		for fid in d["cause_of"]:
			var ok := false
			if typeof(fid) == TYPE_STRING and fresh._fdef.has(fid):
				for c in fresh._fdef[fid].get("causes", []):
					if typeof(d["cause_of"][fid]) == TYPE_STRING and c["id"] == d["cause_of"][fid]:
						ok = true
			if not ok:
				return "a hidden cause the content doesn't have"
	if d.has("lab_q"):
		# the lab's queues (REALISM.md §2.19): one per sample node of the content, at most 8 samples of [due, value]
		var want: Dictionary = fresh.lab_q
		if typeof(d["lab_q"]) != TYPE_DICTIONARY or d["lab_q"].size() != want.size():
			return "a damaged lab queue"
		for key in want:
			var q = d["lab_q"].get(key)
			if typeof(q) != TYPE_ARRAY or q.size() > 8:
				return "a damaged lab queue"
			for it in q:
				if typeof(it) != TYPE_ARRAY or it.size() != 2 or typeof(it[0]) != TYPE_INT \
						or typeof(it[1]) != TYPE_FLOAT or not is_finite(it[1]):
					return "a damaged lab queue"
	for k in ["cause_s", "slip_s", "lab_s"]:
		if d.has(k):
			var want: Dictionary = fresh.get(k)
			if typeof(d[k]) != TYPE_DICTIONARY or d[k].size() != want.size():
				return "a damaged %s" % k
			for key in want:
				var v = d[k].get(key)
				if typeof(v) != TYPE_INT or v <= 0 or v > 0xFFFFFFFF:
					return "a damaged %s" % k
	return ""


## Work orders' state (REALISM.md §2.20): a state 0–7 per work of the content (none without workorders.json) that
## agrees with its value, a number and a record for each work order the engine has notified, records of the
## reference's layout naming their own work, the history's records, and this step's NPC dones naming works. "" when
## it fits.
static func _wo_contents(fresh, d: Dictionary) -> String:
	var works: Dictionary = fresh.wo
	if d.has("wo"):
		if typeof(d["wo"]) != TYPE_DICTIONARY or d["wo"].size() != works.size():
			return "a damaged work order"
		for wid in works:
			var st = d["wo"].get(wid)
			if typeof(st) != TYPE_INT or st < 0 or st > 7:
				return "a work order in a state that doesn't exist"
			if d.has("cur") and d["cur"][fresh._wo_slot[fresh.m.work_ix[wid]]] != float(st):
				return "a work order whose value doesn't agree"
			if st != 0 and (not d.get("wo_rec", {}).has(wid) or not d.get("wo_no", {}).has(wid)):
				return "a work order without its record"
	for k in ["wo_no", "wo_rec"]:
		if d.has(k):
			for key in d[k]:
				if typeof(key) != TYPE_STRING or not works.has(key):
					return "a damaged %s" % k
				if k == "wo_no" and typeof(d[k][key]) != TYPE_STRING:
					return "a damaged %s" % k
				if k == "wo_rec" and not _wo_record_ok(d[k][key], works, key):
					return "a damaged work order record"
				if k == "wo_rec" and d[k][key][0] != d.get("wo_no", {}).get(key, ""):
					return "a work order record whose number isn't its work's"
	if d.has("wo_history"):
		if d["wo_history"].size() > WoSim.RUN_HISTORY:
			return "a work order history over its limit"
		for r in d["wo_history"]:
			if not _wo_record_ok(r, works, null):
				return "a damaged work order history"
	# the number counter: never below a number already given (a later order would take it again)
	var top := 0
	for r in d.get("wo_no", {}).values() + d.get("wo_history", []).map(func(x): return x[0]):
		if typeof(r) == TYPE_STRING and r.begins_with("WO-") and r.substr(3).is_valid_int():
			top = maxi(top, r.substr(3).to_int())
	if d.get("wo_count", 0) < top:
		return "a damaged work order count"
	if d.has("wo_npc_done"):
		for x in d["wo_npc_done"]:
			if typeof(x) != TYPE_ARRAY or x.size() != 2 or typeof(x[0]) != TYPE_STRING or not works.has(x[0]) \
					or (x[1] != null and typeof(x[1]) != TYPE_STRING):
				return "a damaged work order write-up"
	return ""


## The stores' state (REALISM.md §2.23): the shelf and on order, one whole count per part of the content (none
## without stores.json) that agrees with its values; the pending orders, of parts of the content, a whole qty, a
## person of the staff or null, numbers the counter has given, at most 8 a part, adding up to each part's on order;
## each work's issued parts, works and parts of the content with counts of at least one. "" when it fits.
static func _stores_contents(fresh, d: Dictionary) -> String:
	var sr = fresh._sr
	var np: int = sr["parts"].size() if sr != null else 0
	for k in ["sr_stock", "sr_due"]:
		if d.has(k):
			if typeof(d[k]) != TYPE_ARRAY or d[k].size() != np:
				return "a damaged stock of parts"
			for i in np:
				var x = d[k][i]
				if typeof(x) != TYPE_INT or x < 0 or x > 99999999:
					return "a damaged stock of parts"
				if d.has("cur") and d["cur"][fresh._sr_slot[2 * i + (0 if k == "sr_stock" else 1)]] != float(x):
					return "a stock of parts whose value doesn't agree"
	var po = d.get("sr_po", 0)
	if typeof(po) != TYPE_INT or po < 0 or po > 99999999:     # (no cap in the engines: PO-10000 follows PO-9999)
		return "a damaged purchase order count"
	if d.has("sr_orders"):
		if typeof(d["sr_orders"]) != TYPE_ARRAY:
			return "a damaged purchase order"
		var people: Dictionary = fresh._sm.person_ix if fresh._sm != null else {}
		var due := {}
		var seen := {}
		var per := {}
		for o in d["sr_orders"]:
			if typeof(o) != TYPE_ARRAY or o.size() != 6 or sr == null or typeof(o[0]) != TYPE_STRING \
					or typeof(o[1]) != TYPE_STRING or not sr["ix"].has(o[1]) or typeof(o[2]) != TYPE_INT or o[2] < 1 \
					or not (o[3] == null or (typeof(o[3]) == TYPE_STRING and people.has(o[3]))) \
					or typeof(o[4]) != TYPE_INT or typeof(o[5]) != TYPE_INT or o[5] <= o[4] \
					or not o[0].begins_with("PO-") or not o[0].substr(3).is_valid_int() or seen.has(o[0]) \
					or o[0].substr(3).to_int() < 1 or o[0].substr(3).to_int() > po:
				return "a damaged purchase order"
			seen[o[0]] = true
			due[o[1]] = due.get(o[1], 0) + o[2]
			per[o[1]] = per.get(o[1], 0) + 1
			if per[o[1]] > 8:
				return "a damaged purchase order"
		if d.has("sr_due"):
			for i in np:
				if d["sr_due"][i] != due.get(sr["parts"][i]["id"], 0):
					return "purchase orders that don't agree with the parts on order"
	if d.has("sr_issued"):
		if typeof(d["sr_issued"]) != TYPE_DICTIONARY:
			return "damaged parts issued"
		for w in d["sr_issued"]:
			var held = d["sr_issued"][w]
			if typeof(w) != TYPE_STRING or not fresh.m.work_ix.has(w) or typeof(held) != TYPE_DICTIONARY \
					or held.is_empty() or sr == null:
				return "damaged parts issued"
			for part in held:
				if typeof(part) != TYPE_STRING or not sr["ix"].has(part) or typeof(held[part]) != TYPE_INT \
						or held[part] < 1:
					return "damaged parts issued"
	return ""


## A work order's record: [number, 6 clocks, notifier, mode, priority 0–4, day, completer, [mode, cause, action],
## comment, its work] (sim/workorders.gd), its work `work` when given.
static func _wo_record_ok(r, works: Dictionary, work) -> bool:
	if typeof(r) != TYPE_ARRAY or r.size() != 10 or typeof(r[0]) != TYPE_STRING or typeof(r[1]) != TYPE_ARRAY \
			or r[1].size() != 6 or typeof(r[4]) != TYPE_INT or r[4] < 0 or r[4] > 4 or typeof(r[5]) != TYPE_INT \
			or typeof(r[7]) != TYPE_ARRAY or r[7].size() != 3 or typeof(r[8]) != TYPE_STRING \
			or typeof(r[9]) != TYPE_STRING or not works.has(r[9]) or (work != null and r[9] != work):
		return false
	for c in r[1]:
		if typeof(c) != TYPE_INT:
			return false
	for x in [r[2], r[3], r[6]] + r[7]:
		if x != null and typeof(x) != TYPE_STRING:
			return false
	return true


## What the app indexes with inside the engine's state (the generic check sees only fields, types and lengths): a
## file whose hash matches but whose contents were changed must not break the session. "" when it fits.
## Personal audio's state (REALISM.md §8.5): one entry a person as the fresh engine has (none without staff.json's
## `audio`: its streams), the music's volume 0–100, the phone carried, left or held, the clock a held one comes back
## (-1 none), the locker holding a phone left (a locker place while it is left, else -1), the noticing streams never
## 0 (they would never move again), and each person's observers by Vector2i(reaction, act kind 3 or 4) with the step
## each notices.
## JSAs and the talks' attendance (REALISM.md §8.6): works with a job kind, hazards and controls of hse.json without
## repeats, attendees who are people of the staff, in order. "" when it fits.
static func _hse_contents(fresh, d: Dictionary) -> String:
	var lib = fresh.m.hse
	if d.has("jsa_of"):
		for wid in d["jsa_of"]:
			var j = d["jsa_of"][wid]
			if lib == null or typeof(wid) != TYPE_STRING or not fresh.m.work_ix.has(wid) \
					or not fresh.m.works[fresh.m.work_ix[wid]].has("jsa") or typeof(j) != TYPE_ARRAY or j.size() != 3 \
					or not Hse._ids(j[0], lib["hazard_ix"], 1, Hse.JSA_HAZARDS) \
					or not Hse._ids(j[1], lib["control_ix"], 0, Hse.JSA_CONTROLS) \
					or not (typeof(j[2]) == TYPE_NIL or typeof(j[2]) == TYPE_STRING and fresh._sm != null and fresh._sm.person_ix.has(j[2])):
				return "a JSA the content doesn't have"
	if d.has("talked"):
		var n: int = fresh._sm.people.size() if fresh._sm != null else 0
		for wid in d["talked"]:
			var a = d["talked"][wid]
			if lib == null or typeof(wid) != TYPE_STRING or not fresh.m.work_ix.has(wid) \
					or not fresh.m.works[fresh.m.work_ix[wid]].has("jsa") or typeof(a) != TYPE_ARRAY or a.is_empty():
				return "a toolbox talk's attendance the content doesn't have"
			var last := -1
			for i in a:
				if typeof(i) != TYPE_INT or i <= last or i >= n:
					return "a toolbox talk's attendance the content doesn't have"
				last = i
	return ""


static func _audio_contents(fresh, d: Dictionary) -> String:
	for k in ["sp_music", "sp_phone", "sp_told", "sp_held_to", "sp_locker", "sp_aud", "sp_watch"]:
		if d.has(k) and d[k].size() != fresh.get(k).size():
			return "a damaged %s" % k
	for v in d.get("sp_music", []):
		if v < 0 or v > 100:
			return "music at a volume that doesn't exist"
	for v in d.get("sp_phone", []):
		if v < 0 or v > 2:
			return "a phone in a state that doesn't exist"
	for v in d.get("sp_told", []):
		if v < 0 or v > 3:
			return "a damaged sp_told"
	# (a phone left has its locker, any other none: staff.gd t_phone)
	var lk: Array = Array(d.get("sp_locker", []))
	var ph: Array = Array(d.get("sp_phone", []))
	for i in lk.size():
		var v = lk[i]
		if typeof(v) != TYPE_INT:
			return "a phone in a locker that doesn't exist"
		if i < ph.size() and ph[i] == 0:
			if fresh._sm == null or v < 0 or v >= fresh._sm.places.size() or fresh._sm.kind[v] != "locker":
				return "a phone in a locker that doesn't exist"
		elif v != -1:
			return "a phone in a locker that doesn't exist"
	for v in d.get("sp_held_to", []):
		if typeof(v) != TYPE_INT or v < -1:
			return "a phone held to a clock before the run"
	for v in d.get("sp_aud", []):
		if v == 0:
			return "a noticing stream at 0 (it would never move again)"
	for w in d.get("sp_watch", []):
		if typeof(w) != TYPE_DICTIONARY:
			return "a damaged sp_watch"
		for key in w:
			if typeof(key) != TYPE_VECTOR2I or key.x < 0 or key.y < 3 or key.y > 4 or typeof(w[key]) != TYPE_DICTIONARY:
				return "a damaged sp_watch"
			for qi in w[key]:
				if typeof(qi) != TYPE_INT or qi < 0 or qi >= d["sp_watch"].size() or typeof(w[key][qi]) != TYPE_INT:
					return "a damaged sp_watch"
	return ""


static func _engine_contents(fresh, d: Dictionary) -> String:
	if d.get("step_no", 0) < 0:
		return "a negative step"
	if fresh._wx != null and d.has("wx_kind") and (d["wx_kind"] < 0 or d["wx_kind"] >= fresh._wx["kinds"].size()):
		return "weather of a kind the content doesn't have"
	if fresh._wx != null and d.get("wx_s", 1) == 0:
		return "a weather stream at 0 (it would never move again)"
	if d.has("mstate"):
		for mi in d["mstate"].size():
			if d["mstate"][mi] < 0 or d["mstate"][mi] >= fresh._mc[mi][2].size():
				return "a machine in a state it doesn't have"
	if d.has("astate"):
		for s in d["astate"]:
			if not s in ["normal", "active_unack", "active_ack", "cleared_unack"]:
				return "an alarm in a state that doesn't exist"
	if d.has("shelved"):
		for x in d["shelved"]:
			if x < -1:
				return "a shelf that ends before it began"
	for k in ["first_out", "faults_done", "faults_fixed"]:
		if d.has(k):
			for key in d[k]:
				if typeof(key) != TYPE_STRING or (k == "first_out" and typeof(d[k][key]) != TYPE_STRING):
					return "a damaged %s" % k
	if d.has("queue"):
		# every input kind's lengths (PLANT3D.md §12, §17.6, §17.13): a version 2 op names where and who, a repair
		# under a permit its work and person, a removal by authority may name whose lock; the staff's inputs too
		var sizes := {"op": [5, 7], "ack": [2], "shelve": [3], "unshelve": [2], "fault": [2, 3], "repair": [2, 4],
				"permit": [4], "lock": [4], "unlock": [4], "remove_lock": [5, 6], "role": [2], "release": [1],
				"task_ack": [1], "arrive": [2], "leave": [2], "read": [3, 4], "say": [3], "pick": [2], "call": [4],
				"jump": [2, 3], "ppe": [3], "zone": [3], "stop": [2], "board": [3], "alight": [3],
				"get_on": [2], "drive": [3, 4], "weather": [2], "tool": [4], "hand": [6], "audio": [2], "phone": [2],
				"jsa": [5], "talk": [4], "wo": [5], "discuss": [4], "issue": [5], "order": [4]}
		for q0 in d["queue"]:
			var q = q0
			# a session run's inputs end with their slot (§17.13): looked at without it
			if d.get("st_session", false) == true and typeof(q) == TYPE_ARRAY and q.size() > 1:
				if typeof(q[-1]) != TYPE_INT or q[-1] < 0 or q[-1] >= fresh.st_players.size():
					return "a damaged input"
				q = q.slice(0, -1)
			# a repair is the trainer's [repair, fault] or the trainee's under a permit [repair, fault, work, person]
			if typeof(q) != TYPE_ARRAY or q.is_empty() or typeof(q[0]) != TYPE_STRING:
				return "a damaged input"
			if not sizes.has(q[0]) or not q.size() in sizes[q[0]] \
					or (q[0] in ["fault", "repair", "weather"] and typeof(q[1]) != TYPE_STRING) \
					or (q[0] == "repair" and q.size() == 4 and typeof(q[2]) != TYPE_STRING):
				return "a damaged input"
	# the players (PLANT3D §17.13): each slot's person (each played by one slot at most) and the place it last left
	var npeople: int = fresh._sm.people.size() if fresh._sm != null else 0
	if d.has("st_players"):
		var seen := {}
		for pi in d["st_players"]:
			if pi < -1 or pi >= npeople or (pi != -1 and seen.has(pi)):
				return "a player of a person who isn't there"
			seen[pi] = true
	if d.has("st_t_from"):
		for pl in d["st_t_from"]:
			if pl < -1 or pl >= (fresh._sm.places.size() if fresh._sm != null else 0):
				return "a player's place that doesn't exist"
	if d.has("st_acks"):
		for c in d["st_acks"]:
			if c < 0:
				return "a damaged count of new tasks"
	# the players' actions kept for a later step (PLANT3D §17.8): records the staff step indexes blindly
	if d.has("st_kept"):
		for kept in d["st_kept"]:
			if typeof(kept) != TYPE_ARRAY:
				return "a damaged record of the trainee's actions"
			for r in kept:
				if typeof(r) != TYPE_ARRAY or r.size() < 3 or typeof(r[0]) != TYPE_STRING \
						or (r.size() < 4 and r[0] != "order") or not r[0] in ["op", "permit", "lock", "unlock", "hand", "wo", "issue", "order"] \
						or (r[0] == "issue" and (r.size() != 4 or typeof(r[2]) != TYPE_STRING \
						or typeof(r[3]) != TYPE_STRING)) \
						or (r[0] == "order" and (r.size() != 3 or typeof(r[2]) != TYPE_STRING)) \
						or (r[0] == "wo" and (r.size() != 5 or typeof(r[2]) != TYPE_STRING \
						or typeof(r[3]) != TYPE_STRING or (r[4] != null and typeof(r[4]) != TYPE_STRING))) \
						or (r[0] == "op" and (r.size() != 6 or typeof(r[2]) != TYPE_STRING \
						or typeof(r[3]) != TYPE_STRING or typeof(r[4]) != TYPE_STRING)) \
						or (r[0] == "permit" and (r.size() != 5 or typeof(r[2]) != TYPE_STRING \
						or typeof(r[3]) != TYPE_STRING)) \
						or (r[0] in ["lock", "unlock"] and (r.size() != 4 or typeof(r[3]) != TYPE_INT)) \
						or (r[0] == "hand" and (r.size() != 4 or typeof(r[2]) != TYPE_STRING \
						or typeof(r[3]) != TYPE_STRING)):
					return "a damaged record of the trainee's actions"
	var aw := _audio_contents(fresh, d)
	if aw != "":
		return aw
	var hw := _hands_contents(fresh, d)
	if hw != "":
		return hw
	var sw := _hse_contents(fresh, d)
	if sw != "":
		return sw
	var wow := _wo_contents(fresh, d)
	if wow != "":
		return wow
	var srw := _stores_contents(fresh, d)
	if srw != "":
		return srw
	if d.has("dsc"):                    # the discussions (REALISM.md §6.3.1): one per discussion of the content
		var dw: String = Disc.contents(fresh._sm, d["dsc"])
		if dw != "":
			return dw
	# permits and isolations (PLANT3D §15): states, holders and locks the engine indexes with, and that agree
	if d.has("pstate"):
		for s in d["pstate"]:
			if s < 0 or s > 10:
				return "a permit in a state that doesn't exist"
	if d.has("holder"):
		for h in d["holder"]:
			if h < -1 or h >= fresh._wk.size():
				return "an isolation held by a work that doesn't exist"
	if d.has("lockbits"):
		var want := {}
		for k in fresh._iso.size():
			for pi in fresh._iso[k][1].size():
				var b: int = d["lockbits"][fresh._iso[k][4] + pi]
				if b != 0 and b != 1:
					return "a damaged lock"
				if b == 1:
					want[fresh._iso[k][1][pi][0]] = want.get(fresh._iso[k][1][pi][0], 0) + 1
		if d.has("code_locks") and d["code_locks"] != want:
			return "locks that don't agree"
		# a locked point belongs to a held isolation, and the values conditions read agree with the locks (§15.1)
		for k in fresh._iso.size():
			var c := 0
			for pi in fresh._iso[k][1].size():
				c += int(d["lockbits"][fresh._iso[k][4] + pi])
			if c > 0 and d.has("holder") and d["holder"][k] == -1:
				return "locks that no permit holds"
			if d.has("cur") and (d["cur"][fresh._iso[k][2]] != float(c)
					or d["cur"][fresh._iso[k][3]] != (1.0 if c == fresh._iso[k][1].size() else 0.0)):
				return "locks that don't agree"
	if d.has("pstate") and d.has("cur"):
		for wi in fresh._wk.size():
			if d["cur"][fresh._wk[wi][2]] != float(d["pstate"][wi]):
				return "a permit whose value doesn't agree"
	for k in ["ptw", "acceptor", "lockers"]:
		if d.has(k):
			for key in d[k]:
				if (k != "lockers" and typeof(key) != TYPE_STRING) or (k == "lockers" and typeof(key) != TYPE_VECTOR2I) \
						or (k == "ptw" and typeof(d[k][key]) != TYPE_STRING):
					return "a damaged %s" % k
	# each locked point's locks: one or more people (or null in free mode), and a locker for every locked point
	if d.has("lockers"):
		for key in d["lockers"]:
			var held = d["lockers"][key]
			if typeof(held) != TYPE_ARRAY or held.is_empty() or key.x < 0 or key.x >= fresh._iso.size() \
					or key.y < 0 or key.y >= fresh._iso[key.x][1].size():
				return "a damaged lockers"
			for j in held.size():
				var y = held[j]
				if y != null and typeof(y) != TYPE_STRING:
					return "a damaged lockers"
				for j2 in j:
					if typeof(held[j2]) == typeof(y) and held[j2] == y:
						return "a damaged lockers"     # one person's lock twice on a point
			if d.has("lockbits") and d["lockbits"][fresh._iso[key.x][4] + key.y] != 1:
				return "locks that don't agree"
		if d.has("lockbits"):
			var n := 0
			for b in d["lockbits"]:
				n += int(b)
			if n != d["lockers"].size():
				return "locks that don't agree"
	# a handover step's state (PLANT3D §17.9): the point chosen, those tried, the wait's start
	if d.has("sp_cur") and d.has("lockbits"):
		for c in d["sp_cur"]:
			if typeof(c) != TYPE_DICTIONARY or typeof(c.get("st")) != TYPE_DICTIONARY:
				continue
			var x: Dictionary = c["st"]
			var pts := []
			if x.has("pt"):
				pts.append(x["pt"])
			if x.has("tried"):
				if typeof(x["tried"]) != TYPE_ARRAY:
					return "a damaged handover"
				pts.append_array(x["tried"])
			for v in pts:
				if typeof(v) != TYPE_VECTOR2I or v.x < 0 or v.x >= fresh._iso.size() or v.y < 0 \
						or v.y >= fresh._iso[v.x][1].size():
					return "a damaged handover"
			if x.has("since") and typeof(x["since"]) != TYPE_INT:
				return "a damaged handover"
	# offers kept for the next shift (PLANT3D §17.10): what react() indexes with
	if d.has("st_pending"):
		var sm = fresh._sm
		for pd in d["st_pending"]:
			if typeof(pd) == TYPE_ARRAY and pd.size() == 9 and pd[7] == null:
				if not _value_offer_ok(fresh, pd):
					return "a damaged offer kept for the next shift"
				continue
			if typeof(pd) != TYPE_ARRAY or pd.size() != 9 or typeof(pd[0]) != TYPE_STRING \
					or (pd[1] != null and typeof(pd[1]) != TYPE_STRING) or typeof(pd[2]) != TYPE_ARRAY \
					or typeof(pd[3]) != TYPE_STRING or typeof(pd[4]) != TYPE_INT or typeof(pd[7]) != TYPE_STRING \
					or typeof(pd[8]) != TYPE_INT or not fresh.m.work_ix.has(pd[7]) \
					or sm == null or not sm.tasks.has(pd[3]):
				return "a damaged offer kept for the next shift"
			for ro in pd[2]:
				if typeof(ro) != TYPE_STRING:
					return "a damaged offer kept for the next shift"
	if d.get("ptw_count", 0) < 0:
		return "a damaged permit count"
	for k in ["inputs", "events"]:
		if d.has(k):
			for x in d[k]:
				if typeof(x) != TYPE_ARRAY or x.size() < 2 or typeof(x[0]) != TYPE_INT or typeof(x[1]) != TYPE_STRING:
					return "a damaged %s" % k
	return ""


## A reaction on a value's offer kept after its job was abandoned (PLANT3D §17.12, staff.gd value_again): [key, key,
## roles, task, priority, work or null, code or null, null, the value's name], the key "<reaction>|value|<name>" of
## a reaction on that value. What react() and value_busy() read of it.
static func _value_offer_ok(fresh, pd: Array) -> bool:
	var sm = fresh._sm
	if sm == null or typeof(pd[0]) != TYPE_STRING or typeof(pd[1]) != TYPE_STRING or pd[1] != pd[0] \
			or typeof(pd[2]) != TYPE_ARRAY or typeof(pd[3]) != TYPE_STRING or not sm.tasks.has(pd[3]) \
			or typeof(pd[4]) != TYPE_INT or typeof(pd[8]) != TYPE_STRING or not fresh.ix.has(pd[8]) \
			or (pd[5] != null and (typeof(pd[5]) != TYPE_STRING or not fresh.m.work_ix.has(pd[5]))) \
			or (pd[6] != null and typeof(pd[6]) != TYPE_STRING):
		return false
	for ro in pd[2]:
		if typeof(ro) != TYPE_STRING:
			return false
	var parts: PackedStringArray = String(pd[0]).split("|", true, 2)
	if parts.size() != 3 or parts[1] != "value" or parts[2] != pd[8] or not parts[0].is_valid_int():
		return false
	var ri := parts[0].to_int()
	return ri >= 0 and ri < sm.reactions.size() and sm.reactions[ri]["on"].get("value") == pd[8]


static func _tracker_contents(t: Dictionary, e: Dictionary) -> bool:
	var nev: int = e.get("events", []).size()
	var nin: int = e.get("inputs", []).size()
	if t.get("_seen", 0) < 0 or t.get("_seen", 0) > nev or t.get("_in_seen", 0) < 0 or t.get("_in_seen", 0) > nin \
			or t.get("_begin_inputs", 0) < 0 or t.get("_begin_inputs", 0) > nin:
		return false
	for x in t.get("log", []):
		if typeof(x) != TYPE_ARRAY or x.size() != 2 or typeof(x[0]) != TYPE_STRING or typeof(x[1]) != TYPE_INT:
			return false
	for x in t.get("deviations", []):
		# [model step, text, its op event or -1, the step it was made in, the step it belongs to] (the tracker's)
		if typeof(x) != TYPE_ARRAY or x.size() != 5 or typeof(x[0]) != TYPE_INT or typeof(x[1]) != TYPE_STRING:
			return false
		for k in [2, 3, 4]:
			if typeof(x[k]) != TYPE_INT or x[k] < -1:
				return false
		if x[2] >= nev:
			return false
	for key in t.get("did", {}):
		if typeof(key) != TYPE_STRING:
			return false
	return true


static func _ui_contents(u: Dictionary) -> bool:
	for key in u["results"]:
		var r = u["results"][key]
		if typeof(key) != TYPE_STRING or typeof(r) != TYPE_DICTIONARY or typeof(r.get("state")) != TYPE_STRING \
				or typeof(r.get("text")) != TYPE_STRING:
			return false
	for x in u["pending"]:
		if typeof(x) != TYPE_ARRAY or x.size() != 3 or typeof(x[0]) != TYPE_STRING or typeof(x[1]) != TYPE_DICTIONARY \
				or typeof(x[1].get("kks")) != TYPE_STRING or typeof(x[1].get("do")) != TYPE_STRING or typeof(x[2]) != TYPE_INT:
			return false
	for key in u["task_given"]:         # "step|task" -> the step it was given (the debrief's role tab)
		if typeof(key) != TYPE_STRING or typeof(u["task_given"][key]) != TYPE_INT:
			return false
	for r in u.get("drive_log", []):    # each bus run the trainee drove (app/bus_drive.gd log)
		if typeof(r) != TYPE_DICTIONARY or r.size() != 5 or typeof(r.get("vehicle")) != TYPE_STRING \
				or typeof(r.get("dep")) != TYPE_INT or typeof(r.get("stops")) != TYPE_ARRAY \
				or typeof(r.get("off_route_s")) != TYPE_FLOAT or not is_finite(r["off_route_s"]) \
				or typeof(r.get("near_misses")) != TYPE_INT:
			return false
		for x in r["stops"]:
			if typeof(x) != TYPE_ARRAY or x.size() != 3 or typeof(x[0]) != TYPE_STRING \
					or not x[1] in ["arrive", "passed", "stand"] or not typeof(x[2]) in [TYPE_NIL, TYPE_INT]:
				return false
	return true


## Puts the run back (a payload check() passed): the plant, its clock, the procedure and its progress, the panels'
## record of operations and alarms, and the trainee where they stood, looking where they looked.
func restore(p: Dictionary) -> void:
	ui.restart(p["scenario"], true)
	var e = ui.clock.engine
	RunSave.apply(e, p["engine"])
	_ok_step = e.step_no            # the file it came from holds the run this far (a failed save after it loses less)
	_run_no += 1
	ui.sounds.reset_edges()
	ui.alarms.on_events(e.events, 0)
	ui._ev_seen = e.events.size()
	ui._jumps = e.J                 # a jump made before the save is not one to follow again
	ui.results = p["ui"]["results"]
	ui._pending = p["ui"]["pending"]
	ui.task_given = p["ui"]["task_given"]
	if ui.bus_drive != null:
		ui.bus_drive.log = p["ui"].get("drive_log", [])
	ui.permits.waiting_from(e)
	if p["procedure"] != "":
		ui.start_procedure(p["procedure"], null, false)
		RunSave.apply(ui.tracker, p["tracker"])
		ui.procedure.on_step_changed()
		var at: Array = ui.tracker.current().get("at", [])
		if not at.is_empty() and ui.index.has(at[0]):
			ui.show_me(at[0])
		else:
			ui.pointer.clear()
	var run: Dictionary = p["run"]
	if run.is_empty():
		ui.run_tracker = null
	elif run["same"]:
		ui.run_tracker = ui.tracker
	else:
		var rt = Tracker.new()
		rt.proc = ui.model.procedures[run["procedure"]]
		rt.steps = rt.proc.get("steps", [])
		RunSave.apply(rt, run["tracker"])
		ui.run_tracker = rt
	Pendant.stop_all(ui)            # no hold-to-run button is held now (PLANT3D §20.5): saved running, it stops
	var c: Dictionary = p["clock"]
	ui.clock.ff_want = c["ff_want"]
	ui.clock.pause_on_hold = c["pause_on_hold"]
	ui.clock.set_speed(c["speed"])
	if ui.lifts != null:
		ui.lifts.snap()             # the cabs where the run has them, before the walker is put down (one may be in one)
	if ui.vehicles != null:
		ui.vehicles.snap()          # the buses likewise (PLANT3D §21.13)
	var pl = ui.player
	var pd: Dictionary = p["player"]
	if ui._flight:
		ui._flight.kill()
	if ui.main.map.active:
		ui.main.toggle_map()
	pl.scripted = false
	pl.set_mode(pl.Mode.FLY)
	pl.global_position = pd["pos"]
	pl.halt()
	pl.set_heading(pd["yaw"], pd["pitch"])
	if not pd["fly"]:
		pl.set_mode(pl.Mode.WALK)
	_sig = _signature()


# ------------------------------------------------------------------ the offer at start

func _show_offer(p: Dictionary, why: String) -> void:
	offer_panel = PanelContainer.new()
	offer_panel.name = "continue"
	offer_panel.mouse_filter = Control.MOUSE_FILTER_STOP
	var v := VBoxContainer.new()
	offer_panel.add_child(v)
	var row := HBoxContainer.new()
	_offer_row = row
	if why == "":
		_offer_title = W.label("Continue the saved run?", 26)
		v.add_child(_offer_title)
		var sc: Dictionary = ui.model.scenarios[p["scenario"]]
		var lines := ["%s, at %s of plant time." % [sc.get("title", p["scenario"]), W.model_time(p["engine"]["step_no"])]]
		if p["procedure"] != "":
			var pr: Dictionary = ui.model.procedures[p["procedure"]]
			var i: int = p["tracker"]["index"]
			lines.append("%s: %s." % [pr.get("title", p["procedure"]),
					("step %d of %d" % [i + 1, pr["steps"].size()]) if i >= 0 else "finished"])
		var used := 0              # instructor mode is open to anyone, and visible (PLANT3D §15.5)
		for ev in p["engine"].get("events", []):
			if ev[1] == "instructor":
				used += 1
		if used > 0:
			lines.append("This run used instructor mode (%d instructor action%s)." % [used, "" if used == 1 else "s"])
		lines.append("Saved %s." % Time.get_datetime_string_from_unix_time(p["saved_unix"] + _tz_offset(), true))
		if kept != "":
			var n: int = p["engine"]["inputs"].size()
			lines.append("It was saved by version %s." % RunSave.version_of(p["app"]))
			lines.append(("Continue makes your run again in this version: your %d action%s at the same plant times "
					+ "(where the plant has changed, it may come out a little differently). The file as saved is kept "
					+ "as %s.") % [n, "" if n == 1 else "s", kept])
			lines.append("New run starts afresh; the saved run is kept as that file too.")
		elif carries():
			lines.append("New run starts afresh and puts this run aside: it is kept as a backup until the next new run.")
		_offer_text = W.label("\n".join(lines), 20, W.DIM)
		v.add_child(_offer_text)
		v.add_child(row)
		var go := W.button("Continue", func(): _choose(p), 200)
		row.add_child(go)
		row.add_child(W.button("New run", func(): _choose({}), 200))
		if ui.wants_focus():
			go.grab_focus.call_deferred()
	else:
		last_error = why
		_offer_title = W.label("The saved run can't be continued", 26)
		v.add_child(_offer_title)
		_offer_text = W.label(why if carries() else "Because %s. A new run starts; the saved one will be replaced." % why,
				20, W.DIM)
		v.add_child(_offer_text)
		v.add_child(row)
		var nb := W.button("New run", func(): _choose({}), 200)
		row.add_child(nb)
		if ui.wants_focus():
			nb.grab_focus.call_deferred()
	_offer_layer = CanvasLayer.new()
	_offer_layer.layer = 10
	add_child(_offer_layer)
	var block := ColorRect.new()
	block.color = Color(0, 0, 0, 0.45)
	block.set_anchors_preset(Control.PRESET_FULL_RECT)
	block.mouse_filter = Control.MOUSE_FILTER_STOP
	block.theme = ui.root.theme
	_offer_layer.add_child(block)
	block.add_child(offer_panel)
	ui.player.scripted = true           # no walking or looking, and the app's keys wait (app/main.gd, ui/plant_ui.gd)
	ui.player.drive = Vector2.ZERO
	_place_offer()
	ui.root.get_viewport().size_changed.connect(_place_offer)
	if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


## The offer for a save that can't be continued here: why, the name it will be kept under, what the trainee can do.
## Nothing is moved until the trainee chooses New run (a join link withdrawing the offer leaves the save as it is).
func _show_kept(why: String, label: String, can: String) -> void:
	kept = RunSave.kept_name(path, label)
	_show_offer({}, ("Because %s. It is kept on this device as %s; nothing of it is lost. %sChoose New run to start afresh.")
			% [why, kept, (can + " ") if can != "" else ""])
	last_error = why


func _place_offer() -> void:
	if offer_panel == null or not offer_panel.is_inside_tree():
		return
	var vs: Vector2 = ui.root.get_viewport_rect().size
	var w := minf(640.0 * W.scale, vs.x - 32.0)
	offer_panel.size = Vector2(w, 0)
	# at 30 % of the height, higher when its words would take it past the bottom (a large UI size): its buttons on screen
	var h := offer_panel.get_combined_minimum_size().y
	offer_panel.position = Vector2((vs.x - w) * 0.5, maxf(16.0, minf(vs.y * 0.3, vs.y - h - 16.0)))


static func _tz_offset() -> int:
	return int(Time.get_time_zone_from_system().get("bias", 0)) * 60


## A join link at a cold start (docs/plant3d/MULTIPLAYER.md §1.2): the offer goes without a choice; the saved run stays
## as it is, offered at the next solo start, and nothing is saved over it (not armed).
func withdraw_offer() -> void:
	if offer_panel == null:
		return
	migrating = null
	kept = ""
	ui.root.get_viewport().size_changed.disconnect(_place_offer)
	_offer_layer.queue_free()
	_offer_layer = null
	offer_panel = null
	ui.player.scripted = false


## made: p is a run made again in this version (ui/run_migrate.gd), put back as it is.
func _choose(p: Dictionary, made := false) -> void:
	if not p.is_empty() and kept != "" and not made:
		_begin_migration(p)                     # another build's save: made again first, the offer shows how far
		return
	migrating = null
	var kept_aside := false
	if p.is_empty() and kept != "":
		# a save this version doesn't continue: kept aside under its own name before anything replaces it
		if RunSave.keep_aside(path, _read_file, kept) != OK:
			_aside_failed()
			return
		kept_aside = true
	if offer_panel != null:
		ui.root.get_viewport().size_changed.disconnect(_place_offer)
		_offer_layer.queue_free()
		_offer_layer = null
		offer_panel = null
		ui.player.scripted = false
	if p.is_empty():
		if not kept_aside:
			RunSave.keep_previous(path)         # the run given up stays as run.save.prev until the next one
		ui.restart(ui.clock.scenario, true)     # afresh (the plant waited at step 0: this is the same start)
		ui.clock.set_speed(SimClock.Speed.NORMAL)
	else:
		restore(p)
		if kept != "":
			ui.toast("The run continues in this version. The file as it was saved is kept as %s." % kept, 8.0)
		else:
			ui.toast("The run continues where it was saved.")
	kept = ""
	armed = true
	save_now()


## The save could not be copied aside (storage full or not writable): nothing was replaced, and the offer says so. The
## trainee can free space and start the app again, or replace it, as New run always did before (it stays as
## run.save.prev until the next new run).
## q: the run made again in this version (Continue was chosen): then the choice is to continue without the copy.
func _aside_failed(q := {}) -> void:
	migrating = null
	_offer_title.text = "The saved run could not be kept aside"
	_offer_text.text = ("Nothing was replaced. This device's storage may be full or not writable: free some space and "
			+ "start the app again to keep the file as saved, or choose %s (the file as saved is then kept as a "
			+ "backup only until the next new run).") % ("Continue anyway to go on with the run made again in this version"
			if not q.is_empty() else "Replace it to start a new run in its place")
	last_error = "the saved run could not be kept aside"
	for c in _offer_row.get_children():
		_offer_row.remove_child(c)
		c.queue_free()
	var rb := W.button("Continue anyway" if not q.is_empty() else "Replace it", func():
		kept = ""
		if not q.is_empty():
			RunSave.keep_previous(path)
		_choose(q), 200)
	_offer_row.add_child(rb)
	rb.grab_focus()


## Continue on another build's save: the run is made again (ui/run_migrate.gd) a piece per frame while the offer says
## how far it is; New run stays possible meanwhile. Done, the made-again run is checked as any save is and put back,
## the file as saved kept aside first; a run that can't be made again is said so and kept aside.
func _begin_migration(p: Dictionary) -> void:
	migrating = Migrate.new(ui.model, p)
	_differences_seen = false
	var had_focus := false
	for c in _offer_row.get_children():
		if c is Button and c.has_focus():
			had_focus = true
	_set_buttons([["Back", func(): _back_to_offer(p)], ["New run", func(): _choose({})]], 0 if had_focus else -1)
	_offer_title.text = "Making the run again"
	_offer_text.text = "Making the run again in this version: 0 %"


## Back from the replay: the offer as it was (nothing was changed while the run was made again).
func _back_to_offer(p: Dictionary) -> void:
	var k := kept
	migrating = null
	ui.root.get_viewport().size_changed.disconnect(_place_offer)
	_offer_layer.queue_free()
	_offer_layer = null
	offer_panel = null
	kept = k
	_show_offer(p, "")


## The offer's buttons replaced by these ([text, callable]…); the one at `focus` takes the focus (-1: the first, when
## the app wants a focus).
func _set_buttons(list: Array, focus: int) -> void:
	for c in _offer_row.get_children():
		_offer_row.remove_child(c)
		c.queue_free()
	var made: Array = []
	for b in list:
		var bt := W.button(b[0], b[1], 200)
		_offer_row.add_child(bt)
		made.append(bt)
	if focus >= 0:
		made[focus].grab_focus()
	elif ui.wants_focus() and not made.is_empty():
		made[0].grab_focus()


## The offer's New run takes the keyboard's and the gamepad's focus (when the button that had it went, or the app
## wants a focus anyway): it is never left without one.
func _focus_new_run(had_focus: bool) -> void:
	for c in _offer_row.get_children():
		if c is Button and c.text in ["New run", "Replace it", "Continue anyway"] and (had_focus or ui.wants_focus()):
			c.grab_focus()


func _migrate_frame() -> void:
	if not migrating.advance(migrate_budget_us):
		_offer_text.text = "Making the run again in this version: %d %%" % int(migrating.fraction() * 100.0)
		return
	var m = migrating
	var why: String = m.made_again()
	var q := {}
	if why == "":
		q = m.payload(RunSave.app_version(), content)
		why = check(q)
	if why == "" and not _differences_seen:
		var diff: Array = m.differences()
		if not diff.is_empty():
			# some actions came out otherwise (the plant changed under them): said before anything is replaced
			_differences_seen = true
			migrating = null
			_offer_title.text = "Some actions came out differently"
			_offer_text.text = ("The run was made again in this version, but some of your actions came out "
					+ "differently: %s. Your procedure's progress is kept as it was saved. Continue anyway goes on "
					+ "with the run as it is now; the file as saved is kept as %s either way.") % ["; ".join(diff), kept]
			_set_buttons([["Continue anyway", func(): _carry_on(q)], ["New run", func(): _choose({})]], 0)
			return
	if why == "":
		_carry_on(q)
		return
	if why != "":
		migrating = null
		_offer_title.text = "The saved run can't be continued"
		_set_buttons([["New run", func(): _choose({})]], 0)   # (Back would only make it again to the same end)
		_offer_text.text = ("Because %s. It is kept on this device as %s; nothing of it is "
				+ "lost. Choose New run to start afresh.") % [why, kept]
		last_error = why
		return


## The run made again goes on: the file as saved kept aside first (if that fails, nothing is replaced and it says so).
func _carry_on(q: Dictionary) -> void:
	_differences_seen = false
	migrating = null
	if RunSave.keep_aside(path, _read_file, kept, false) != OK:
		_aside_failed(q)
		return
	_choose(q, true)


# ------------------------------------------------------------------ saving

## The plant's speed to keep: behind the Workshop, the speed it had before (it pauses the clock only while it shows).
func _speed() -> int:
	var m = ui.main if "main" in ui else null
	if m != null and m.get("workshop") != null and m.workshop.is_open:
		return m.workshop.plant_speed()
	return ui.clock.speed

func _signature() -> String:
	var e = ui.clock.engine
	var tr = ui.tracker
	var pl = ui.player
	var pos: Vector3 = pl.global_position.snapped(Vector3(0.25, 0.25, 0.25))
	return "%s|%s|%d|%d|%d|%s|%d|%s|%s|%.2f|%.2f|%s" % [ui.clock.scenario, str(tr.proc.get("id", "")) if tr != null else "", e.step_no, e.inputs.size(), _speed(), str(ui.clock.ff_want), int(ui.clock.pause_on_hold),
			str([tr.index, tr.did.size(), tr.log.size()]) if tr != null else "-", str(pos), pl.rotation.y,
			pl.pivot.rotation.x, str(ui.results.size())]


func _process(delta: float) -> void:
	var _c0 := Time.get_ticks_usec()
	_each_frame(delta)
	Cost.add(Cost.AUTOSAVE, _c0)


func _each_frame(delta: float) -> void:
	if migrating != null and offer_panel != null:
		_migrate_frame()
	# the offer as tall as its words: its wrapped labels' height is known only once its width is (a frame after it
	# was placed, or after its words change), and a Control never shrinks by itself
	if offer_panel != null and offer_panel.is_inside_tree() \
			and offer_panel.size.y > offer_panel.get_combined_minimum_size().y + 1.0:
		_place_offer()
	_lt += delta
	if _lt >= INTERVAL:
		_lt = 0.0
		_claim()                        # renewed (the offer too): another window sees this one is alive
	if not armed or ui.clock == null or ui.clock.engine == null:
		return
	if _thread != null and not _thread.is_alive():
		_finish_thread()
	_t += delta
	if _t < (_retry if failing else INTERVAL):
		return
	_t = 0.0
	var sig := _signature()
	if sig == _sig or _thread != null:
		return
	_sig = sig
	var t0 := Time.get_ticks_usec()
	var p := payload()
	capture_us = Time.get_ticks_usec() - t0
	_thread_step = ui.clock.engine.step_no
	_thread_run = _run_no
	_thread = Thread.new()
	_thread.start(_write.bind(p))


func _write(p: Dictionary) -> int:
	return RunSave.write(path, RunSave.encode(p))


func _finish_thread() -> void:
	var err: int = _thread.wait_to_finish()
	_thread = null
	_saved(err, _thread_step if _thread_run == _run_no else -2)


## Saves now, on this thread (going to the background, closing; tests). False when it could not be written.
func save_now() -> bool:
	if not armed or ui.clock == null or ui.clock.engine == null:
		return false
	if _thread != null:
		_finish_thread()
	_sig = _signature()
	_t = 0.0
	var step: int = ui.clock.engine.step_no
	var err := RunSave.write(path, RunSave.encode(payload()))
	_saved(err, step)
	return err == OK


## A save's outcome: counted, or a failure said (once), shown and tried again later; a success after failures said.
func _saved(err: int, step: int) -> void:
	if err == OK:
		saves += 1
		if step != -2:                  # (-2: a save of the run before a restart or a load)
			_ok_step = step
		_retry = INTERVAL
		if failing:
			failing = false
			if _told:
				ui.toast("The run is saved again.", 5.0)
			_told = false
		return
	_sig = ""                           # tried again at the next try, even if nothing changes meanwhile
	push_warning("autosave: the run was not saved (error %d: %s)" % [err, error_string(err)])
	_retry = minf(_retry * 2.0, RETRY_MAX) if failing else INTERVAL
	if failing:
		return
	failing = true
	var now := Time.get_ticks_msec()
	if _told_ms < 0 or now - _told_ms >= TELL_AGAIN_MS:
		_told_ms = now
		_told = true
		ui.toast(failure_text(), 14.0)


## What a failed save means, in plain words (W3): what happened, what it means for the run, what to do.
func failure_text() -> String:
	return ("The run could not be saved. This device's storage may be full, or the app's folder may not be "
			+ "writable. You can carry on, but if the app closes now, %s is lost. Free some space: saving is "
			+ "tried again by itself.") % since_text()


## What would be lost: "what was done since plant time H:MM:SS" (the last save that succeeded), or the whole run.
func since_text() -> String:
	return "the whole run" if _ok_step < 0 else "what was done since plant time %s" % W.model_time(_ok_step)


## A new run (ui/plant_ui.gd restart): nothing of it saved yet.
func new_run() -> void:
	_ok_step = -1
	_run_no += 1


## The HUD's status line's note while saves fail ("" while they succeed, and while nothing is saved: a session).
func save_note() -> String:
	return "" if not failing or not armed else "Run not saved since %s" % ("its start" if _ok_step < 0 else W.model_time(_ok_step))


func _notification(what: int) -> void:
	match what:
		NOTIFICATION_APPLICATION_PAUSED, NOTIFICATION_APPLICATION_FOCUS_OUT, NOTIFICATION_WM_CLOSE_REQUEST, \
				NOTIFICATION_WM_GO_BACK_REQUEST:
			save_now()


func _exit_tree() -> void:
	if _thread != null:
		_finish_thread()
	_release()
