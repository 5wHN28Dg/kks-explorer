## The Workshop opens from a played role in the middle of a shift (the trainee video's capture, 2026-11-23: it would
## not open there): the I&C technician played on shift_cold for an hour of the shift, then the condenser pressure
## transmitter's card's Workshop button, and the settings' Workshop row, each open it and leaving goes back. The
## capture's cause: its camera rig held the walker scripted, while which the Workshop doesn't open (a flight would land
## elsewhere), and the refusal said nothing; now it says why.
extends RefCounted

const App = preload("res://tests/ui_app.gd")
const SimClock = preload("res://ui/sim_clock.gd")
const KKS := "30MAG10CP002"


func run(tree: SceneTree) -> Array:
	var p: Array = []
	var main := App.start(tree)
	var ui = main.ui
	if ui == null or ui.clock == null or not ui.model.scenarios.has("shift_cold") or main.workshop == null:
		main.free()
		return ["the app, its Workshop or its scenario with the crews (shift_cold) did not start"]
	ui.start_shift("shift_cold")
	await tree.process_frame
	ui.take_role("ic1")
	var e = ui.clock.engine
	ui.clock.set_speed(SimClock.Speed.PAUSED)
	ui.clock.run_steps(int(36000 / maxi(e._ds, 1)))      # an hour of the shift
	for i in 3:
		await tree.process_frame
	var ws = main.workshop
	# while the walker is moved by a script (a "Go there" flight; the video's camera rig held it so): the card's
	# Workshop is refused in words, never a press that does nothing
	ui.player.scripted = true
	ui.open_card(KKS)
	await tree.process_frame
	var b0 := App.find_button(ui.card, "Workshop")
	if b0 != null:
		ui._toast.text = ""
		b0.pressed.emit()
		await tree.process_frame
		if ws.is_open:
			p.append("the Workshop opened while the walker was moved by a script")
			await _leave(tree, ws)
		elif not (ui._toast.visible and String(ui._toast.text).contains("on your way")):
			p.append("the refused Workshop said nothing (toast %s: %s)" % [str(ui._toast.visible), ui._toast.text])
	ui.close_card()
	ui.player.scripted = false
	# from the card
	ui.open_card(KKS)
	await tree.process_frame
	var b := App.find_button(ui.card, "Workshop")
	if b == null:
		p.append("the transmitter's card has no Workshop button: %s" % App.texts(ui.card).left(200))
	else:
		b.pressed.emit()
		await tree.process_frame
		if not ws.is_open:
			p.append("the card's Workshop did not open it as the I&C technician mid-shift (%s)" % _why(main))
		else:
			await _leave(tree, ws)
	# from the settings
	main.hud.show_settings(true)
	await tree.process_frame
	if not ui.open_workshop("pressure_transmitter"):
		p.append("the settings' Workshop did not open it as the I&C technician mid-shift (%s)" % _why(main))
	elif ws.is_open:
		await _leave(tree, ws)
	main.hud.show_settings(false)
	main.free()
	return p


func _leave(tree: SceneTree, ws) -> void:
	for i in 600:
		if ws.machine != null and ws._loading == "":
			break
		await tree.process_frame
	ws.close()
	for i in 3:
		await tree.process_frame


static func _why(main) -> String:
	var ws = main.workshop
	return "open %s, scripted %s, probing %s, map %s, has the kind %s" % [str(ws.is_open),
			str(main.player.scripted), str(main.probing), str(main.map != null and main.map.active),
			str(ws.has_kind("pressure_transmitter"))]
