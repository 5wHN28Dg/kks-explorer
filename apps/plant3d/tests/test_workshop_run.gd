## The Workshop's run and views (docs/plant3d/WORKSHOP.md §3 "Run it" and "See inside", §6, §7; milestone K3), in the
## app as the trainee gets it, on the pressure transmitter:
## - the scene carries its bench model; the Workshop loads it into the plant's engine (sim/bench_model.gd);
## - the loop supply on, the applied pressure set: the isolating diaphragm moves by its travel × the model's value,
##   the display shows the damped reading and the current, the terminals the current, the impulse line's particles
##   move and the sensor's colour follows its pressure: every channel reads the model's value (§1);
## - the faults: over-range holds 20.5 mA and alarms, a blocked impulse line holds what was trapped, an open loop
##   takes the current to 0 and the display dark; each repaired from the same button;
## - a command the machine's state doesn't take is refused with a sentence; the transmitter runs taken apart;
## - every component is drawn with ws_lit (glass see-through with ws_xray, so the display reads through its window); X-ray swaps the outer parts to ws_xray and back; the cutaway and the
##   section set the planes and give the solid components' materials ws_cap as their next pass (the cut faces), not
##   the thin window's; the machine's first frame drew the cap pass, the flow and the labels (pipelines, §7.1), and
##   the plant's early warm-up holds ws_lit, ws_cap and ws_flow, and waits while the Workshop shows;
## - the builder refuses a bench binding to an anim or a flow path the generator doesn't make.
extends RefCounted

const App = preload("res://tests/ui_app.gd")
const WB = preload("res://builder/workshop_build.gd")
const Views = preload("res://workshop/views.gd")
const Explode = preload("res://workshop/explode.gd")
const BenchModel = preload("res://sim/bench_model.gd")
const BenchView = preload("res://workshop/bench_view.gd")

## A clock that gives one value (bench_view's free rotor).
class OneValue:
	var x := 0.0
	func loaded() -> bool:
		return true
	func val(_n: String) -> float:
		return x
	func now(_n: String) -> float:
		return x

class Comps:
	var comps := {}

## Counts the engine's errors that name a MultiMesh's buffer (the warm-up's duplicated MultiMeshes logged them).
class BufferErrors extends Logger:
	var count := 0
	func _log_error(_function: String, _file: String, _line: int, code: String, rationale: String,
			_editor_notify: bool, _error_type: int, _script_backtraces: Array[ScriptBacktrace]) -> void:
		if (code + rationale).contains("set a buffer on a Multimesh"):
			count += 1

var p: Array = []

func check(ok: bool, what: String) -> void:
	if not ok:
		p.append(what)

func run(tree: SceneTree) -> Array:
	_join()
	_planes_math()
	_loader_refuses()
	_free_rotor()
	_fault_without_repair()
	_logs_bounded()
	var buf_errors := BufferErrors.new()
	OS.add_logger(buf_errors)
	var main := App.start(tree)
	if main.ui == null or main.workshop == null:
		OS.remove_logger(buf_errors)
		main.free()
		return p + ["the app did not start with its Workshop"]
	await tree.process_frame
	var ws = main.workshop
	ws.warm_slice_us = 300   # (small: the material pass is cut into many slices, each checked below)
	# the Workshop opened before the plant's warm-up comes due: the warm-up waits until it closes (its meshes' pipelines
	# are made on the main thread as they enter the plant's world: a hitch in the Workshop's frames, K4a)
	for i in 600:
		if ws._warming:
			break
		await tree.process_frame
	check(ws._warming and ws._warm == null, "the plant's warm-up started and is not yet due")
	ws.open("pressure_transmitter")
	if await _wait_shown(tree, ws):
		for i in int((ws.WARM_UP_S + 1.0) * 60):
			await tree.process_frame
		check(ws._warm == null, "the plant's warm-up waits while the Workshop shows")
	else:
		check(false, "the transmitter's Workshop showed before the warm-up")
	ws.close()
	for i in 900:
		if ws.warmed:
			break
		await tree.process_frame
	if ws._warm != null:
		var shaders := {}
		for c in ws._warm.get_children():
			if c is GeometryInstance3D and c.material_override is ShaderMaterial:
				shaders[(c.material_override as ShaderMaterial).shader.resource_path.get_file()] = true
		for want in ["ws_xray.gdshader", "ws_lit.gdshader", "ws_cap.gdshader", "ws_flow.gdshader"]:
			check(shaders.has(want), "the plant's early warm-up holds %s (%s)" % [want, str(shaders.keys())])
		# every kind's own machine in the Workshop's materials (K3's first entry compiled them in its first frame)
		for i in 900:
			if ws.kinds_warmed:
				break
			await tree.process_frame
		for k in ws.kinds():
			check(ws._warm_kinds_done.has(k), "the plant's early warm-up held %s's machine (%s)" % [k, str(ws._warm_kinds_done)])
		# spread over frames (the steam turbine's done in one frame made a 0.7 s plant frame on the Note 9): its script
		# work in slices of about WARM_SLICE_US, its pieces into the plant's world WARM_PER_FRAME at most a frame
		check(ws.warm_pieces > 12 and ws.warm_most_added > 0 and ws.warm_most_added <= 12 and
			ws.warm_batches >= ceili(float(ws.warm_pieces) / 12.0),
			"the warm-up adds at most 12 pieces a frame (%d of a kind's %d, in %d frames)" % [ws.warm_most_added,
				ws.warm_pieces, ws.warm_batches])
		check(ws.warm_on_thread, "each kind's scene is instanced on a worker thread")
		var at: Array = ws.warm_up_at
		var distinct := {}
		for f in at:
			distinct[f] = true
		check(at.size() >= 7 and distinct.size() == at.size(),
			"the ghost's and K3's warm pieces entered one a frame (frames %s)" % str(at))
		check(ws.warm_slices > 1 and ws.warm_slice_us_max > 0 and ws.warm_slice_us_max < 5000,
			"the warm-up's material pass cut into slices of about %d us: %d cuts, the longest %d us" % [ws.warm_slice_us,
				ws.warm_slices, ws.warm_slice_us_max])
		check(buf_errors.count == 0, "the warm-up's MultiMeshes are made without a buffer error (%d)" % buf_errors.count)
	else:
		check(false, "the plant's early warm-up ran")
	OS.remove_logger(buf_errors)
	ws.open("pressure_transmitter")
	if not await _wait_shown(tree, ws):
		main.free()
		return p + ["the transmitter's Workshop did not show"]
	check(ws.bench.loaded(), "the transmitter's bench model loads: %s" % ws.bench.error)
	if not ws.bench.loaded():
		main.free()
		return p
	_materials(ws)
	_views(ws)
	await _running(ws)
	_panel(ws)
	# the step words on a canvas layer of their own (in the panels' layer they cost ~2 draw calls a letter: the pile's
	# view drew ~510 against §8's 300), shown with the Workshop and hidden when it closes
	var sl = ws.panels.step_label
	check(sl.get_parent() is CanvasLayer and sl.get_parent() != ws, "the step words are on a canvas layer of their own")
	await tree.process_frame
	check(ws.panels.step_layer.visible, "the step words' layer shows with the Workshop")
	ws.close()
	await ws.left
	await tree.process_frame
	check(not ws.panels.step_layer.visible, "the step words' layer hides when the Workshop closes")
	await _turbine(tree, ws)
	await _gas_turbine(tree, ws)
	await _walks(tree, ws)
	main.free()
	return p

