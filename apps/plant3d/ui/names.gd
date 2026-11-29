## Player-facing names for the content's identifiers: a role, a person, a place, a room, a work or a value waited for
## is shown by its title, call name or words, never by its id (the trainee video's review, 2026-11-23: "maint_sup",
## "wo_cond_p2_fix", "ic toolbox", "(ic1)" on screen). Every panel that names one of them goes through here, and
## tests/test_ui_names.gd checks that no step, radio line or diagnosis row of the content shows a raw id.
extends RefCounted

## A room's words, without an article ("the " + room_words(r) reads as English).
const ROOM_WORDS := {
	"admin": "admin building", "camp_booth": "camp's gate booth", "camp_office": "camp office",
	"control_room": "control room", "field_office": "field operators' office", "gate_house": "gatehouse",
	"gym": "gym", "hse_office": "HSE office", "ic_shop": "I&C workshop", "kitchen": "kitchen", "lab": "laboratory",
	"laundry": "laundry", "lockers": "locker room", "maint_office": "maintenance office", "meeting": "meeting room",
	"mess": "mess", "offices": "offices", "prayer": "prayer room", "rec": "recreation room", "workshop": "workshop",
	"wtp_control": "WTP control room", "wtp_lockers": "WTP locker room",
}

## Places named on their own (the rest are named by their kind and room, or their zone).
const PLACE_WORDS := {
	"cr_stop": "the bus stop by the control building", "gate_stop": "the bus stop at the gate",
	"camp_stop": "the camp's bus stop", "bus_depot": "the bus depot", "store_counter": "the stores counter",
	"con_muster": "the contractors' muster point", "gate": "the site gate", "p_store": "the stores counter",
	"p_adm_lobby": "the admin building's lobby", "p_adm_n": "the path north of the admin building",
	"p_cpark": "the camp's car park", "p_rw_e": "the road east of the camp", "p_ws_in": "the I&C workshop's door",
	"p_cw_o": "the CW pump house", "p_gt_in": "the gas turbine hall", "p_st_20": "the turbine hall",
	"ic_toolbox": "the I&C toolbox in the workshop",
}

## A place's kind in words (with its article).
const KIND_WORDS := {
	"toolbox": "the toolbox", "table": "a table", "desk": "a desk", "seat": "a seat", "door": "the door",
	"stop": "the bus stop", "store": "the stores counter", "counter": "the counter", "muster": "the muster point",
	"depot": "the bus depot", "locker": "a locker", "bed": "a bed",
}

## A value waited for, in words ("Wait for …"): by its id with the equipment's letter or number taken out.
const WAIT_WORDS := {
	"cip_acid_ok": "the cleaning acid's strength and temperature in range",
	"cip_alk_ok": "the cleaning caustic's strength and temperature in range",
	"cip_idle": "the cleaning-in-place skid to be idle", "cip_idle_off": "the cleaning-in-place skid idle, its heater off",
	"cip_water": "the cleaning-in-place skid at its water rinse",
	"$_alive": "the transmitter's output above the failure current (3.7 mA)",
	"$_clear": "the leads and the clamp off the terminals",
	"$_loop_low": "less loop current at the cabinet than at the transmitter",
	"$_pv_apart": "the reading apart from transmitter 1's", "$_pv_high": "the reading higher than transmitter 1's",
	"$_pv_lo1": "the reading lower than transmitter 1's", "$_sensor_module_fail": "the sensor module reported failed",
	"$_terminal_block_wet": "water found on the terminal side",
	"$_vent_held": "the reading held far above the process (the impulse line blocked)",
	"$_spare_shelf": "the spare to be on the store's shelf (a delivery)",
	"$_wo_open": "the work order to be open (planned, not closed)",
	"cw_%_v_safe": "CW pump %'s discharge valve closed, its command off (safe to lock)",
	"fl%_clean": "filter %'s bed clean and back in service", "ft_bw_ok": "the filtered water tank filled for a backwash",
	"mb_%_air_ok": "mixed bed %'s air mix right", "mb_%_airrdy": "mixed bed % at its air mix",
	"mb_%_making": "mixed bed % making water in specification", "mb_%_rdy": "mixed bed % regenerated and ready",
	"mb_%_sb": "mixed bed % on standby", "mf_%_safe": "multimedia filter % stopped and still (safe to lock)",
	"ro_%_acid_cleaned": "RO % cleaned with acid and isolated", "ro_%_alk_cleaned": "RO % cleaned with caustic and isolated",
	"ro_%_hp": "RO %'s high-pressure pump", "ro_%_stopped": "RO % stopped",
}


