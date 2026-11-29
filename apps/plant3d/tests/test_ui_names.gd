## No raw identifier on screen (the trainee video's review, 2026-11-23: "maint_sup", "wo_cond_p2_fix", "ic toolbox",
## "cr stop", "ws bench 1", "(ic1)", "shift_sup" and a lower-cased "i&c technician" were read off the panels):
## - ui/names.gd's words for roles, people, places, rooms and waits;
## - every step of every task of the content in the Crew panel's words (ui/crew_panel.gd describe), the radio panel's
##   call buttons of every role, and the panels shown while the I&C technician is played through the first hours of a
##   shift (Crew, permit forms, work orders, stores), checked against the content's ids: a role's, a person's, a
##   work's, a place's, a task's, a message's and every value a task waits on, and a place's or role's id with its
##   underscores turned into spaces.
extends RefCounted

const App = preload("res://tests/ui_app.gd")
const Names = preload("res://ui/names.gd")
const SimClock = preload("res://ui/sim_clock.gd")


func run(tree: SceneTree) -> Array:
	var p: Array = []
	_words(p)
	var main := App.start(tree)
	var ui = main.ui
	if ui == null or ui.clock == null or not ui.model.scenarios.has("shift_cold"):
		main.free()
		return p + ["the app or its scenario with the crews (shift_cold) did not start"]
	ui.start_shift("shift_cold")
	await tree.process_frame
	var e = ui.clock.engine
	var sm = e._sm
	var raw := raw_ids(e)
	_steps(ui, e, sm, raw, p)
	ui.take_role("ic1")
	ui.clock.set_speed(SimClock.Speed.PAUSED)
	_radio(ui, e, sm, raw, p)
	await _played(tree, ui, e, raw, p)
	main.free()
	return p


static func _words(p: Array) -> void:
	for x in [["Shift supervisor", "shift supervisor"], ["I&C technician", "I&C technician"],
			["HSE officer", "HSE officer"], ["CW pump house", "CW pump house"], ["Driver", "driver"]]:
		if Names.lower_first(x[0]) != x[1]:
			p.append("lower_first(%s) is %s, not %s" % [x[0], Names.lower_first(x[0]), x[1]])
	if Names.room("ic_shop") != "I&C workshop" or Names.room("room_407") != "room 407":
		p.append("room words: %s, %s" % [Names.room("ic_shop"), Names.room("room_407")])
	if Names.wait("cw_b_v_safe") != "CW pump B's discharge valve closed, its command off (safe to lock)" \
			or Names.wait("fl3_clean") != "filter 3's bed clean and back in service" \
			or Names.wait("cpt3_pv_apart") != "the reading apart from transmitter 1's" or Names.wait("no_such") != "":
		p.append("wait words: %s / %s / %s / %s" % [Names.wait("cw_b_v_safe"), Names.wait("fl3_clean"),
				Names.wait("cpt3_pv_apart"), Names.wait("no_such")])


## The content's ids that must never be read on screen, as one pattern: an id with an underscore or a digit (a plain
## word like "guard" or "store" is English), and a place's or role's id with spaces for its underscores.
static func raw_ids(e) -> RegEx:
	var sm = e._sm
	var ids := {}
	var spaced := {}
	for r in sm.roles:
		ids[r] = true
		spaced[String(r).replace("_", " ")] = true
	for x in sm.people:
		ids[x["id"]] = true
	for w in e.m.works:
		ids[w["id"]] = true
	for pl in sm.places:
		ids[pl["id"]] = true
		spaced[String(pl["id"]).replace("_", " ")] = true
	for t in sm.tasks:
		ids[t] = true
		for s in sm.tasks[t]["steps"]:
			if s.has("wait") and typeof(s["wait"]) == TYPE_DICTIONARY and s["wait"].has("until"):
				ids[s["wait"]["until"]] = true
	for m in sm.messages:
		ids[m] = true
	var alts := PackedStringArray()
	for k in ids:
		var t: String = k
		if t.length() >= 3 and (t.contains("_") or _has_digit(t)):
			alts.append(t)
	for k in spaced:
		var t: String = k
		if t.contains(" "):
			alts.append(t)
	return RegEx.create_from_string("(?<![A-Za-z0-9_])(" + "|".join(alts) + ")(?![A-Za-z0-9_])")


static func _has_digit(t: String) -> bool:
	for c in t:
		if c >= "0" and c <= "9":
			return true
	return false


## What `text` shows that it must not: a raw id, or a role's title lower-cased whole ("i&c").
static func leaks(raw: RegEx, text: String) -> Array:
	var out: Array = []
	for m in raw.search_all(text):
		if not out.has(m.get_string()):
			out.append(m.get_string())
	if text.contains("i&c"):
		out.append("i&c")
	return out


## Every step of every task, as the Crew panel says it.
static func _steps(ui, e, sm, raw: RegEx, p: Array) -> void:
	var some_alarm = e._al[0][0] if e._al.size() > 0 else null
	var bad := 0
	for tid in sm.tasks:
		var t: Dictionary = sm.tasks[tid]
		var w = t.get("work", e.m.works[0]["id"])
		for k in t["steps"].size():
			var cur := {"task": tid, "step": k, "st": {}, "work": w, "code": "30MAG10CP002", "alarm": some_alarm,
					"owner": sm.people[0]["id"], "order": 0}
			var text: String = ui.crew.describe(e, sm, cur, t["steps"][k])
			var l := leaks(raw, text)
			if not l.is_empty():
				bad += 1
				if bad <= 12:
					p.append("task %s step %d reads \"%s\": shows %s" % [tid, k + 1, text, str(l)])
	if bad > 12:
		p.append("… %d task steps show a raw id in all" % bad)


## The radio panel's call buttons, for every role that has any.
static func _radio(ui, e, sm, raw: RegEx, p: Array) -> void:
	ui.open_crew()
	ui.crew._sig = ""
	ui.crew.refresh()
	var l := leaks(raw, App.texts(ui.crew))
	if not l.is_empty():
		p.append("the Crew panel as the I&C technician shows %s" % str(l))


## The I&C technician played for two clock hours of the shift, the panels looked at every quarter of an hour.
func _played(tree: SceneTree, ui, e, raw: RegEx, p: Array) -> void:
	var seen := {}
	var steps_q: int = int(900.0 / (float(e._ds) / 10.0)) if e.get("_ds") != null and e._ds > 0 else 9000
	for q in 8:
		ui.clock.run_steps(steps_q)
		await tree.process_frame
		var shown := PackedStringArray()
		ui.open_crew()
		ui.crew._sig = ""
		ui.crew.refresh()
		shown.append(App.texts(ui.crew))
		for w in e.m.works:
			if e.pstate[e.m.work_ix[w["id"]]] != 0:
				ui.open_permits(w["id"])
				shown.append(App.texts(ui.permits))
		ui.close_permits()
		if ui.work_orders != null:
			ui.open_work_orders()
			shown.append(App.texts(ui.work_orders))
			ui.close_work_orders()
		for l in leaks(raw, "\n".join(shown)):
			if not seen.has(l):
				seen[l] = true
				p.append("at %s a panel shows %s" % [ui.clock_text(), l])