## The steam turbine on its bench (K4b, WORKSHOP.md §6.3): rolled by the plant's sequence, its rotor turning the way
## the blades are made for, its valves open, its steam's pressure and temperature falling stage by stage in the heat
## and pressure colours, the flow along its paths, the blade-pass tone rising with speed; tripped.
func _turbine(tree: SceneTree, ws) -> void:
	ws.open("steam_turbine")
	if not await _wait_shown(tree, ws):
		check(false, "the steam turbine's Workshop did not show")
		return
	var c = ws.bench
	check(c.loaded(), "the turbine's bench model loads: %s" % c.error)
	if not c.loaded():
		return
	var bv = ws.bench_view
	var anims := {}
	for a in bv.anims:
		anims[a.at] = a
	check(anims.has("rotor") and anims.rotor.kind == "rotate" and anims.rotor.travel == 0.0, "the rotor turns freely")
	for v in ["stop_l", "stop_r", "ctrl_l", "ctrl_r"]:
		check(anims.has(v) and anims[v].kind == "translate" and anims[v].travel > 0.0, "%s moves on its stem" % v)
	for f in ["inlet_l", "inlet_r", "blades_0", "blades_3", "exhaust"]:
		check(ws.views.flow_ids().has(f), "the flow path %s is drawn" % f)
	var ssz: float = (ws.views._flows["blades_0"].mat as ShaderMaterial).get_shader_parameter("size")
	check(ssz > 0.01 and ssz < 0.04 and is_equal_approx(ssz, Views.flow_size(ws.machine.get_meta("box", AABB()))),
		"the steam turbine's particles grow with its box (%.4f m)" % ssz)
	# the turbine's own words in the panel: its commands and the bench's other ops, its two steam sliders
	var rp = ws.panels.run_panel
	ws.panels.show_run(true)
	rp.tick()
	for n in ["run_turbine_roll", "run_turbine_stop", "set_p_supply", "set_t_set", "set_bias"]:
		check(rp.find_child(n, true, false) != null, "the turbine's Run panel has %s" % n)
	check(rp.legend_box.find_child("legend_bar", true, false) != null, "and the colours' legend")
	# a Roll given while the bench is paused (not yet stepped) already counts as running: nothing is opened meanwhile
	c.paused = true
	ws.run_command("rotor", "roll")
	check(c.machine_state("turbine") == "standstill" and ws.bench_running(), "a Roll given while paused counts as running")
	ws.note = ""
	ws.set_slider(0.5)
	check(ws.s == 0.0 and ws.note == ws.running_why(), "and the slider is refused meanwhile: %s" % ws.note)
	check(not ws.start_guide("disassemble"), "and the steps")
	c.paused = false
	ws.restart_bench()
	check(not ws.bench_running(), "Restart the bench: at rest again")
	# laid out to be assembled, it doesn't roll: its loose parts are apart (only the lagging may be off)
	check(ws.start_guide("assemble", "pile"), "the turbine laid out in a pile")
	ws.run_command("rotor", "roll")
	_go(ws, 0.3)
	check(ws.run_note != "" and c.machine_state("turbine") == "standstill", "Roll refused with its parts loose: %s" % ws.run_note)
	ws.reset()
	ws.run_note = ""
	# rolled: the rotor turns the way the blades are made for (right-handed about the steam's way back, +y)
	c.speed = 1.0
	var r0: Basis = (ws.comps["rotor"] as Node3D).transform.basis
	ws.run_command("rotor", "roll")
	_go(ws, 30.0)
	check(c.machine_state("turbine") == "roll" and c.now("rpm") > 100.0, "Roll runs it up: %s at %.0f rpm" % [c.machine_state("turbine"), c.now("rpm")])
	check(c.now("stop_pos") > 0.99, "the stop valves open")
	# the generator makes the blades for a rotor turning right-handed about ST_TURN, the way back against the steam
	# (kit/parts_machines.gd): the anim's axis points against the blade path's flow, and the speed turns it forwards
	var bp: PackedVector3Array = (ws.views._flows["blades_0"].mat as ShaderMaterial).get_shader_parameter("pts")
	var steam_way: Vector3 = (bp[bp.size() - 1] - bp[0]).normalized()
	check(anims.rotor.axis.dot(-steam_way) > 0.99 and anims.rotor.scale > 0.0,
		"the rotor's anim turns it about the axis against the steam's way, forwards (%s, %s)" % [anims.rotor.axis, steam_way])
	var a1: float = float(anims.rotor.get("angle", 0.0))
	bv.draw(0.002)   # (a step short enough not to alias: at 800 rpm 13 revolutions a second)
	var da := wrapf(float(anims.rotor.get("angle", 0.0)) - a1, -PI, PI)
	check(da > 0.0 and da < 1.0, "the rotor turns right-handed about that axis, as the blades are made for (%.4f rad)" % da)
	# at speed it is drawn no faster than MAX_DRAWN_RPS (a frame at 30 fps turns it less than half a blade's pitch)
	c.speed = 2.0   # (at the Run panel's fastest: drawn per second of the screen, the bench's 2 s in it)
	var a2: float = float(anims.rotor.get("angle", 0.0))
	bv.draw(2.0 / 30.0)
	c.speed = 1.0
	var db := wrapf(float(anims.rotor.get("angle", 0.0)) - a2, -PI, PI)
	check(db > 0.0 and db <= TAU * bv.MAX_DRAWN_RPS / 30.0 + 1e-6 and db < PI / 34.0,
		"at %.0f rpm the rotor is drawn turning forwards, slower than its blades alias (%.4f rad a frame)" % [c.now("rpm"), db])
	check(not (ws.comps["rotor"] as Node3D).transform.basis.is_equal_approx(r0), "the rotor's node turned")
	# the steam's pressure and temperature fall along the path
	var ok: bool = c.now("p_first") < c.now("p_supply")
	for k in range(1, 9):
		ok = ok and c.now("p%d" % k) < (c.now("p_first") if k == 1 else c.now("p%d" % (k - 1)))
		ok = ok and c.now("t%d" % k) < (c.now("inlet_t") if k == 1 else c.now("t%d" % (k - 1)))
	check(ok, "the pressure and the temperature fall stage by stage")
	# heat on: the rows' colours from their stages' temperatures; pressure alone: from their pressures
	ws.views.heat_on = true
	ws.views.pressure_on = false
	_go(ws, 0.1)
	check(bv.shown_ramps.has("mrow_1") and bv.shown_ramps.mrow_1.legend == "heat" and bv.legend_shown() == "heat", "Heat colours the rows")
	_channels(ws, "heat")
	ws.views.heat_on = false
	ws.views.pressure_on = true
	_go(ws, 0.1)
	check(bv.shown_ramps.mrow_1.legend == "pressure" and bv.legend_shown() == "pressure", "Pressure colours them by pressure")
	_channels(ws, "pressure")
	ws.views.heat_on = false
	ws.views.pressure_on = false
	_go(ws, 0.1)
	check(bv.shown_ramps.is_empty() and not ws.views._ramped.has("mrow_1"), "with both off the rows are their own colour")
	ws.views.heat_on = true
	ws.views.pressure_on = true
	# the flow's particles run along the blade path
	var fl: Dictionary = ws.views._flows["blades_0"]
	var ph1: float = fl.phase
	_go(ws, 0.3)
	check(fl.phase != ph1 and (fl.mat as ShaderMaterial).get_shader_parameter("density") > 0.0, "the steam's particles move along the blades")
	# the blade-pass tone rises with the speed
	var snd: Array = bv.sounds.filter(func(x): return x.id == "blade_pass")
	check(snd.size() == 1, "the rotor's blade-pass sound is bound")
	if snd.size() == 1:
		var p1: float = bv.level(snd[0].pitch)
		_go(ws, 10.0)
		check(bv.level(snd[0].pitch) > p1 and bv.level(snd[0].gain) > 0.0, "its pitch rises with the speed (%.3f -> %.3f)" % [p1, bv.level(snd[0].pitch)])
	# tripped by a rub: the stop valves shut
	ws.toggle_fault("rub")
	_go(ws, 4.0)
	check(c.machine_state("turbine") == "trip" and c.now("stop_pos") < 0.01, "a rub trips it and the stop valves shut: %s" % c.machine_state("turbine"))
	# tripped but still coasting down: not opened up until the rotor has come to rest
	check(c.now("rpm") > 100.0, "the tripped rotor still turns: %.0f rpm" % c.now("rpm"))
	_refused_running(ws, "the coasting turbine", "lagging_upper")
	check(ws.running_why().contains("turning gear") and not ws.open_running("lagging_upper"),
		"a turning machine: nothing is opened, until standstill on its turning gear: %s" % ws.running_why())
	for i in 600:
		if c.machine_state("turbine") == "standstill":
			break
		_go(ws, 1.0)
	check(c.machine_state("turbine") == "standstill" and not ws.bench_running(), "the rotor comes to rest on its turning gear: %s at %.1f rpm" % [c.machine_state("turbine"), c.now("rpm")])
	ws.note = ""
	ws.set_slider(0.5)
	check(ws.s == 0.5 and ws.note == "", "at rest, it is taken apart again: %s" % ws.note)
	ws.set_slider(0.0)
	check(ws.start_guide("disassemble"), "and taken apart step by step")
	ws.reset()
	ws.close()
	await ws.left

