## The debrief (docs/PLANT3D.md §7.6 and §8): what happened in a run, read from the engine's event list. Every
## operation (done, refused, or not one of the plant's), alarm change (raised, acknowledged, cleared, shelved and
## back), trip (with its group's first out), trainer's fault and its repair, interlock and sequence step, permit to
## work's step and isolation's lock (PLANT3D §15), in order
## with its model time; with a procedure, the steps as they ended, and each operation made outside its step marked
## as a deviation with the step it was made in and the one it belongs to. The run is the procedure's (from when it
## began) or, with none, the plant's since it (re)started. Pure data: ui/debrief_panel.gd shows it.
extends RefCounted
const Names = preload("res://ui/names.gd")

const W = preload("res://ui/widgets.gd")
const Permits = preload("res://ui/permits.gd")
const WoPanel = preload("res://ui/wo_panel.gd")
const StoresPanel = preload("res://ui/stores_panel.gd")
const Discussions = preload("res://ui/discussions.gd")     # (REALISM.md §6.3.1)

## The consequence ladder of personal audio (REALISM.md §8.5), by how many times the player's device was taken in
## the run (a stop of a phone act in an Ex zone starts at the written warning): its name and what it brings.
const LADDER := [
	["verbal warning", "work stopped, the device held to the end of the shift and a verbal warning, logged as an "
			+ "unsafe-act observation; a toolbox talk on personal audio at the next shift start"],
	["written warning", "work stopped, the device held to the end of the shift and a written warning"],
	["final written warning", "a final written warning; referred to the plant manager for removal from site, your "
			+ "permit-to-work authorisations (issue, accept) suspended pending review"],
]

## Why the trainee's repair under a permit was refused (PLANT3D §15.5).
const REPAIR_WHY := {"state": "its permit to work was not accepted", "authority": "not this person's to do",
		"isolation": "its isolation was not in place"}
const ALARM_WORDS := {
	"normal>active_unack": "raised", "cleared_unack>active_unack": "raised again",
	"active_unack>active_ack": "acknowledged", "cleared_unack>normal": "acknowledged after it cleared",
	"active_unack>cleared_unack": "cleared, not yet acknowledged", "active_ack>normal": "cleared",
}


## {entries: [{step, kind, text, code, dev, prio}], summary: {…}, title}. `kind`: op, alarm, shelve, unshelve, trip,
## fault, repair, interlock, machine, permit, lock, unlock, remove_lock (a lock removed by authority), early (the
## trainee's action made before its task step, counted when the step came: out of order, a deviation), instructor
## (an instructor's input, PLANT3D §15.5: the fault or repair it made, if any, is marked too), step (a procedure step
## that ended), start (the procedure began). `dev` is ""
## or the deviation in words; `prio` an alarm's or trip's priority (0 otherwise).
## `given`: "step|task" of the trainee's tasks begun -> the step each was given (ui/plant_ui.gd task_given): one begun
## more than LATE_S clock seconds after it was given is late (the role tab, PLANT3D §21.7).
const LATE_S := 900

