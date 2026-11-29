## Pictures of the transmitter job's fixes after the trainee video's review (docs/plant3d/REALISM.md §2.25,
## docs/plant3d/WORKSHOP.md), for the UI/UX evidence (not a test: it needs a display; tests/test_ui_hands.gd and
## tests/test_workshop_mirror.gd check the same):
##   OFFSCREEN_GODOT_DATA=DIR XH_SIZE=1600x900@60 tools/plant3d/bench/offscreen.sh godot --path apps/plant3d \
##       --script res://tests/gamefix_a_shots.gd -- --out=DIR [--phone] [--ui-size=X]
## The first I&C technician played in shift_cold at condenser pressure transmitter 2 (the invented plant): the work
## view with the communicator and the multimeter on and the clamp and the ohms leads not (their "—"), the device status
## in words; the sensor failed (the PV invalid, the status "Sensor failure"); then the Workshop's bench of that
## removed transmitter: at its own range in kPa(a), the loop on at 3.6 mA with the sensor failure's alarm ("Loop mA"),
## and an over-range note gone with its fault. --phone draws at the phone's UI scale (run with XH_SIZE=2220x1080@60).
extends SceneTree

const Autosave = preload("res://ui/autosave.gd")
const RunSave = preload("res://ui/run_save.gd")
const SimClock = preload("res://ui/sim_clock.gd")

const PT2 := "30MAG10CP002"

var out := ""
var phone := false
var ui_size := ""
var main: Node
var ui


func _init() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
		elif a == "--phone":
			phone = true
		elif a.begins_with("--ui-size="):
			ui_size = a.substr(10)
	_run.call_deferred()


func shot(name: String, frames := 30) -> void:
	for i in frames:
		await process_frame
	await RenderingServer.frame_post_draw
	var img := root.get_viewport().get_texture().get_image()
	img.save_png(out.path_join(name + ".png"))
	print("gamefix_a_shots: %s %dx%d" % [name, img.get_width(), img.get_height()])


func _put(e, name: String, v: float) -> void:
	e.cur[e.ix[name]] = v
	e.prev[e.ix[name]] = v


func _run() -> void:
	DirAccess.make_dir_recursive_absolute(out)
	Autosave.default_path = "user://shots-run.save"      # never the trainee's run, and no offer in the shots
	RunSave.remove(Autosave.default_path)
	main = (load("res://app/main.tscn") as PackedScene).instantiate()
	main.opts["quality"] = "lean+vis" if phone else "full"
	if phone:
		main.opts["ui_scale"] = "1.35"
	if ui_size != "":
		main.opts["ui_size"] = ui_size
	if phone:
		root.size = Vector2i(2220, 1080)
	root.add_child(main)
	while main.first_frame_ms < 0 and main.start_error == "":
		await process_frame
	if main.start_error != "":
		printerr("the app did not start: " + main.start_error)
		quit(1)
		return
	ui = main.ui
	ui.player.set_physics_process(false)
	ui.start_shift("shift_cold")
	await process_frame
	ui.take_role("ic1")
	ui.clock.set_speed(SimClock.Speed.PAUSED)
	var e = ui.clock.engine
	ui.go_to_place(e._sm.work_at[PT2])
	ui._place_tick()
	ui.clock.run_steps(1)
	if not ui.work.open(PT2):
		printerr("gamefix_a_shots: not opened: ", ui.work.cannot(PT2))
		quit(1)
		return
	while not ui.work.loaded():
		await process_frame
	# the communicator and the multimeter on the terminals; the clamp and the ohms leads not on: their "—"
	e.carried["ic1"] = ["sd_term", "dmm", "clamp", "hart"]
	for st in ["cpt2_cover_back_off", "cpt2_terminal_block_hart", "cpt2_terminal_block_dmm"]:
		_put(e, st, 1.0)
	ui.clock.run_steps(2)
	ui.work.pick_comp("terminal_block")
	ui.work.pick_tool("dmm")
	ui.work._dist = 0.35
	ui.work._orbit_cam()
	ui.work._sig = ""
	ui.work.refresh()
	await shot("a_meters_connected_only", 60)
	# the sensor module failed: the output at the low alarm current, the PV invalid, the status in words
	_put(e, "cpt2_sensor_module_fail", 1.0)
	ui.clock.run_steps(3)
	ui.work._sig = ""
	ui.work.refresh()
	await shot("a_meters_sensor_failed")
	ui.work.close()
	await process_frame
	# the removed transmitter on the bench, as the debrief's failed part opens it
	var ws = main.workshop
	ws.failed = {"component": "sensor_module", "title": "The sensor module failed", "found": "",
			"bench_fault": "sensor_failed", "writable": true}
	if not ui.open_workshop("pressure_transmitter", PT2):
		printerr("gamefix_a_shots: the Workshop did not open")
		quit(1)
		return
	while ws._loading != "" or ws.machine == null:
		await process_frame
	ws.panels.show_run(true)
	var b = ws.bench
	b.command("terminal_block", "start")
	for i in 40:
		await process_frame
	ws.panels.run_panel.tick()
	await shot("a_bench_failed_part")
	b.repair("sensor_failed")
	b.fault("over_range")
	for i in 40:
		await process_frame
	ws.panels.run_panel.tick()
	await shot("a_bench_over_range")
	b.repair("over_range")
	for i in 60:
		await process_frame
	ws.panels.run_panel.tick()
	await shot("a_bench_over_range_cleared")
	ws.close()
	await ws.left
	quit(0)