## The gas turbine on its bench (K5b, WORKSHOP.md §6.7): started by the plant's sequence (cranked by the SFC, the
## purge, ignition, the run-up), its rotor turning the way its blades are made for, the air's pressure rising through
## the compressor and the gas's falling through the turbine in the heat and pressure colours, the flame in the cans,
## the flow along the gas path, the compressor's blade-pass tone and the combustion's roar; tripped by a flame-out
## and opened again only once at rest.
func _gas_turbine(tree: SceneTree, ws) -> void:
	ws.open("gas_turbine")
	if not await _wait_shown(tree, ws):
		check(false, "the gas turbine's Workshop did not show")
		return
	var c = ws.bench
	check(c.loaded(), "the gas turbine's bench model loads: %s" % c.error)
	if not c.loaded():
		return
	var bv = ws.bench_view
	var anims := {}
	for a in bv.anims:
		anims[a.at] = a
	check(anims.has("rotor") and anims.rotor.kind == "rotate" and anims.rotor.travel == 0.0, "the gas turbine's rotor turns freely")
	for f in ["air_in", "comp_0", "comp_3", "fuel_0", "fuel_1", "flame_0", "flame_2", "turb_0", "exhaust_1"]:
		check(ws.views.flow_ids().has(f), "the flow path %s is drawn" % f)
	var fsz: float = (ws.views._flows["comp_0"].mat as ShaderMaterial).get_shader_parameter("size")
	# a frame's drawing asks once whether the machine stands assembled (each ask works out every part's offset: asked
	# for each of 16 flows it cost the Note 9 its frame rate in K5b's first run), and writes no unchanged colour
	_go(ws, 0.1)
	var asks0: int = ws.assembled_asks
	var writes0: int = ws.views.ramp_writes
	bv.draw(0.0)
	check(ws.assembled_asks - asks0 == 1, "the gas turbine's frame asks once whether it stands assembled (%d)" % (ws.assembled_asks - asks0))
	check(ws.views.ramp_writes == writes0, "and with nothing changed writes no colour again (%d)" % (ws.views.ramp_writes - writes0))
	check(fsz > 0.04 and fsz <= 0.05, "the gas turbine's particles are sized to be seen on its 25 m (%.3f m)" % fsz)
	var rp = ws.panels.run_panel
	ws.panels.show_run(true)
	rp.tick()
	for n in ["run_turbine_start", "run_turbine_stop", "set_ambient_t", "set_bias", "set_load_sp"]:
		check(rp.find_child(n, true, false) != null, "the gas turbine's Run panel has %s" % n)
	# taken apart, it doesn't start: a gas turbine runs only closed
	check(ws.start_guide("assemble", "pile"), "the gas turbine laid out in a pile")
	ws.run_command("rotor", "start")
	_go(ws, 0.3)
	check(ws.run_note != "" and c.machine_state("turbine") == "standstill", "Start refused with its parts loose: %s" % ws.run_note)
	ws.reset()
	ws.run_note = ""
	c.speed = 1.0
	ws.run_command("rotor", "start")
	_go(ws, 30.0)
	check(c.machine_state("turbine") == "crank" and c.now("rpm") > 100.0 and c.now("sfc_on") == 1.0,
		"Start: the SFC cranks it: %s at %.0f rpm" % [c.machine_state("turbine"), c.now("rpm")])
	# the generator makes the blades for a rotor turning right-handed about GT_TURN, the air's way (+y): the anim's
	# axis points along the compressor's flow, and the speed turns it forwards
	var cp: PackedVector3Array = (ws.views._flows["comp_0"].mat as ShaderMaterial).get_shader_parameter("pts")
	var air_way: Vector3 = (cp[cp.size() - 1] - cp[0]).normalized()
	check(anims.rotor.axis.dot(air_way) > 0.99 and anims.rotor.scale > 0.0,
		"the rotor's anim turns it about the air's way, forwards (%s, %s)" % [anims.rotor.axis, air_way])
	var a1: float = float(anims.rotor.get("angle", 0.0))
	bv.draw(0.002)
	var da := wrapf(float(anims.rotor.get("angle", 0.0)) - a1, -PI, PI)
	check(da > 0.0 and da < 1.0, "the gas turbine's rotor turns right-handed about it (%.4f rad)" % da)
	# the purge, the coast to ignition speed, the flame
	for i in 700:
		if c.machine_state("turbine") in ["accel", "accel_sfc_off", "fsnl"]:
			break
		_go(ws, 1.0)
	check(c.now("flame") == 1.0 and c.machine_state("turbine") == "accel", "purged, ignited and accelerating: %s" % c.machine_state("turbine"))
	_go(ws, 60.0)
	# the air's pressure and temperature rise through the compressor, the gas's fall through the turbine
	var ok: bool = c.now("c_p1") > c.now("p_amb") and c.now("c_t1") > c.now("ambient_t")
	for k in range(2, 9):
		ok = ok and c.now("c_p%d" % k) > c.now("c_p%d" % (k - 1)) and c.now("c_t%d" % k) > c.now("c_t%d" % (k - 1))
	check(ok, "the air's pressure and temperature rise stage by stage")
	ok = c.now("tit") > c.now("c_t8") and c.now("t_t1") < c.now("tit") and c.now("t_p1") < c.now("cpd")
	for k in range(2, 4):
		ok = ok and c.now("t_t%d" % k) < c.now("t_t%d" % (k - 1)) and c.now("t_p%d" % k) < c.now("t_p%d" % (k - 1))
	check(ok, "the gas's fall stage by stage from the flame (%.0f °C)" % c.now("tit"))
	ws.views.heat_on = true
	ws.views.pressure_on = false
	_go(ws, 0.1)
	check(bv.shown_ramps.has("liner_01") and bv.shown_ramps.liner_01.legend == "heat" and bv.legend_shown() == "heat", "Heat colours the liners")
	_channels(ws, "gas turbine heat")
	ws.views.heat_on = false
	ws.views.pressure_on = true
	_go(ws, 0.1)
	check(bv.shown_ramps.tbucket1.legend == "pressure" and bv.legend_shown() == "pressure", "Pressure colours the buckets by pressure")
	_channels(ws, "gas turbine pressure")
	ws.views.heat_on = true
	# the flame's particles burn along the liners, the fuel's run down to the nozzles
	for f in ["flame_0", "fuel_0", "comp_0", "turb_0"]:
		var fl: Dictionary = ws.views._flows[f]
		var ph1: float = fl.phase
		_go(ws, 0.3)
		check(fl.phase != ph1 and (fl.mat as ShaderMaterial).get_shader_parameter("density") > 0.0, "the particles move along %s" % f)
	# the compressor's tone rises with the speed, the combustion roars while it burns
	var snd: Array = bv.sounds.filter(func(x): return x.id == "compressor_pass")
	var roar: Array = bv.sounds.filter(func(x): return x.id == "combustion")
	check(snd.size() == 1 and roar.size() == 1, "the compressor's and the combustion's sounds are bound")
	if snd.size() == 1 and roar.size() == 1:
		var p1: float = bv.level(snd[0].pitch)
		_go(ws, 10.0)
		check(bv.level(snd[0].pitch) > p1 and bv.level(roar[0].gain) > 0.0, "its pitch rises with the speed, the flame roars (%.3f -> %.3f)" % [p1, bv.level(snd[0].pitch)])
	# a flame-out trips it: the fuel off, the flame gone
	ws.toggle_fault("flameout")
	_go(ws, 4.0)
	check(c.machine_state("turbine") == "trip" and c.now("fuel_flow") == 0.0, "a flame-out trips it, the fuel off: %s" % c.machine_state("turbine"))
	if roar.size() == 1:
		check(bv.level(roar[0].gain) == 0.0, "and the roar stops")
	check(c.now("rpm") > 100.0, "the tripped rotor still turns: %.0f rpm" % c.now("rpm"))
	_refused_running(ws, "the coasting gas turbine", "comp_upper")
	ws.toggle_fault("flameout")
	for i in 900:
		if c.machine_state("turbine") == "standstill":
			break
		_go(ws, 1.0)
	check(c.machine_state("turbine") == "standstill" and not ws.bench_running(), "the rotor comes to rest on its turning gear: %s" % c.machine_state("turbine"))
	ws.note = ""
	ws.set_slider(0.5)
	check(ws.s == 0.5 and ws.note == "", "at rest, the gas turbine is taken apart again: %s" % ws.note)
	ws.reset()
	ws.close()
	await ws.left