static func collect(engine, info, tracker, slot: int = 0, given: Dictionary = {}, drive_log: Array = []) -> Dictionary:
	var me_pi: int = engine.trainee(slot) if engine._sm != null else -1        # whose debrief: the slot's person
	var m = info.m
	var proc: Dictionary = tracker.proc if tracker != null else {}
	var from := 0
	var from_step := 0
	var to: int = engine.events.size()
	if not proc.is_empty():
		from = tracker.ev_from
		from_step = tracker.begin_step
		if tracker.ev_to != -1:
			to = mini(to, tracker.ev_to)     # the procedure's run ends where it was finished or stopped
	var alarm_by := {}
	for a in m.alarms:
		alarm_by[a["id"]] = a
	var devs := {}
	if tracker != null:
		for d in tracker.deviations:
			if d.size() > 4 and int(d[2]) >= 0:
				devs[int(d[2])] = d
	var sm := {"ops": 0, "refused": 0, "deviations": 0, "raised": 0, "prio": {1: 0, 2: 0, 3: 0}, "acked": 0,
			"shelved": 0, "trips": 0, "first_out": PackedStringArray(), "faults": 0, "repairs": 0, "permits": {},
			"locks": 0, "unlocks": 0, "permit_refused": 0, "by_authority": 0, "early": 0, "instructor": 0,
			"instructor_run": instructor_count(engine), "unsafe": 0, "stops_made": 0, "stops_of_me": 0, "late": 0,
			"covered": 0}
	var my_id = engine._sm.people[me_pi]["id"] if engine._sm != null and me_pi != -1 else null
	# personal audio over the whole run (REALISM.md §8.5): the ladder counts every stop, before a procedure began too
	var pa := personal_audio(my_id, engine.events, to)
	sm["audio"] = pa
	# JSAs and toolbox talks over the whole run (REALISM.md §8.6): each against the job's own list
	var hs := hse_review(engine, my_id, engine.events, to)
	sm["hse"] = hs
	# the discussions up to the debrief's end (REALISM.md §6.3.1): who took which option, and the outcome
	sm["discussions"] = Discussions.debrief_lines(engine._sm, Discussions.review(engine, to)) \
			if engine._sm != null else PackedStringArray()
	sm["audio_ds"] = maxi(1, int(engine._ds)) if engine._sm != null else 1
	var begun := {}                     # the trainee's task id -> instances begun and not yet ended (the role tab)
	var by_instructor := {}             # "fault|id" or "repair|id" -> the step of the instructor's input
	var state := {}                     # alarm id -> its state (from step 0: the run may begin later)
	var inputs: Array = engine.inputs
	var in_i := 0
	var out: Array = []
	var evs: Array = engine.events
	var then := Permits.replay(engine)    # each permit event's number and state as they were
	var locked := {}                       # code -> points locked on it, as the events go (an interlock's skipped writes)
	for i in to:
		var ev: Array = evs[i]
		var inp := []
		if ev[1] == "op":               # the op events of a step come in the order their inputs were made
			while in_i < inputs.size():
				var c: Array = inputs[in_i]
				in_i += 1
				if c[1] == "op" and c[0] == ev[0]:
					inp = c
					break
		var prev: String = state.get(ev[2], "normal") if ev[1] == "alarm" else ""
		if ev[1] == "alarm":
			state[ev[2]] = ev[3]
		if (ev[1] == "lock" or ev[1] == "unlock" or ev[1] == "remove_lock") and ev[5] == "done" \
				and typeof(ev[2]) == TYPE_STRING \
				and m.work_ix.has(ev[2]) and m.works[m.work_ix[ev[2]]].has("isolation"):
			var pts: Array = m.isolations[m.isolation_ix[m.works[m.work_ix[ev[2]]]["isolation"]]]["points"]
			var lc: String = pts[int(ev[3])]["kks"]
			locked[lc] = locked.get(lc, 0) + (1 if ev[1] == "lock" else -1)
		# the trainee's tasks begun and not ended, counted from the run's start (the role tab's "left unfinished")
		var was_begun := 0
		if ev[1] == "task" and ev[3] != null and me_pi != -1 and engine._sm != null \
				and ev[2] == engine._sm.people[me_pi]["id"]:
			var tk := str(ev[3])
			was_begun = begun.get(tk, 0)
			if ev[4] in ["start", "resumed"]:
				begun[tk] = was_begun + 1
			elif ev[4] in ["done", "abandoned", "skipped", "held"] and was_begun > 0:
				begun[tk] = was_begun - 1
		if i < from:
			continue
		var e := {"step": int(ev[0]), "kind": str(ev[1]), "text": "", "code": "", "dev": "", "prio": 0}
		match ev[1]:
			"op":
				e.code = str(ev[2])
				var o = m.op_keys.get(m.op_key(ev[2], ev[3], inp[5] if inp.size() > 5 else null))
				var what: String = info.op_label(o) if o != null else str(ev[3])
				if o != null and inp.size() > 4 and inp[4] != null and o["do"] == "set":
					what += " to " + value_text(o, inp[4])
				match ev[4]:
					"done":
						e.text = "%s %s" % [ev[2], what]
						sm.ops += 1
					"refused":
						var why := PackedStringArray()
						for f in ev[5]:
							why.append(refusal(info, o, String(f), engine))
						e.text = "%s %s: refused (%s)" % [ev[2], what, "; ".join(why)]
						sm.refused += 1
					_:
						e.text = "%s %s: not an operation of this plant" % [str(ev[2]), str(ev[3])]
				if devs.has(i):
					e.dev = deviation_text(devs[i], proc)
					sm.deviations += 1
			"alarm":
				var a: Dictionary = alarm_by.get(ev[2], {})
				e.code = String(a.get("kks", a.get("where", "")))
				e.prio = int(a.get("priority", 3))
				var how: String = ALARM_WORDS.get(prev + ">" + str(ev[3]), str(ev[3]).replace("_", " "))
				e.text = "Alarm %s: %s" % [how, _alarm_name(a, ev[2])]
				if how.begins_with("raised"):
					sm.raised += 1
					sm.prio[e.prio] = sm.prio.get(e.prio, 0) + 1
				elif how.begins_with("acknowledged"):
					sm.acked += 1
			"shelve":
				var a: Dictionary = alarm_by.get(ev[2], {})
				e.code = String(a.get("kks", a.get("where", "")))
				e.text = "Alarm shelved for %s: %s" % [W.model_time(int(round(float(ev[3]) * 10.0))), _alarm_name(a, ev[2])]
				sm.shelved += 1
			"unshelve":
				var a: Dictionary = alarm_by.get(ev[2], {})
				e.code = String(a.get("kks", a.get("where", "")))
				e.text = "Alarm back from the shelf: %s" % _alarm_name(a, ev[2])
			"trip":
				var t = m.trip_by_id(ev[2])
				e.code = String(t.get("kks", "")) if t != null else ""
				e.prio = 1
				var name: String = t.get("text", ev[2]) if t != null else str(ev[2])
				e.text = "TRIP: %s%s" % [name, " (first out)" if ev[3] else ""]
				sm.trips += 1
				if ev[3]:
					sm.first_out.append(name)
			"instructor":
				# instructor mode is open to anyone, but every action of it is visible (the user, 2026-10-24)
				e.code = fault_kks(m, str(ev[3]), engine.sc)
				e.text = "By the instructor: %s %s" % ["fault pressed:" if ev[2] == "fault" else "repair asked:",
						fault_text(m, str(ev[3]), engine.sc)]
				by_instructor[str(ev[2]) + "|" + str(ev[3])] = int(ev[0])
				sm.instructor += 1
			"fault":
				e.text = "Fault: %s" % fault_text(m, str(ev[2]), engine.sc)
				e.code = fault_kks(m, str(ev[2]), engine.sc)
				if by_instructor.get("fault|" + str(ev[2]), -1) == int(ev[0]):
					e.text += " (by the instructor)"
				sm.faults += 1
			"repair":
				e.code = fault_kks(m, str(ev[2]), engine.sc)
				if ev.size() >= 7 and ev[6] is Array:     # the trainee's repair under a permit, refused or unknown (§15.5)
					e.text = "Repair not made: %s (%s)" % [fault_text(m, str(ev[2]), engine.sc),
							"; ".join(ev[6].map(func(x): return REPAIR_WHY.get(x, str(x)))) if ev[5] == "refused"
							else "not a repair of that permit's work"]
				else:
					e.text = "Repaired: %s" % fault_text(m, str(ev[2]), engine.sc)
					if by_instructor.get("repair|" + str(ev[2]), -1) == int(ev[0]):
						e.text += " (by the instructor)"
					sm.repairs += 1
			"interlock":
				var il := {}
				for x in m.interlocks:
					if x["id"] == ev[2]:
						il = x
				e.code = String(il.get("kks", ""))
				e.text = "Interlock: %s" % il.get("text", ev[2])
				# its writes to a locked-out code were skipped (§15.1): the standby pump didn't start
				var skipped := PackedStringArray()
				for d in il.get("do", []):
					for name in (d.get("set", {}) as Dictionary):
						var c = engine._state_kks.get(engine.ix.get(name, -1))
						if c != null and locked.get(c, 0) > 0 and not skipped.has(c):
							skipped.append(c)
				if not skipped.is_empty():
					e.text += " (not carried out on %s: locked out)" % ", ".join(skipped)
			"audio", "phone", "held", "returned", "missed":
				# personal audio (REALISM.md §8.5): the player's music and phone, the device taken until the end of the
				# shift with the ladder's rung, a call not heard over the music
				e.text = audio_text(engine._sm, ev, my_id, pa["at"].get(i, -1))
				if ev[1] == "held" and ev[2] == my_id:
					e.dev = "personal audio: %s" % LADDER[pa["at"][i]][0]
				elif ev[1] == "missed" and ev[2] == my_id:
					e.dev = "a call missed over your music"
			"unsafe", "safe", "stop":
				# milestone S2: unsafe acts (PLANT3D §16.7) and work stopped (§17.11), everyone's: whose they were,
				# and the trainee's own counted
				var sm_ = engine._sm
				var me_id: String = sm_.people[me_pi]["id"] if sm_ != null and me_pi != -1 else ""
				e.text = safety_text(sm_, ev)
				if ev[1] == "unsafe" and ev[2] == me_id:
					e.dev = "your unsafe act"
					sm.unsafe += 1
				elif ev[1] == "stop" and ev[6] == "done" and ev[2] == me_id:
					sm.stops_made += 1
				elif ev[1] == "stop" and ev[6] == "done" and ev[3] == me_id:
					sm.stops_of_me += 1
			"task":
				# the trainee's own tasks (PLANT3D §18.7: the debrief's role tab): given, done, abandoned, skipped
				var sm_ = engine._sm
				if sm_ == null or me_pi == -1 or ev[2] != sm_.people[me_pi]["id"]:
					continue
				var tt = sm_.tasks[ev[3]]["title"] if sm_.tasks.has(ev[3]) else str(ev[3])
				e.text = "Your task %s: %s" % [{"start": "begun", "done": "done", "abandoned": "ABANDONED",
						"skipped": "skipped", "held": "held to your next duty", "resumed": "resumed"}.get(ev[4], ev[4]), tt]
				var gk := "%d|%s" % [ev[0], str(ev[3])]
				if ev[4] == "start" and given.has(gk) and (int(ev[0]) - int(given[gk])) * engine._ds > LATE_S * 10:
					# begun more than 15 clock minutes after it was given (§21.7)
					var mins: int = (int(ev[0]) - int(given[gk])) * engine._ds / 600     # (the clock in tenths of s)
					e.text = "Your task begun LATE, %d minutes after it was given: %s" % [mins, tt]
					e.dev = "begun late"
					sm.late += 1
				elif ev[4] == "skipped" and _jumped_at(evs, i, int(ev[0])):
					# a slot the jump went past (§17.6): a duty's, the night the other crew covered; an off-duty one
					# (a meal, free time) simply not made; a task the trainee had begun and left, ended by the jump
					if was_begun > 0:
						e.text = "While you slept (the clock jumped): %s, left unfinished" % tt
					elif _off_task(sm_, me_pi, str(ev[3])):
						e.text = "While you slept (the clock jumped): %s, not made" % tt
					else:
						e.text = "While you slept (the clock jumped): %s, covered by the crew on duty" % tt
						sm.covered += 1
			"drive":
				# the trainee at a bus's wheel (PLANT3D §21.16): each drive input of theirs, done or refused
				var sm_ = engine._sm
				if sm_ == null or me_pi == -1 or ev[2] != sm_.people[me_pi]["id"]:
					continue
				e.text = drive_text(sm_, ev)
				if ev[6] == "refused":
					e.dev = "a drive refused"
			"early":
				# §17.8: an action of the trainee's made before its task step, counted when the step came
				var sm_ = engine._sm
				var tt = sm_.tasks[ev[3]]["title"] if sm_ != null and sm_.tasks.has(ev[3]) else str(ev[3])
				e.text = "%s, step %d: done before its step (made at %s)" % [tt, int(ev[4]) + 1,
						W.model_time(int(ev[6]))]
				e.dev = "done out of order: before its step was current"
				sm.early += 1
			"jsa", "talk":
				# a JSA made or a toolbox talk given (REALISM.md §8.6): against the job's own list, the player's own
				# marked when it falls short
				var wid = ev[2]
				var wd: Dictionary = m.works[m.work_ix[wid]] if typeof(wid) == TYPE_STRING and m.work_ix.has(wid) else {}
				e.code = String(wd.get("kks", ""))
				e.text = Permits.hse_text(engine, ev, then.get(i, []))
				if hs["at"].has(i):
					e.text += ". " + String(hs["at"][i][0])
					if hs["at"][i][1]:
						e.dev = String(hs["at"][i][0])
			"permit", "lock", "unlock", "remove_lock":
				var wid = ev[2]
				var wd: Dictionary = m.works[m.work_ix[wid]] if typeof(wid) == TYPE_STRING and m.work_ix.has(wid) else {}
				e.code = String(wd.get("kks", ""))
				e.text = Permits.event_text(engine, ev, then.get(i, []))
				if ev[5] != "done":
					sm.permit_refused += 1
				elif ev[1] == "lock":
					sm.locks += 1
				elif ev[1] == "unlock":
					sm.unlocks += 1
				elif ev[1] == "remove_lock":
					sm.unlocks += 1
					sm.by_authority += 1
				if ev[1] == "permit" and ev[5] == "done" and not wd.is_empty():
					sm.permits[wid] = int(ev[6][0]) if ev[3] == "auto" else Permits.ACTIONS_TO.get(ev[3], 0)
				if hs["at"].has(i):     # a job started without a toolbox talk (REALISM.md §8.6)
					e.text += " (%s)" % String(hs["at"][i][0])
					if hs["at"][i][1]:
						e.dev = String(hs["at"][i][0])
			"machine":
				var mi: int = info.machine_index(ev[2])
				var say := ""
				if mi >= 0:
					var k: int = m.machines[mi]["_ids"].find(ev[4])
					if k >= 0:
						say = m.machines[mi]["states"][k].get("say", "")
				e.text = say if say != "" else "%s: %s" % [str(ev[2]).replace("_", " "), str(ev[4]).replace("_", " ")]
			"issue", "order", "delivery":
				# the stores (REALISM.md §2.23) in words, as the stores panel says them (never the engine's record)
				e.text = StoresPanel.event_text(engine, ev, true)
			_:
				e.text = " ".join(ev.slice(1).map(func(x): return str(x)))
		out.append(e)
	var steps: Array = proc.get("steps", [])
	if not proc.is_empty():
		out.push_front({"step": from_step, "kind": "start", "text": "Began: %s" % proc.get("title", proc.get("id", "")),
				"code": "", "dev": "", "prio": 0})
		# each step that ended, after the events of the model step it ended in
		var j := 0
		for lg in tracker.log:
			var k := -1
			for s in steps.size():
				if steps[s]["id"] == lg[0]:
					k = s
			var se := {"step": int(lg[1]), "kind": "step", "code": "", "dev": "", "prio": 0,
					"text": "Step %d of %d done: %s" % [k + 1, steps.size(), step_name(steps[k]) if k >= 0 else lg[0]]}
			while j < out.size() and out[j].step <= se.step:
				j += 1
			out.insert(j, se)
			j += 1
		if tracker.stopped:
			out.append({"step": tracker.end_step, "kind": "start", "code": "", "dev": "", "prio": 0,
					"text": "Stopped at step %d of %d" % [tracker.stopped_at + 1, steps.size()]})
	var end: int = engine.step_no
	if not proc.is_empty() and tracker.end_step != -1:
		end = tracker.end_step
	sm["drive_log"] = drive_log
	sm["time"] = maxi(0, end - from_step)
	sm["steps_done"] = tracker.log.size() if not proc.is_empty() else 0
	sm["steps"] = steps.size()
	sm["finished"] = tracker != null and tracker.finished()
	sm["stopped"] = tracker != null and tracker.stopped
	sm["began_at"] = tracker.begin_index if not proc.is_empty() else 0
	sm["wo"] = WoPanel.debrief_lines(engine, my_id)     # the run's work orders (REALISM.md §2.20)
	sm["parts"] = StoresPanel.debrief_lines(engine, to)     # parts drawn per work, look-alikes offered (§2.23)
	var title := ("Debrief: " + String(proc.get("title", ""))) if not proc.is_empty() else "Events since the plant started"
	if sm.instructor_run > 0:
		title += " · instructor mode used"
	return {"entries": out, "summary": sm, "title": title, "procedure": not proc.is_empty()}