## "Shift supervisor" → "shift supervisor", but "I&C technician", "HSE officer", "CW pump" keep their capitals.
static func lower_first(t: String) -> String:
	if t.length() < 2:
		return t.to_lower()
	var second := t.substr(1, 1)
	if second != second.to_lower() or not (second.to_upper() != second.to_lower()):
		return t           # an initialism (I&C, HSE, CW, RO): kept
	return t.substr(0, 1).to_lower() + t.substr(1)


static func room(r: String) -> String:
	if ROOM_WORDS.has(r):
		return ROOM_WORDS[r]
	if r.begins_with("room_"):
		return "room " + r.substr(5)
	return r.replace("_", " ")


## A role's title, lower case after a word ("the shift supervisor").
static func role(sm, rid: String) -> String:
	if sm != null and sm.roles.has(rid):
		return lower_first(String(sm.roles[rid]["title"]))
	return rid.replace("_", " ")


## A person's call name, or "you" for the trainee's null.
static func person(sm, pid) -> String:
	if pid == null:
		return "you"
	if sm != null and typeof(pid) == TYPE_STRING and sm.person_ix.has(pid):
		return String(sm.people[sm.person_ix[pid]]["call"])
	return str(pid)


## Whom a say or call goes to: a role ("the shift supervisor"), a person (their call) or everyone on the channel.
static func to(sm, x) -> String:
	if typeof(x) == TYPE_STRING and sm != null and sm.roles.has(x):
		return "the " + role(sm, x)
	if typeof(x) == TYPE_STRING and sm != null and sm.person_ix.has(x):
		return person(sm, x)
	return "everyone on the channel"


## A work by its title ("" work: "the job").
static func work(e, wid) -> String:
	if wid == null:
		return "the job"
	if e != null and e.m.work_ix.has(wid):
		return "\"%s\"" % String(e.m.works[e.m.work_ix[wid]]["title"])
	return str(wid).replace("_", " ")


## A place in words: its own name, a work place's code, or its kind in its room or zone.
static func place(sm, pid: String) -> String:
	if PLACE_WORDS.has(pid):
		return PLACE_WORDS[pid]
	if sm == null or not sm.pix.has(pid):
		return "the place marked on the map"
	var pl: Dictionary = sm.places[sm.pix[pid]]
	var kind: String = pl.get("kind", "")
	if kind == "work":
		return String(pl["kks"])
	if pid.begins_with("ws_bench"):
		return "a workbench in the I&C workshop"
	var r: String = pl.get("room", "")
	if r != "":
		var k: String = KIND_WORDS.get(kind, "a place")
		if kind == "door":
			return "the door of the " + room(r)
		return "%s in the %s" % [k, room(r)]
	if KIND_WORDS.has(kind) and kind != "door":
		return KIND_WORDS[kind]
	for z in pl.get("zones", []):
		var zt := _zone_title(sm, String(z))
		if zt != "":
			return "the " + lower_first(zt)
	return "the place marked on the map"


static func _zone_title(sm, zid: String) -> String:
	if sm == null or not sm.zone_ix.has(zid):
		return ""
	return String(sm.d["zones"][sm.zone_ix[zid]].get("title", ""))


## A value waited for in words, or "" when it has none here (the caller then says something general).
static func wait(value: String) -> String:
	if WAIT_WORDS.has(value):
		return WAIT_WORDS[value]
	var us := value.find("_")
	if us > 0:     # a job's alias (cpt2_…) as "$_…"
		var a: String = "$" + value.substr(us)
		if WAIT_WORDS.has(a):
			return WAIT_WORDS[a]
	# the equipment's letter (cw_a_…, mb_b_…) or number (fl3_…) as "%"
	var parts := value.split("_")
	for i in parts.size():
		var p: String = parts[i]
		var key := ""
		var mark := ""
		if p.length() == 1 and p != p.to_upper():
			mark = p.to_upper()
			parts[i] = "%"
			key = "_".join(parts)
			parts[i] = p
		elif p.length() > 2 and p.right(1).is_valid_int() and not p.left(p.length() - 1).is_valid_int():
			mark = p.right(1)
			parts[i] = p.left(p.length() - 1) + "%"
			key = "_".join(parts)
			parts[i] = p
		if key != "" and WAIT_WORDS.has(key):
			return String(WAIT_WORDS[key]).replace("%", mark)
	return ""