## The Workshop walk's running part (app/workshop_walk.gd) on `kind` at `fps` frames a second with `bench_speed`
## `speed`: started once assembled again at 118 s, each fault made and repaired, Stop. What it got to.
func _walk_run(tree: SceneTree, ws, kind: String, speed: float, fps: float) -> Dictionary:
	var out := {"shown": false, "started": false, "at_faults": "", "made": 0, "faults": 0, "end": "", "brk": false,
		"lo": INF, "hi": -INF, "slider": "", "max_steps": 0, "speed": 0.0}
	ws.open(kind)
	if not await _wait_shown(tree, ws):
		return out
	out.shown = true
	var c = ws.bench
	var had: Dictionary = ws.main.opts.duplicate()
	ws.main.opts["bench_speed"] = str(speed)
	var W = load("res://app/workshop_walk.gd")
	var walk = W.new()
	walk.main = ws.main
	walk.ws = ws
	walk.kind = kind
	walk._bench_ready()
	walk.running = true
	walk.t = W.PILE[1] - 0.01
	var ins := ""               # the first slider's value, followed over the walk
	for o in c.m.ops_ui:
		if o.get("do") == "set" and o.has("input") and ins == "":
			ins = String(o.input)
	out.slider = ins
	out.max_steps = c.max_steps
	out.speed = c.speed
	var rng := RandomNumberGenerator.new()
	rng.seed = 5   # (frames jittered from half to one and a half of 1/fps, as a phone's are)
	while walk.t < 178.0:
		var dt := (0.5 + rng.randf()) / fps
		var st := PackedStringArray()
		for mc in c.m.machines:
			st.append(c.machine_state(String(mc.id)))
		if out.at_faults == "" and walk.t + dt >= 155.0:   # (as the walk logs it: before the first fault is made)
			out.at_faults = " ".join(st)
		walk._process(dt)
		ws.apply()
		ws._run(dt)
		st.clear()
		for mc in c.m.machines:
			st.append(c.machine_state(String(mc.id)))
		out.started = out.started or (st.size() > 0 and st[0] != String(c.m.machines[0].init))
		if walk.t < 155.0:
			if c.m.index.has("brk_cmd") and c.now("brk_cmd") >= 0.5:
				out.brk = true
			if ins != "":
				out.lo = minf(out.lo, c.now(ins))
				out.hi = maxf(out.hi, c.now(ins))
		out.end = " ".join(st)
	out.made = walk._made.size()
	out.faults = c.m.faults.size()
	walk.free()
	ws.main.opts = had
	ws.close()
	await ws.left
	return out

## The walk's running part on each kind with a bench (K5b's review): the gas turbine at full speed no load before the
## faults at `bench_speed=30`, at 60 and at 20 frames a second (the walk lets the clock step as many as that speed
## needs); the steam turbine synchronised (its breaker closed) before them; the transmitter's slider still swept.
func _walks(tree: SceneTree, ws) -> void:
	for fps in [60.0, 20.0]:
		var g := await _walk_run(tree, ws, "gas_turbine", 30.0, fps)
		check(g.shown and g.started, "the walk starts the gas turbine once it stands assembled again (%d fps)" % fps)
		check(g.at_faults == "loaded" and g.brk, "the walk runs the gas turbine up and synchronises it before the faults at %d fps, frames jittered: %s" % [fps, g.at_faults])
		check(g.made == g.faults and g.faults > 0, "the walk makes each of its %d faults (%d)" % [g.faults, g.made])
		check(g.end in ["trip", "coastdown", "standstill"], "and stops it: %s" % g.end)
	var s := await _walk_run(tree, ws, "steam_turbine", 30.0, 60.0)
	check(s.at_faults == "loaded" and s.brk, "the walk runs the steam turbine to full speed and closes its breaker before the faults: %s, breaker %s" % [s.at_faults, s.brk])
	var p := await _walk_run(tree, ws, "pressure_transmitter", 2.0, 60.0)
	check(p.slider != "" and p.hi - p.lo > 8.0, "the walk still sweeps the transmitter's %s (%.2f to %.2f)" % [p.slider, p.lo, p.hi])
	check(p.max_steps == ws.bench.MAX_STEPS_FRAME and p.speed == 2.0,
		"a kind loaded after a fast walk steps at the clock's own pace again (%d a frame at %.1fx)" % [p.max_steps, p.speed])
	var f := await _walk_run(tree, ws, "pressure_transmitter", 1000.0, 60.0)
	check(f.speed == 60.0 and f.max_steps == ceili(60.0 / (15.0 * ws.bench.STEP)),
		"the walk's bench_speed is held to 60x (%.1fx, %d steps a frame)" % [f.speed, f.max_steps])