## Task `tid` is one of the off-duty routine's of person pi's role (§21.2).
static func _off_task(sm, pi: int, tid: String) -> bool:
	var r: Dictionary = sm.roles[sm.people[pi]["role"]]
	if not r.has("off") or r["off"] == null or not sm.routines.has(r["off"]):
		return false
	var ro: Dictionary = sm.routines[r["off"]]
	if ro.get("idle", "") == tid:
		return true
	for x in ro["slots"]:
		if x[5] == tid:
			return true
	return false


## A jump was made in step `step`: a `jump` event done among that step's events (the slots it went past are skipped
## in the same step, §17.6).
static func _jumped_at(evs: Array, i: int, step: int) -> bool:
	for k in [-1, 1]:
		var j: int = i + k
		while j >= 0 and j < evs.size() and int(evs[j][0]) == step:
			if evs[j][1] == "jump" and evs[j][4] == "done":
				return true
			j += k
	return false


## The instructor's actions in the whole run (their `instructor` events, PLANT3D §15.5): a run with any used
## instructor mode, and says so.
static func instructor_count(engine) -> int:
	var n := 0
	for ev in engine.events:
		if ev[1] == "instructor":
			n += 1
	return n


## The line that opens the debrief of a run that used instructor mode ("" for none).
static func instructor_line(n: int) -> String:
	if n == 0:
		return ""
	return "This run used instructor mode: %d instructor action%s (marked below)" % [n, "" if n == 1 else "s"]


