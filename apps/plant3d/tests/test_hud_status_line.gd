## The HUD's status line can be hidden (the video reviews, 2026-11-23: "<area> · walking · x … y … · full" stayed on
## every shot, app/hud.gd showing it again each frame): the settings' "Show the status line" hides it at once and is
## saved; the start's choice comes from the command line (status-line=0|1) over the project setting
## walkdown/status_line (override.cfg) over the settings (default on); hidden, a failing save's note still shows.
extends RefCounted

const App = preload("res://tests/ui_app.gd")
const Hud = preload("res://app/hud.gd")


func run(tree: SceneTree) -> Array:
	var p: Array = []
	var cf := ConfigFile.new()
	if not Hud.status_line_start({}, cf):
		p.append("the status line is not on by default")
	if Hud.status_line_start({"status-line": "0"}, cf) or not Hud.status_line_start({"status-line": "1"}, cf):
		p.append("the command line's status-line=0|1 is not followed")
	cf.set_value("hud", "status_line", false)
	if Hud.status_line_start({}, cf) or not Hud.status_line_start({"status-line": "1"}, cf):
		p.append("the settings' choice, or the command line over it, is not followed")
	ProjectSettings.set_setting("walkdown/status_line", true)
	if not Hud.status_line_start({}, cf) or Hud.status_line_start({"status-line": "0"}, cf):
		p.append("the project setting (override.cfg) over the settings, or the command line over it, is not followed")
	ProjectSettings.set_setting("walkdown/status_line", null)
	var main := App.start(tree)
	var hud = main.hud
	if hud == null:
		main.free()
		return p + ["no HUD"]
	for i in 3:
		await tree.process_frame
	if not hud.status.visible or not hud.status.text.contains(" · "):
		p.append("the status line does not show at the start: \"%s\"" % hud.status.text)
	hud.show_settings(true)
	await tree.process_frame
	var cb: CheckBox = hud.panel.find_child("status_line", true, false)
	if cb == null or not cb.is_visible_in_tree() or not cb.button_pressed:
		p.append("the settings have no ticked \"Show the status line\"")
		main.free()
		return p
	cb.button_pressed = false        # (as a click: toggled is sent)
	hud.show_settings(false)
	for i in 3:
		await tree.process_frame
	if hud.status.visible:
		p.append("the status line still shows when switched off: \"%s\"" % hud.status.text)
	if main.cf.get_value("hud", "status_line", true) != false:
		p.append("switching it off is not saved in the settings")
	# a failing save's note shows on its own while the line is off (#473: never hidden)
	var a = main.ui.autosave if main.ui != null else null
	if a != null:
		var was := [a.failing, a.armed]
		a.failing = true
		a.armed = true
		for i in 2:
			await tree.process_frame
		if not hud.status.visible or not hud.status.text.begins_with("Run not saved") or hud.status.text.contains(" · "):
			p.append("with the line off, a failing save's note alone does not show: \"%s\" (shown %s)"
					% [hud.status.text, str(hud.status.visible)])
		a.failing = was[0]
		a.armed = was[1]
	hud.show_settings(true)
	await tree.process_frame
	cb.button_pressed = true
	hud.show_settings(false)
	for i in 3:
		await tree.process_frame
	if not hud.status.visible or not hud.status.text.contains(" · "):
		p.append("switched on again, the status line does not show")
	main.free()
	return p