func _wait_shown(tree: SceneTree, ws) -> bool:
	var end := Time.get_ticks_msec() + 30000
	while Time.get_ticks_msec() < end:
		if ws.machine != null and ws.entry_ms > 0.0 and ws._loading == "":
			return true
		await tree.process_frame
	return false

## Every component drawn with ws_lit; the caps off once the first frame was drawn; flows at rest.
func _materials(ws) -> void:
	var bad := []
	var glass := 0
	for id in ws.comps:
		for c in ws.comps[id].get_children():
			if c is MeshInstance3D and c.has_meta("mat"):
				var m = c.material_override
				var want := "ws_xray.gdshader" if ws.comps[id].get_meta("glass", false) else "ws_lit.gdshader"
				glass += 1 if want == "ws_xray.gdshader" else 0
				if not (m is ShaderMaterial and m.shader.resource_path.ends_with(want)):
					bad.append(id)
	check(bad.is_empty(), "every component is drawn with ws_lit, its glass see-through: not %s" % str(bad))
	check(glass >= 1, "the display's window is see-through")
	for name in ws.views._capped:
		check(ws.views._capped[name].next_pass == null, "no cap pass after the first frame with nothing cut (%s)" % name)
	check(not ws.views.flow_ids().is_empty(), "the impulse line's flow path has its particles")

func _mesh_mats(ws, id: String) -> Array:
	var out := []
	for c in ws.comps[id].get_children():
		if c is MeshInstance3D and c.has_meta("mat"):
			out.append(c.material_override)
	return out

func _views(ws) -> void:
	var v = ws.views
	var outer: Array = ws.words.views.xray_all
	v.set_xray(true)
	for id in outer:
		for m in _mesh_mats(ws, id):
			check(m is ShaderMaterial and m.shader.resource_path.ends_with("ws_xray.gdshader"), "X-ray takes %s" % id)
	for m in _mesh_mats(ws, "electronics"):
		check(m.shader.resource_path.ends_with("ws_lit.gdshader"), "X-ray leaves the electronics as they are")
	v.set_xray(false)
	for id in outer:
		for m in _mesh_mats(ws, id):
			check(m.shader.resource_path.ends_with("ws_lit.gdshader"), "X-ray off gives %s back its material" % id)
	# the X-ray of a selected part only
	ws.select("housing")
	v.set_xray(true)
	check(v.is_xrayed("housing") and v.is_xrayed("cover_front") and not v.is_xrayed("manifold"),
		"with a part selected the X-ray takes it and its subassembly")
	v.set_xray(false)
	ws.select("")
	# the cutaway: planes set, caps on the solid components, never the thin window's
	v.set_cut(true)
	var any: ShaderMaterial = _mesh_mats(ws, "housing")[0]
	check(any.get_shader_parameter("ws_cut_on") == 1.0, "the cutaway turns the cut on")
	var p0: Vector4 = any.get_shader_parameter("ws_plane0")
	check(absf(Vector3(p0.x, p0.y, p0.z).length() - 1.0) < 1e-5 and p0.w < 1e8, "the cutaway's first plane is set")
	check(any.next_pass != null and (any.next_pass as ShaderMaterial).shader.resource_path.ends_with("ws_cap.gdshader"),
		"a solid component's cut faces are capped (ws_cap its next pass)")
	for m in _mesh_mats(ws, "window"):
		check(m.next_pass == null, "the thin window has no cap pass")
	v.set_cut(false)
	check(any.next_pass == null and any.get_shader_parameter("ws_cut_on") == 0.0, "the cutaway off: no cut, no cap")
	# the section: its plane moves with the slider, along the axis chosen
	v.set_section(true)
	v.set_section_axis(2)
	v.set_section_at(0.25)
	var a: Vector4 = any.get_shader_parameter("ws_plane2")
	v.set_section_at(0.75)
	var b: Vector4 = any.get_shader_parameter("ws_plane2")
	check(any.get_shader_parameter("ws_sec_on") == 1.0 and b.w > a.w and absf(a.y - 1.0) < 1e-6,
		"the section plane moves up the box as its slider moves (%s, %s)" % [a, b])
	check(any.next_pass != null, "the section caps its cut faces")
	v.set_section(false)
	v.set_section_axis(0)

## Runs the bench as the frame hook does (0.1 s of bench time a call) and checks every channel against the model.
func _go(ws, seconds: float) -> void:
	for i in roundi(seconds * 10.0):
		ws.apply()
		ws._run(0.1)