static func _alarm_name(a: Dictionary, id) -> String:
	if a.is_empty():
		return String(id)
	return "%s %s %s" % [a.get("isa", "—"), a.get("kks", a.get("where", "")), a.get("text", id)]


## A set value as the trainee typed it: per cent for a 0–1 command, the number otherwise.
static func value_text(o: Dictionary, v) -> String:
	if typeof(v) not in [TYPE_INT, TYPE_FLOAT]:
		return str(v)
	if o.get("range", []) == [0, 1]:
		return "%s %%" % str(snappedf(float(v) * 100.0, 0.01)).trim_suffix(".0")
	return str(v)


## Why an op was refused, as it stood then (a permissive's sentence; a sequence's state is not kept, so no state).
static func refusal(info, o, failed: String, engine) -> String:
	if o == null:
		return failed
	if o.has("machine") and failed == o["machine"] + "_state":
		return "the sequence was not at a state that takes \"%s\"" % o["do"]
	return info.failed_text(o, failed, engine)


## The equipment a fault is repaired at ("" when the content names none): the run's scenario's first.
static func fault_kks(m, fid: String, run_sc := {}) -> String:
	for sc in [run_sc] + m.scenarios.values():
		for f in sc.get("faults", []):
			if f.get("id", "") == fid:
				return String(f.get("kks", ""))
	return ""


