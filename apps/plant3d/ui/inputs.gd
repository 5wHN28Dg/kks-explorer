## The trainee's inputs to the plant, one path (docs/plant3d/MULTIPLAYER.md §3.1, milestone MP1): every input the app
## makes (a panel's button, the card, the walker's arrivals and zones, the instructor) goes through send(), in the
## trace form [kind, …] of docs/PLANT3D.md §12 and §17.6, without its step or slot. Alone, the input is queued in the
## run's engine at once and takes effect in the engine's next step, as it always has (send() returns that step). In a
## session (MP2), `sink` takes it to the session, which sends it to the host; every player's engine gets it with the
## commit that schedules it, with this player's slot, and send() returns -1 (not known yet).
## tests/test_plant3d_inputs.py checks that nothing in the app makes an input any other way.
extends RefCounted

var clock               # ui/sim_clock.gd: its engine is the run's (a restart or a loaded save replaces it)
var slot := 0           # this player's slot (§17.13): 0 alone
var sink := Callable()  # a session's: takes the input ([kind, …]); unset, the engine directly


## The step the input takes effect in (alone), or -1 when a session decides it.
func send(item: Array) -> int:
	if sink.is_valid():
		sink.call(item)
		return -1
	var e = clock.engine
	if e == null:
		return -1
	var n: int = e.step_no + 1
	e.apply_input([n] + item + ([slot] if e.st_session else []))
	return n


## A saved run's input, with its step as it was saved, given to `fresh`: an engine of its own that makes a saved run
## again (ui/run_migrate.gd, a save of another build), never the run's engine (that one gets the run made again whole,
## as a loaded save).
static func replay(fresh, item: Array) -> void:
	fresh.apply_input(item.duplicate(true))


## The person this player plays (§17.4), -1 in free mode or without staff.
func person() -> int:
	var e = clock.engine if clock != null else null
	if e == null or e._sm == null:
		return -1
	return e.trainee(slot)


# the inputs, by kind (§12, §17.6)

## An op; with where and person a version 2 op (§17.1).
func op(kks: String, do: String, value = null, trip = null, where = null, person_id = null) -> int:
	return send(["op", kks, do, value, trip, where, person_id] if where != null or person_id != null \
			else ["op", kks, do, value, trip])


func ack(alarm: String) -> int:
	return send(["ack", alarm])


func shelve(alarm: String, seconds: float) -> int:
	return send(["shelve", alarm, seconds])


func unshelve(alarm: String) -> int:
	return send(["unshelve", alarm])


## The instructor's weather (REALISM.md §5.1): the kind from the next step; the seeded chain goes on from it at the
## next hour, a script at its next entry.
func weather(kind: String) -> int:
	return send(["weather", kind])


## The instructor's fault and repair (§7.8, §15.5).
## A trainer's fault; with `cause`, that hidden cause of it (REALISM.md §2.6: the instructor names it, no draw).
func fault(fid: String, cause := "") -> int:
	return send(["fault", fid, cause] if cause != "" else ["fault", fid])


func repair(fid: String) -> int:
	return send(["repair", fid])


## The trainee's repair under a work's permit (§15.5).
func repair_under(fid: String, work: String, person_id) -> int:
	return send(["repair", fid, work, person_id])


func permit(work: String, action: String, person_id) -> int:
	return send(["permit", work, action, person_id])


## A job safety analysis (REALISM.md §8.6): the hazards and controls picked from the plant's hse.json.
func jsa(work: String, hazards: Array, controls: Array, person_id) -> int:
	return send(["jsa", work, hazards, controls, person_id])


## A toolbox talk (REALISM.md §8.6): its points, hazards of the library, given by the player.
func talk(work: String, points: Array, person_id) -> int:
	return send(["talk", work, points, person_id])
## A work order's action (REALISM.md §2.20): notify, plan, schedule, complete, close or cancel, with its data.
func work_order(work: String, action: String, person_id, data: Array) -> int:
	return send(["wo", work, action, person_id, data])