func _running(ws) -> void:
	var c = ws.bench
	for f in ws.views.flow_ids():   # the transmitter's particles keep their 4 mm (views.flow_size)
		var tsz: float = (ws.views._flows[f].mat as ShaderMaterial).get_shader_parameter("size")
		check(tsz == 0.004, "the transmitter's %s particles are 4 mm (%.4f m)" % [f, tsz])
	c.speed = 1.0
	ws.run_command("terminal_block", "start")
	_go(ws, 0.3)
	check(c.machine_state("supply") == "on", "Start turns the loop supply on")
	ws.run_command("terminal_block", "start")
	_go(ws, 0.2)
	check(ws.run_note != "", "a second Start is refused with a sentence: %s" % ws.run_note)
	c.op_set("process_flange", 5.0)
	_go(ws, 8.0)
	check(absf(c.now("loop_ma") - 12.0) < 1e-4, "5 bar on a 0-10 bar range gives 12 mA: %f" % c.now("loop_ma"))
	_channels(ws, "at 5 bar")
	var disp = ws.bench_view.labels.filter(func(e): return e.at == "display")
	check(disp.size() == 1 and disp[0].label.text.contains("5.00 bar") and disp[0].label.text.contains("12.00 mA"),
		"the display shows the reading and the current: %s" % (disp[0].label.text if disp.size() == 1 else "none"))
	# the impulse line's particles run while the pressure changes, and the other way when it falls
	var fl: Dictionary = ws.views._flows.values()[0]
	c.op_set("process_flange", 9.0)
	_go(ws, 0.3)
	var ph1: float = fl.phase
	_go(ws, 0.2)
	check(fl.phase != ph1 and (fl.mat as ShaderMaterial).get_shader_parameter("density") > 0.0,
		"the impulse line's particles move while the pressure rises")
	_go(ws, 8.0)
	check((fl.mat as ShaderMaterial).get_shader_parameter("density") < 0.01, "and rest when it has settled")
	# over range: 20.5 mA (NAMUR NE 43), its alarm
	ws.toggle_fault("over_range")
	_go(ws, 6.0)
	check(c.now("loop_ma") == 20.5 and c.faulted.has("over_range"), "over-range holds 20.5 mA: %f" % c.now("loop_ma"))
	check(c.alarms().any(func(a): return a[0] == "sat_high"), "and alarms")
	_channels(ws, "over range")
	ws.ack_bench_alarms()
	ws.toggle_fault("over_range")
	_go(ws, 6.0)
	check(not c.faulted.has("over_range") and absf(c.now("loop_ma") - (4.0 + 16.0 * 0.9)) < 1e-3,
		"over-range repaired from the same button: %f" % c.now("loop_ma"))
	# a blocked impulse line holds what was trapped
	ws.toggle_fault("impulse_blocked")
	_go(ws, 0.2)
	c.op_set("process_flange", 2.0)
	_go(ws, 6.0)
	check(absf(c.now("pv") - 9.0) < 1e-3, "a blocked impulse line holds the trapped 9 bar: %f" % c.now("pv"))
	_channels(ws, "blocked")
	ws.toggle_fault("impulse_blocked")
	_go(ws, 6.0)
	check(absf(c.now("pv") - 2.0) < 1e-3, "and follows again when cleared: %f" % c.now("pv"))
	# an open loop: no current, the display dark
	ws.toggle_fault("loop_open")
	_go(ws, 0.3)
	check(c.now("loop_ma") == 0.0, "an open loop carries no current")
	check(disp.size() == 1 and disp[0].label.text.strip_edges() == "", "and the loop-powered display goes dark")
	_channels(ws, "open loop")
	ws.toggle_fault("loop_open")
	_go(ws, 0.5)
	# the display says over range (its alarm is where the display is), the face text and the glass cut away with it
	ws.toggle_fault("over_range")
	_go(ws, 6.0)
	check(disp.size() == 1 and disp[0].label.text.contains("Over range"), "the display says over range: %s" %
		(disp[0].label.text if disp.size() == 1 else "none"))
	ws.views.set_section_axis(0)          # across: the display's half of the box cut away
	ws.views.set_section_at(0.5)
	ws.views.set_section(true)
	_go(ws, 0.1)
	var win: Array = ws.views._meshes.get("window", [])
	check(disp.size() == 1 and not disp[0].label.visible, "the display's text goes with the half cut away")
	check(not win.is_empty() and not win[0].visible, "and so does the see-through window")
	ws.views.set_section(false)
	_go(ws, 0.1)
	check(disp.size() == 1 and disp[0].label.visible and win[0].visible, "and come back with it")
	ws.toggle_fault("over_range")
	_go(ws, 6.0)
	# a running machine is not opened up: taking apart, handling and the guided steps are refused with a technician's
	# reason, and allowed again once it is stopped and at rest
	_refused_running(ws, "the powered transmitter", "process_flange")
	# powered, the terminal cover may come off to measure or connect HART (the kind's data, views.open_running); the
	# electronics, the sensor module and the flange wait for the loop supply off, with the technician's reason
	check(ws.running_why() != ws.RUNNING_WHY and ws.running_why().contains("loop supply off"),
		"the transmitter's own reason: %s" % ws.running_why())
	check(ws.open_running("cover_back") and not ws.open_running("cover_front") and not ws.open_running("electronics")
		and not ws.open_running("sensor_module") and not ws.open_running("process_flange") and not ws.open_running("flange_bolts"),
		"only the terminal cover is opened live")
	ws.note = ""
	ws.select("cover_back")
	check(ws.why_not_free("cover_back") == "" and ws.note == "", "powered, the terminal cover is picked up: %s" % ws.note)
	ws._drag = {"kind": "move", "axis": Vector3.RIGHT, "a": Vector2.ZERO, "b": Vector2(100, 0), "len": 0.05,
		"from": Vector2.ZERO, "start": Transform3D.IDENTITY}
	ws._drag_handle(Vector2(50, 0))
	check(ws.handled.has("cover_back") and (ws.handled["cover_back"] as Transform3D).origin.length() > 0.01,
		"and taken off: %s" % str(ws.handled.keys()))
	ws._drag = {}
	for id in ["electronics", "cover_front", "process_flange"]:
		ws.note = ""
		ws.select(id)
		ws._drag = {"kind": "move", "axis": Vector3.RIGHT, "a": Vector2.ZERO, "b": Vector2(100, 0), "len": 0.05,
			"from": Vector2.ZERO, "start": Transform3D.IDENTITY}
		ws._drag_handle(Vector2(50, 0))
		check(ws.note == ws.running_why() and not ws.handled.has(id), "powered, %s is refused: %s" % [id, ws.note])
	ws._drag = {}
	ws.select("")
	ws.reset()
	check(ws.handled.is_empty() and ws.bench_running(), "Reset puts the terminal cover back, still powered")
	ws.run_command("terminal_block", "stop")
	_go(ws, 0.3)
	check(not ws.bench_running(), "stopped, the transmitter is at rest")
	ws.note = ""
	ws.set_slider(1.0)
	check(ws.s == 1.0 and ws.note == "", "stopped, it is taken apart: %s" % ws.note)
	# taken apart, it still runs (its data allows it); the impulse path's particles rest while the line is apart
	ws.run_command("terminal_block", "start")
	_go(ws, 0.3)
	check(c.machine_state("supply") == "on", "Start powers it taken apart")
	c.op_set("process_flange", 7.0)
	_go(ws, 0.3)
	check((fl.mat as ShaderMaterial).get_shader_parameter("density") == 0.0 and absf(c.now("flow_frac")) > 0.05,
		"no particles float where the parts were while it is taken apart")
	check(ws.why_no_run() == "", "the transmitter runs taken apart: %s" % ws.why_no_run())
	_go(ws, 0.3)
	_channels(ws, "exploded")
	ws.set_slider(0.0)
	check(ws.s == 0.0, "running, it is put back together (that opens nothing)")
	ws.run_command("terminal_block", "stop")
	_go(ws, 0.3)
	check(c.machine_state("supply") == "off", "Stop turns the supply off")
	# its subassembly taken apart alone, then started (its data allows it): neither a pick elsewhere nor turning
	# "Selected subassembly only" off takes the rest apart while it runs
	var sub := ""
	for id in ws.spec.order:
		for ch in ws.spec.order:
			if ws.spec.comps[ch].parent == id:
				sub = id
				break
		if sub != "":
			break
	var other := ""
	for id in ws.spec.order:
		if ws.spec.comps[id].parent == "" and id != sub:
			other = id
			break
	ws.select(sub)
	ws.set_only_selected(true)
	ws.set_slider(1.0)
	ws.run_command("terminal_block", "start")
	_go(ws, 0.3)
	check(sub != "" and other != "" and ws.root_id == sub and ws.bench_running(), "%s taken apart alone, running" % sub)
	# its bolts backed out a little before Start: they are not backed out farther while it runs
	ws.set_slider(0.0)
	ws.run_command("terminal_block", "stop")
	_go(ws, 0.3)
	ws.set_only_selected(false)
	ws.set_slider(0.01)
	ws.run_command("terminal_block", "start")
	_go(ws, 0.3)
	ws.set_slider(0.1)
	check(ws.s == 0.01, "running, a part already a little out is not taken farther: %s" % ws.s)
	ws.set_slider(0.0)
	ws.run_command("terminal_block", "stop")
	_go(ws, 0.3)
	ws.select(sub)
	ws.set_only_selected(true)
	ws.set_slider(1.0)
	ws.run_command("terminal_block", "start")
	_go(ws, 0.3)
	var home0 := _home_set(ws)
	ws.select(other)
	check(_home_set(ws).size() >= home0.size() and home0.keys().all(func(k): return _home_set(ws).has(k)),
		"running, picking %s takes nothing else apart (root %s)" % [other, ws.root_id])
	home0 = _home_set(ws)
	ws.select("")
	check(home0.keys().all(func(k): return _home_set(ws).has(k)) and ws.root_id != "",
		"nor does picking nothing take the whole machine apart (root %s)" % ws.root_id)
	ws.note = ""
	ws.set_only_selected(false)
	check(ws.only_selected and ws.root_id != "" and ws.note == ws.running_why(),
		"nor does turning \"Selected subassembly only\" off: %s" % ws.note)
	ws.set_slider(0.0)
	check(ws.s == 0.0, "and it is put back together running")
	ws.run_command("terminal_block", "stop")
	_go(ws, 0.3)
	ws.set_only_selected(false)
	ws.select("")
	check(c.step_us_max > 0 and c.steps > 100, "the bench steps and times its steps")