static func fault_text(m, fid: String, run_sc := {}) -> String:
	for sc in [run_sc] + m.scenarios.values():
		for f in sc.get("faults", []):
			if f.get("id", "") == fid:
				return String(f.get("text", fid))
	return fid


## A procedure step in a few words: the start of its text, as plain text.
static func step_name(s: Dictionary) -> String:
	var t := plain(s.get("text", [])).strip_edges()
	return t if t.length() <= 70 else t.left(67).strip_edges() + "…"


static func plain(r) -> String:
	if typeof(r) == TYPE_STRING:
		return r
	if typeof(r) == TYPE_DICTIONARY:
		for k in ["b", "i", "small", "term", "link"]:
			if r.has(k):
				return plain(r[k])
		return String(r.get("num", ""))
	if typeof(r) != TYPE_ARRAY:
		return ""
	var out := ""
	for it in r:
		out += plain(it)
	return out


## A deviation in words: the step it was made in and the one it belongs to (tracker.deviations' row).
static func deviation_text(d: Array, proc: Dictionary) -> String:
	var steps: Array = proc.get("steps", [])
	var made: int = int(d[3])
	var home: int = int(d[4])
	var n := steps.size()
	if home >= 0 and home != made and home < n:
		return "DEVIATION in step %d of %d: this belongs to step %d (%s)" % [made + 1, n, home + 1, step_name(steps[home])]
	if home == made and made >= 0:
		return "DEVIATION in step %d of %d: %s" % [made + 1, n, d[1]]
	return "DEVIATION in step %d of %d: no step of the procedure asks for it" % [made + 1, n]


## The summary in a few lines.
static func summary_lines(d: Dictionary) -> PackedStringArray:
	var sm: Dictionary = d.summary
	var out := PackedStringArray()
	if sm.get("instructor_run", 0) > 0:
		out.append(instructor_line(sm.instructor_run))
	out.append("Time: %s of plant time" % W.model_time(sm.time))
	if d.procedure:
		out.append("Steps: %d of %d done%s%s" % [sm.steps_done, sm.steps,
				(" (began at step %d)" % (sm.began_at + 1)) if sm.began_at > 0 else "",
				"" if sm.finished else (", then stopped" if sm.stopped else " so far")])
	out.append("Operations: %d done%s; %d outside their step" % [sm.ops,
			(", %d refused" % sm.refused) if sm.refused > 0 else "", sm.deviations] if d.procedure else
			"Operations: %d done%s" % [sm.ops, (", %d refused" % sm.refused) if sm.refused > 0 else ""])
	if sm.raised == 0:
		out.append("Alarms: none raised%s%s" % [(", %d acknowledged" % sm.acked) if sm.acked > 0 else "",
				(", %d shelved" % sm.shelved) if sm.shelved > 0 else ""])
	else:
		var by := PackedStringArray()
		for p in [1, 2, 3]:
			if sm.prio.get(p, 0) > 0:
				by.append("priority %d: %d" % [p, sm.prio[p]])
		out.append("Alarms: %d raised (%s), %d acknowledged%s" % [sm.raised, ", ".join(by), sm.acked,
				(", %d shelved" % sm.shelved) if sm.shelved > 0 else ""])
	if sm.trips == 0:
		out.append("Trips: none")
	else:
		out.append("Trips: %d%s" % [sm.trips, (" (first out: %s)" % ", ".join(sm.first_out)) if not sm.first_out.is_empty() else ""])
	if sm.faults > 0:
		out.append("Trainer's faults: %d" % sm.faults)
	if sm.repairs > 0:
		out.append("Repairs: %d" % sm.repairs)
	if not sm.permits.is_empty():
		var by := PackedStringArray()
		for wid in sm.permits:
			by.append("%s %s" % [wid, Permits.STATE_WORDS[sm.permits[wid]].to_lower()])
		out.append("Permits to work: %d (%s); locks made %d, removed %d%s%s" % [sm.permits.size(), ", ".join(by),
				sm.locks, sm.unlocks, (" (%d by authority)" % sm.by_authority) if sm.by_authority > 0 else "",
				(", %d refused" % sm.permit_refused) if sm.permit_refused > 0 else ""])
	elif sm.permit_refused > 0:
		out.append("Permits to work: %d refused" % sm.permit_refused)
	if sm.get("unsafe", 0) > 0 or sm.get("stops_made", 0) > 0 or sm.get("stops_of_me", 0) > 0:
		out.append("Safety: your unsafe acts %d%s; work you stopped %d" % [sm.unsafe,
				(" (%d stopped by HSE)" % sm.stops_of_me) if sm.stops_of_me > 0 else "", sm.stops_made])
	out.append_array(audio_lines(sm.get("audio", {}), sm.get("audio_ds", 1)))
	out.append_array(hse_lines(sm.get("hse", {})))
	out.append_array(sm.get("discussions", PackedStringArray()))
	out.append_array(sm.get("wo", PackedStringArray()))
	out.append_array(sm.get("parts", PackedStringArray()))
	if sm.early > 0:
		out.append("Done out of order: %d (made before their task step, counted when it came)" % sm.early)
	var dl: Array = sm.get("drive_log", [])
	if not dl.is_empty():
		var arrived := 0
		var late := 0
		var passed := 0
		var wrong := 0
		var off := 0.0
		var near := 0
		for r in dl:
			for x in r["stops"]:
				if x[1] == "arrive":
					arrived += 1
					if x[2] != null and int(x[2]) > 2:
						late += 1
				elif x[1] == "passed":
					passed += 1
				else:
					wrong += 1
			off += float(r["off_route_s"])
			near += int(r["near_misses"])
		out.append("Bus runs you drove: %d; stops %d (%d more than 2 minutes late), %d passed, %d stands at a place not on the run; off route %d min; near misses %d"
				% [dl.size(), arrived, late, passed, wrong, int(round(off / 60.0)), near])
	if sm.get("late", 0) > 0 or sm.get("covered", 0) > 0:
		out.append("Your tasks: %d begun late (more than 15 minutes after given); %d of your duty's covered by the crew on duty while you slept"
				% [sm.get("late", 0), sm.get("covered", 0)])
	return out