## Parts drawn from the stores against a work (REALISM.md §2.23): the part the person wrote on the request.
func issue(part: String, qty: int, work: String, person_id) -> int:
	return send(["issue", part, qty, work, person_id])


## A part issued against a work and not fitted handed back over the counter (REALISM.md §2.26).
func return_part(part: String, qty: int, work: String, person_id) -> int:
	return send(["return_part", part, qty, work, person_id])


## A purchase order for a part (REALISM.md §2.23).
func order(part: String, qty: int, person_id) -> int:
	return send(["order", part, qty, person_id])


func lock(work: String, point: int, person_id) -> int:
	return send(["lock", work, point, person_id])


func unlock(work: String, point: int, person_id) -> int:
	return send(["unlock", work, point, person_id])


## A lock removed by authority (§15.1), naming whose.
func remove_lock(work: String, point: int, person_id, reason: String, owner) -> int:
	return send(["remove_lock", work, point, person_id, reason, owner])


func role(person_id: String) -> int:
	return send(["role", person_id])


func task_ack() -> int:
	return send(["task_ack"])


func arrive(place: String) -> int:
	return send(["arrive", place])


func leave(place: String) -> int:
	return send(["leave", place])


func read(code: String, value: float, meter := "") -> int:
	return send(["read", code, value, meter] if meter != "" else ["read", code, value])


## A tool taken (1) or put back (0) at the person's place (REALISM.md §2.3).
func tool(item: String, take: int, person_id) -> int:
	return send(["tool", item, take, person_id])


## A hand action at a piece of equipment (REALISM.md §2.4): the tool in hand (null: bare hands), a value or null.
func hand(kks: String, action: String, tool_id, value, person_id) -> int:
	return send(["hand", kks, action, tool_id, value, person_id])


func say(message: String, to: String) -> int:
	return send(["say", message, to])


func pick(index: int) -> int:
	return send(["pick", index])


func radio_call(role_id: String, task: String, work = null) -> int:
	return send(["call", role_id, task, work])


## A pick of an option at a discussion's point (REALISM.md §6.3.1).
func discuss(discussion: String, point: String, option: String) -> int:
	return send(["discuss", discussion, point, option])


## A jump to the next HH:MM, then `days` clock days on (REALISM.md §2.23: 0 to 30; 0 is §17.6's jump).
func jump(hhmm: String, days := 0) -> int:
	return send(["jump", hhmm] if days == 0 else ["jump", hhmm, days])


func ppe(item: String, on: int) -> int:
	return send(["ppe", item, on])


## The player's music (REALISM.md §8.5): a whole volume 0–100, 0 off.
func audio(volume: int) -> int:
	return send(["audio", clampi(volume, 0, 100)])


## The player's phone left at a locker ("leave") or taken again ("take"): sent at a locker only, as the PPE is.
func phone(what: String) -> int:
	return send(["phone", what])


func zone(zone_id: String, how: String) -> int:
	return send(["zone", zone_id, how])


## A rider stepping into a lift's cab or out of it (PLANT3D §20.3): the person played, or null in free mode.
func board(lift: String, person_id) -> int:
	return send(["board", lift, person_id])


func alight(lift: String, person_id) -> int:
	return send(["alight", lift, person_id])


## The trainee's person gets on a vehicle standing at their stop (PLANT3D §21.4).
func get_on(vehicle: String) -> int:
	return send(["get_on", vehicle])


## The trainee as a vehicle's driver (PLANT3D §21.16): "wheel", "go", "auto", or "stop" at a stop or depot place.
func drive(vehicle: String, action: String, place := "") -> int:
	return send(["drive", vehicle, action, place] if action == "stop" else ["drive", vehicle, action])


func stop_act(person_id: String) -> int:
	return send(["stop", person_id])