## Every channel against the model's value (WORKSHOP.md §1: a channel that moves on its own is a bug).
func _channels(ws, when: String) -> void:
	var c = ws.bench
	for a in ws.bench_view.anims:
		var n: Node3D = ws.comps[a.at]
		var base: Transform3D = ws.home[a.at]
		base.origin += Explode.offsets(ws.spec, ws.s, ws.root_id).get(a.at, Vector3.ZERO)
		var want: Vector3 = a.axis * a.travel * c.val(a.of) * a.scale
		check((n.transform.origin - base.origin).distance_to(want) < 1e-6,
			"%s: %s's %s follows %s (%s, want %s)" % [when, a.at, a.kind, a.of, n.transform.origin - base.origin, want])
	for e in ws.bench_view.labels:
		var lit: bool = e.lit == "" or c.now(e.lit) >= 0.5
		for s in e.shows:
			check(e.label.text.contains(c.shown(s)) == lit, "%s: %s shows %s (%s)" % [when, e.at, c.shown(s), e.label.text])
	for r in ws.bench_view.ramps:
		if ws.bench_view.shown_ramps.get(r.at) != r:
			continue   # (heat or pressure off, or the component shows the other)
		var want: Color = Views.legend_colour(c.m.legends[r.legend], c.val(r.of)).srgb_to_linear()
		for g in ws.views._meshes[r.at]:
			var got = g.get_instance_shader_parameter("ws_ramp")
			check(got is Color and Color(got.r, got.g, got.b).is_equal_approx(Color(want.r, want.g, want.b)),
				"%s: %s's colour follows %s" % [when, r.at, r.of])

func _panel(ws) -> void:
	var rp = ws.panels.run_panel
	ws.panels.show_run(true)
	check(rp.visible and not ws.panels.props_panel.visible, "Run shows the bench's panel in the properties' place")
	rp.tick()
	check(rp.find_child("run_supply_start", true, false) != null, "the panel has the supply's Start")
	check(rp.find_child("set_p_applied", true, false) != null, "and the applied pressure's slider")
	check(rp.fault_btns.size() == 4, "and the four faults (a failed sensor module the fourth, 2026-11-29)")
	var lm: Label = rp.find_child("read_loop_ma", true, false)
	check(lm != null and lm.text.contains(ws.bench.shown("loop_ma")), "the readouts show the model's values")
	# the slider's thumb follows the model: dragged somewhere the model didn't take, it goes back
	var sl: HSlider = rp.find_child("set_p_applied", true, false)
	sl.set_value_no_signal(11.0)
	rp.tick()
	check(absf(sl.value - ws.bench.now("p_applied")) <= sl.step, "the slider shows the model's value: %f" % sl.value)
	check(rp.find_child("run_restart", true, false) != null, "the panel can restart the bench")
	ws.restart_bench()
	check(ws.bench.steps == 0 and ws.bench.machine_state("supply") == "off", "Restart puts the bench back to its start")
	ws.panels.show_info(true)

## The builder's join refuses bench bindings the generator can't draw.
func _join() -> void:
	var data_dir := ProjectSettings.globalize_path("res://").path_join("../../data/plant3d/workshop").simplify_path()
	var f := FileAccess.open(data_dir.path_join("pressure_transmitter.json"), FileAccess.READ)
	var bf := FileAccess.open(data_dir.path_join("bench/pressure_transmitter.json"), FileAccess.READ)
	if f == null or bf == null:
		check(false, "the transmitter's data and bench files are readable from the project")
		return
	var data: Dictionary = JSON.parse_string(f.get_as_text())
	var bench: Dictionary = JSON.parse_string(bf.get_as_text())
	data["bench_text"] = JSON.stringify(bench)
	var r := WB.scene("pressure_transmitter", data, WB.params_for("pressure_transmitter", data, {}))
	check(r.errors.is_empty(), "the transmitter joins with its bench: %s" % str(r.errors))
	var b2 := bench.duplicate(true)
	b2.bind[0]["anim"] = "spin"
	for x in b2.bind:
		if x.has("flow"):
			x["flow"] = "nowhere"
	data["bench_text"] = JSON.stringify(b2)
	var errs: Array = WB.join(r.res, data)
	check(errs.any(func(e): return "anim spin" in e), "an anim the generator doesn't give is refused: %s" % str(errs))
	check(errs.any(func(e): return "nowhere" in e), "a flow path the generator doesn't make is refused")

## The app's loader refuses what it can't run (sim/bench_model.gd), and names it.
func _loader_refuses() -> void:
	var good := {"format": "walkdown-plant-bench", "version": 1, "part": "x", "sources": [],
		"values": [["u", {"state": 0}], ["y", {"lag": "u", "tau": 0.5}]], "start": {},
		"ops": [{"at": "body", "do": "set", "input": "u", "range": [0, 1]}]}
	var m = BenchModel.from_text(JSON.stringify(good), ["body"])
	check(m.error == "", "a small bench loads: %s" % m.error)
	var bad := good.duplicate(true)
	bad.ops[0].at = "lid"
	m = BenchModel.from_text(JSON.stringify(bad), ["body"])
	check(m.error.contains("lid"), "an op at no component is refused: %s" % m.error)
	bad = good.duplicate(true)
	bad.values[1][1].lag = "nothing"
	m = BenchModel.from_text(JSON.stringify(bad), ["body"])
	check(m.error.contains("nothing"), "a read of no value is refused: %s" % m.error)
	m = BenchModel.from_text('{"format": "walkdown-plant-bench", "format": 1}', ["body"])
	check(m.error.contains("strict JSON"), "a duplicate key is refused: %s" % m.error)
	bad = good.duplicate(true)
	bad.values[1][1] = {"cmp": ["world_hour", ">", 1]}
	m = BenchModel.from_text(JSON.stringify(bad), ["body"])
	check(m.error != "", "a clock value is refused on the bench")