const DRIVE_WHY := {"unknown": "no such bus or stop", "not_driver": "not this bus's driver on a run",
		"steering": "already at the wheel", "no_wheel": "the engine has the wheel", "standing": "it stands already",
		"moving": "it is on the road", "authority": "nobody played"}


## A drive input of the trainee's (PLANT3D §21.16), in words.
static func drive_text(sm, ev: Array) -> String:
	var what: String = {"wheel": "took the wheel", "go": "closed the doors and set off",
			"auto": "let the engine drive"}.get(str(ev[4]), "")
	if str(ev[4]) == "stop":
		var at: int = sm.pix.get(ev[5], -1) if typeof(ev[5]) == TYPE_STRING else -1
		what = "stopped and opened the doors at %s" % (String(sm.places[at].get("name", sm.places[at]["id"])) if at != -1
				else str(ev[5]))
	if what == "":
		what = str(ev[4])
	if ev[6] == "refused":
		return "Bus %s: not done (%s): %s" % [str(ev[3]), "; ".join((ev[7] as Array).map(func(x): return DRIVE_WHY.get(x, str(x)))), what]
	return "Bus %s: you %s" % [str(ev[3]), what]


## A room's words (staff.json places' `room`): "control room", "WTP control room", "locker room" (REALISM.md §8.5:
## the rooms where music is banned, the lockers holding a phone).
const ROOM_WORDS := {"lockers": "locker room", "wtp_lockers": "WTP locker room", "wtp_control": "WTP control room"}


static func room_words(room: String) -> String:
	return Names.room(room)


## An unsafe act's start or end, or work stopped (PLANT3D §16.7, §17.11), in words.
static func safety_text(sm, ev: Array) -> String:
	var who := func(pid) -> String:
		return sm.people[sm.person_ix[pid]]["call"] if sm != null and sm.person_ix.has(pid) else str(pid)
	var what := func(kind, det) -> String:
		match kind:
			"ppe": return "without all the PPE of %s" % str(det)
			"permit": return "working before the permit of %s was accepted" % str(det)
			"audio": return "listening to music in %s" % (str(det) if sm == null or sm.zone_ix.has(det)
					else "the " + room_words(str(det)))        # (a banned room: the control room)
			"phone": return "carrying a phone in the Ex zone %s" % str(det)
			_: return "a shortcut" + (" on %s" % str(det) if det != null else "")
	match ev[1]:
		"unsafe":
			return "Unsafe act: %s, %s" % [who.call(ev[2]), what.call(ev[3], ev[4])]
		"safe":
			return "Unsafe act ended: %s, %s" % [who.call(ev[2]), what.call(ev[3], ev[4])]
	if ev[6] == "done":
		return "Work stopped by %s: %s, %s" % [who.call(ev[2]), who.call(ev[3]), what.call(ev[4], ev[5])]
	return "Stop refused (%s): %s by %s" % [", ".join(ev[7].map(func(x): return {"authority": "no authority to stop "
			+ "work", "no_act": "no unsafe act going on"}.get(x, str(x)))), who.call(ev[3]), who.call(ev[2])]


# ------------------------------------------------------------------ JSAs and toolbox talks (REALISM.md §8.6)

## The run's JSAs and toolbox talks before `to`, each against the work's own list (the job's hazards and the
## controls that answer them): {jsas, mine, missed (the job's hazards the player's JSAs left out), lacking (its
## controls they left out), talks, no_talk (jobs accepted by someone not at a talk of that permit), no_talk_me, at:
## event index -> [words, the player's own and falling short]}. A permit's close or cancel ends its JSA and its
## talks' attendance (as the engine does). The player's own: their person's, or in free mode (no person) those made
## with none.
static func hse_review(engine, me_id, evs: Array, to: int) -> Dictionary:
	var out := {"jsas": 0, "mine": 0, "missed": 0, "lacking": 0, "talks": 0, "no_talk": 0, "no_talk_me": 0, "at": {}}
	if engine.m.hse == null:
		return out
	var att := {}           # work -> {person id: true}: who attended its permit's talks
	var made := {}          # work -> the hazards of its permit's JSA
	for i in mini(to, evs.size()):
		var ev: Array = evs[i]
		if ev[1] == "jsa" and ev[6] == "done":
			var own: Array = Permits.own_list(engine, str(ev[2]))
			if own.is_empty():
				continue
			out.jsas += 1
			made[ev[2]] = ev[3]
			var missed := PackedStringArray()
			for h in own[0]:
				if not (ev[3] as Array).has(h):
					missed.append(Permits.hse_title(engine, "h", h))
			var extra := 0
			for h in ev[3]:
				if not (own[0] as Array).has(h):
					extra += 1
			var lack := PackedStringArray()
			for c in own[1]:
				if not (ev[4] as Array).has(c):
					lack.append(Permits.hse_title(engine, "c", c))
			var mine: bool = typeof(ev[5]) == typeof(me_id) and ev[5] == me_id
			if mine:
				out.mine += 1
				out.missed += missed.size()
				out.lacking += lack.size()
			var words := "every hazard of the job and its controls" if missed.is_empty() and lack.is_empty() else ""
			if not missed.is_empty():
				words = "hazards of the job missed: %s" % "; ".join(missed)
			if not lack.is_empty():
				words += ("; " if words != "" else "") + "controls missing: %s" % "; ".join(lack)
			if extra > 0:
				words += "; %d named that the job doesn't have" % extra
			out.at[i] = [words, mine and (not missed.is_empty() or not lack.is_empty())]
		elif ev[1] == "talk" and ev[5] == "done":
			var own: Array = Permits.own_list(engine, str(ev[2]))
			if own.is_empty():
				continue
			out.talks += 1
			if not att.has(ev[2]):
				att[ev[2]] = {}
			for pid in ev[7]:
				att[ev[2]][pid] = true
			var j: Array = made.get(ev[2], [])
			var of_jsa := 0
			for h in j:
				if (ev[3] as Array).has(h):
					of_jsa += 1
			var missed := PackedStringArray()
			for h in own[0]:
				if not (ev[3] as Array).has(h):
					missed.append(Permits.hse_title(engine, "h", h))
			var mine: bool = typeof(ev[4]) == typeof(me_id) and ev[4] == me_id
			var words := "points: %d of the JSA's %d hazards, %d of the job's %d" % [of_jsa, j.size(),
					own[0].size() - missed.size(), own[0].size()]
			if not missed.is_empty():
				words += " (left out: %s)" % "; ".join(missed)
			out.at[i] = [words, mine and not missed.is_empty()]
		elif ev[1] == "permit" and ev[5] == "done" and typeof(ev[2]) == TYPE_STRING:
			if ev[3] == "close" or ev[3] == "cancel":
				att.erase(ev[2])
				made.erase(ev[2])
			elif ev[3] == "accept" and ev[4] != null and not Permits.own_list(engine, ev[2]).is_empty() \
					and not att.get(ev[2], {}).has(ev[4]):
				# (an accept by nobody, free mode or a plant without staff, has no talk to attend: not counted)
				out.no_talk += 1
				var mine: bool = typeof(ev[4]) == typeof(me_id) and ev[4] == me_id
				if mine:
					out.no_talk_me += 1
				out.at[i] = ["started without a toolbox talk: an unsafe-act observation" if mine else
						"started without a toolbox talk", mine]
	return out


## The JSAs and talks in a line or two ("" when the run had none).
static func hse_lines(h: Dictionary) -> PackedStringArray:
	var out := PackedStringArray()
	if h.is_empty() or h.get("jsas", 0) == 0 and h.get("talks", 0) == 0 and h.get("no_talk", 0) == 0:
		return out
	var yours := ""
	if h.mine > 0:
		yours = " (yours %d: %d hazards of the job missed, %d controls missing)" % [h.mine, h.missed, h.lacking]
	out.append("JSAs: %d made%s; toolbox talks: %d" % [h.jsas, yours, h.talks])
	if h.no_talk > 0:
		out.append("Jobs started without a toolbox talk: %d%s" % [h.no_talk,
				(" (%d of them yours: unsafe-act observations, as HS7's are logged)" % h.no_talk_me) if h.no_talk_me > 0 else ""])
	return out


# ------------------------------------------------------------------ personal audio (REALISM.md §8.5)