## A fault with no repair stays made: the panel doesn't show it repaired.
func _fault_without_repair() -> void:
	var BenchClock = load("res://workshop/bench_clock.gd")
	var t := {"format": "walkdown-plant-bench", "version": 1, "part": "x", "sources": [],
		"values": [["u", {"state": 0}]], "start": {}, "faults": [{"id": "stuck", "text": "Stuck", "set": {"u": 1}}]}
	var c = BenchClock.new()
	check(c.load_text(JSON.stringify(t), ["body"]), "a bench with a fault and no repair loads: %s" % c.error)
	c.fault("stuck")
	c.tick(0.1)
	c.repair("stuck")
	c.tick(0.1)
	check(c.faulted.has("stuck") and c.now("u") == 1.0, "a fault with no repair stays made, and shown made")

## The engine's input and event logs stay small for as long as a machine runs on the bench (the clock drops what it
## has read), and the values and the digest are bit for bit those of an engine that keeps everything, given the same
## inputs: the transmitter's bench run for 20 minutes of bench time, a slider moved every step, its faults made and
## repaired, the supply started and stopped.
func _logs_bounded() -> void:
	var BenchClock = load("res://workshop/bench_clock.gd")
	var Eng = load("res://sim/engine.gd")
	var data_dir := ProjectSettings.globalize_path("res://").path_join("../../data/plant3d/workshop").simplify_path()
	var text := FileAccess.get_file_as_string(data_dir.path_join("bench/pressure_transmitter.json"))
	var comps: Array = []
	var wd = JSON.parse_string(FileAccess.get_file_as_string(data_dir.path_join("pressure_transmitter.json")))
	if wd is Dictionary:
		comps = (wd.get("components", {}) as Dictionary).keys()
	var c = BenchClock.new()
	if not c.load_text(text, comps):
		check(false, "the transmitter's bench loads for the logs' check: %s" % c.error)
		return
	var ref = Eng.new(c.m, BenchModel.SCENARIO)
	var faults: Array = []
	for f in c.m.faults:
		faults.append(f.id)
	var cmds: Array = []
	for o in c.m.ops_ui:
		if o.do != "set" and o.do != "reset":
			cmds.append([o.at, o.do])
	var setter := ""
	for o in c.m.ops_ui:
		if o.do == "set":
			setter = o.at
			break
	var most := 0
	var same := true
	for i in 12000:
		var x := -1.0 + 13.0 * absf(sin(i * 0.01))
		c.op_set(setter, x)
		ref.op(setter, "set", x)
		if i % 300 == 0 and not cmds.is_empty():
			var cm: Array = cmds[(i / 300) % cmds.size()]
			c.command(cm[0], cm[1])
			ref.op(cm[0], cm[1])
		if i % 500 == 100 and not faults.is_empty():
			var fid: String = faults[(i / 500) % faults.size()]
			c.fault(fid)
			ref.fault(fid)
		if i % 500 == 350 and not faults.is_empty():
			var fid: String = faults[(i / 500) % faults.size()]
			c.repair(fid)
			ref.repair(fid)
		c.tick(BenchClock.STEP)
		c.new_events()
		while ref.step_no < c.e.step_no:
			ref.step()
		most = maxi(most, c.e.events.size() + c.e.inputs.size())
		if c.e.cur != ref.cur:
			same = false
	check(c.steps >= 11990 and ref.events.size() > 200, "the logs' check ran (%d steps, %d events kept by the reference)" % [c.steps, ref.events.size()])
	check(most <= 64, "the bench's engine keeps its logs small while it runs: at most %d entries (inputs and events)" % most)
	check(same and c.e.digest() == ref.digest(), "dropping the read logs changes no value and not the digest")

## A rotor that turns freely (travel 0) turns at the value × scale revolutions a second, added up over bench time.
func _free_rotor() -> void:
	var bv := BenchView.new()
	var clock := OneValue.new()
	clock.x = 0.25
	var w := Comps.new()
	var n := Node3D.new()
	w.comps["rotor"] = n
	bv.ws = w
	bv.clock = clock
	bv.anims = [{"at": "rotor", "of": "speed", "scale": 1.0, "axis": Vector3.UP, "kind": "rotate", "travel": 0.0}]
	bv.draw(1.0)
	var b1 := n.basis
	n.transform = Transform3D.IDENTITY   # (the explode resets it every frame)
	bv.draw(1.0)
	check(b1.is_equal_approx(Basis(Vector3.UP, PI / 2.0)) and n.basis.is_equal_approx(Basis(Vector3.UP, PI)),
		"a free rotor turns a quarter turn a second at 0.25 rev/s, added up: %s, %s" % [b1, n.basis])
	n.free()

## The components at home (not moved by the explode) as the slider and its root stand now.
func _home_set(ws) -> Dictionary:
	var off: Dictionary = Explode.offsets(ws.spec, ws.s, ws.root_id)
	var out := {}
	for id in ws.comps:
		if (off.get(id, Vector3.ZERO) as Vector3).length() < 1e-5:
			out[id] = true
	return out

## While the bench runs: the slider, the selected subassembly taken apart, handling, and both guided modes are refused
## with the technician's sentence; Reassemble all and Reset are not.
func _refused_running(ws, what: String, part: String) -> void:
	check(ws.bench_running(), "%s counts as running" % what)
	var s0: float = ws.s
	ws.note = ""
	ws.set_slider(minf(s0 + 0.5, 1.0))
	check(ws.s == s0 and ws.note == ws.running_why(), "%s is not taken apart: %s, %s" % [what, ws.s, ws.note])
	check(ws.panels == null or is_equal_approx(ws.panels.slider.value, s0), "the slider stays where it was")
	ws.note = ""
	ws.select(part)
	check(ws.why_not_free(part) == ws.running_why() and ws.note == ws.running_why(),
		"%s: %s is not picked up: %s" % [what, part, ws.why_not_free(part)])
	ws.set_only_selected(true)
	check(not ws.only_selected and ws.note == ws.running_why() or s0 == 0.0 and ws.only_selected,
		"%s: its subassembly alone is not taken apart either" % what)
	ws.set_only_selected(false)
	ws.select("")
	ws.note = ""
	check(not ws.start_guide("disassemble") and not ws.guide.on() and ws.note == ws.running_why(),
		"%s is not taken apart step by step" % what)
	check(not ws.start_guide("assemble", "exploded") and not ws.start_guide("assemble", "pile") and not ws.guide.on(),
		"nor laid out to be assembled")

## A cutaway plane from the data: the part frame's normal to Godot's axes, the offset across the box.
func _planes_math() -> void:
	var box := AABB(Vector3(-1, 0, -2), Vector3(2, 4, 4))
	var a := Views.plane_of(Vector3(0, -1, 0), 0.0, box)    # part frame -y is Godot's +z
	check(a[0].is_equal_approx(Vector3(0, 0, 1)) and absf(a[1] - 0.0) < 1e-9, "a plane through the box's centre: %s" % str(a))
	var b := Views.plane_of(Vector3(1, 0, 0), 0.25, box)
	check(absf(b[1] - 0.5) < 1e-9, "an offset of a quarter of the box: %s" % str(b))