## The player's personal audio over the run's events before `to`: each time their device was taken (`held`) with
## the ladder's rung it reached (`rungs`, and `at`: event index -> rung), the highest (`top`, -1 none), the calls
## they missed over their music, and the alarms raised while it played with [step raised, step acknowledged (-1 not
## yet)] each (`acks`). The rung goes up by one a time, to the final written warning; a stop of a `phone` act (an
## ignition source in an Ex zone), or any stop that takes the device while the person's `phone` act goes on (its
## `unsafe` without its `safe` yet), is at least the written warning. The music is off after the person's own `audio`
## 0, the phone left, the device held, or the person released (the engine turns it off then without an event).
static func personal_audio(me_id, evs: Array, to: int) -> Dictionary:
	var out := {"held": 0, "rungs": [], "at": {}, "top": -1, "missed": 0, "alarms": 0, "acks": []}
	if me_id == null:
		return out
	var music_on := false
	var stop_kind := ""
	var phone_act := false              # the person's `phone` act going on (an Ex zone with the phone carried)
	var state := {}
	var raised := {}                    # alarm id -> its index in acks while unacknowledged
	for i in mini(to, evs.size()):
		var ev: Array = evs[i]
		match ev[1]:
			"audio":
				if ev[2] == me_id and ev[4] == "done":
					music_on = int(ev[3]) > 0
			"phone":
				if ev[2] == me_id and ev[4] == "done" and ev[3] == "leave":
					music_on = false
			"stop":
				if ev[3] == me_id and ev[6] == "done":
					stop_kind = str(ev[4])
			"unsafe", "safe":
				if ev[2] == me_id and ev[3] == "phone":
					phone_act = ev[1] == "unsafe"
			"release":
				if ev[2] == me_id and ev[3] == "done":
					music_on = false
			"held":
				if ev[2] == me_id:
					music_on = false
					var r: int = mini((out.rungs[-1] if not out.rungs.is_empty() else -1) + 1, LADDER.size() - 1)
					if stop_kind == "phone" or phone_act:
						r = maxi(r, 1)
					out.rungs.append(r)
					out.at[i] = r
					out.held += 1
					out.top = maxi(out.top, r)
			"missed":
				if ev[2] == me_id:
					out.missed += 1
			"alarm":
				var was: String = state.get(ev[2], "normal")
				state[ev[2]] = ev[3]
				if ev[3] == "active_unack" and was in ["normal", "cleared_unack"] and music_on:
					raised[ev[2]] = out.acks.size()
					out.acks.append([int(ev[0]), -1])
					out.alarms += 1
				elif raised.has(ev[2]) and ev[3] in ["active_ack", "normal"]:
					out.acks[raised[ev[2]]][1] = int(ev[0])
					raised.erase(ev[2])
	return out


## The summary's personal audio part (none when nothing happened): the stops and the highest rung, the calls missed,
## the alarms raised while the music played and how long each took to be acknowledged (`ds`: clock tenths a step).
static func audio_lines(pa: Dictionary, ds: int) -> PackedStringArray:
	var out := PackedStringArray()
	if pa.is_empty() or (pa.held == 0 and pa.missed == 0 and pa.alarms == 0):
		return out
	if pa.held > 0:
		out.append("Personal audio: stopped %d time%s, your device held to the end of the shift (the next one if taken off duty); the highest: %s (%s)"
				% [pa.held, "" if pa.held == 1 else "s", LADDER[pa.top][0].to_upper(), LADDER[pa.top][1]])
	if pa.missed > 0:
		out.append("Calls missed over your music: %d" % pa.missed)
	if pa.alarms > 0:
		var waits := PackedStringArray()
		for a in pa.acks:
			waits.append(W.model_time((a[1] - a[0]) * ds) if a[1] != -1 else "not yet")
		out.append("Alarms raised while your music played: %d (acknowledged after %s)" % [pa.alarms, ", ".join(waits)])
	return out


## A personal audio event in words (`rung`: a held event's of the player's, else -1).
static func audio_text(sm, ev: Array, me_id, rung: int) -> String:
	var who := func(pid) -> String:
		if pid == me_id:
			return "you"
		return sm.people[sm.person_ix[pid]]["call"] if sm != null and sm.person_ix.has(pid) else str(pid)
	var whom: String = who.call(ev[2])
	match ev[1]:
		"audio":
			if ev[4] != "done":
				return "Music refused (%s): %s" % [", ".join(ev[5].map(func(x): return {"held": "the phone is held",
						"left": "the phone is in the locker", "no_audio": "no personal audio in this run",
						"driving": "at the wheel"}.get(x, str(x)))), whom]
			if ev[5] is Array and "driving" in ev[5]:
				return "Music off at the wheel (no earbuds driving): %s" % whom
			return ("Music on at volume %d: %s" % [int(ev[3]), whom]) if int(ev[3]) > 0 else "Music off: %s" % whom
		"phone":
			var what: String = "left at a locker" if ev[3] == "leave" else "taken from the locker"
			var why := ""
			if ev[5] is Array and "left" in ev[5]:
				why = ", it is in a locker already"
			elif ev[5] is Array and "locker" in ev[5]:  # (a take: not the locker holding it, REALISM.md §8.5)
				why = ", not at a locker" if ev[3] == "leave" else ", not at the locker holding it"
			return ("Phone %s: %s" % [what, whom]) if ev[4] == "done" else "Phone not %s (refused%s): %s" % [what,
					why, whom]
		"held":
			var t := "Phone taken by %s until the end of the shift (of the next one worked, if taken off duty): %s" % [
					who.call(ev[3]), whom]
			if rung >= 0:
				t += ". " + LADDER[rung][0].capitalize() + ": " + LADDER[rung][1]
			return t
		"returned":
			return "Phone given back at the end of the shift: %s" % whom
		"missed":
			return "Missed %s from %s (not heard over the music): %s" % ["radio call" if ev.size() > 5 and ev[5] == "call"
					else "call", who.call(ev[4]), whom]
	return " ".join(ev.slice(1).map(func(x): return str(x)))
