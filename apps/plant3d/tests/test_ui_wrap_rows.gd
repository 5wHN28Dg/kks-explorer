## Wrapped text in a row keeps its words whole (the trainee video's review, 2026-11-23: the permit form's isolation
## point stacked "Lock and tag …" one letter per line beside a tall "Go there", and the Crew panel's "You are there."
## and "N new for you" beside "Seen" did the same). The cause: a wrapping Label or Button asks for about one letter's
## width, and a row (HBoxContainer) gives it no more than it asks; ui/widgets.gd's wrap_text has it fill the row.
## - a row of the widgets' wrapped label and a button, and of a wrapped button and a button, laid out: each text as
##   wide as its longest word;
## - the permit form of the condenser transmitter's job and the Crew panel as the I&C technician, laid out: no wrapped
##   text on them narrower than its longest word (or than three letters).
extends RefCounted

const App = preload("res://tests/ui_app.gd")
const W = preload("res://ui/widgets.gd")
const SimClock = preload("res://ui/sim_clock.gd")


func run(tree: SceneTree) -> Array:
	var p: Array = []
	await _rows(tree, p)
	var main := App.start(tree)
	var ui = main.ui
	if ui == null or ui.clock == null or not ui.model.scenarios.has("shift_cold"):
		main.free()
		return p + ["the app or its scenario with the crews (shift_cold) did not start"]
	ui.start_shift("shift_cold")
	await tree.process_frame
	ui.take_role("ic1")
	ui.clock.set_speed(SimClock.Speed.PAUSED)
	ui.open_permits("wo_cond_p2_fix")
	for i in 3:
		await tree.process_frame
	if App.find_button(ui.permits, "Go there") == null:
		p.append("the permit form shows no point with Go there: %s" % App.texts(ui.permits).left(300))
	for s in squeezed(ui.permits):
		p.append("the permit form: " + s)
	ui.close_permits()
	ui.open_crew()
	ui.crew._sig = ""
	ui.crew.refresh()
	for i in 3:
		await tree.process_frame
	for s in squeezed(ui.crew):
		p.append("the Crew panel: " + s)
	main.free()
	return p


## The two rows the review saw, alone in a 600 px wide panel.
func _rows(tree: SceneTree, p: Array) -> void:
	var host := VBoxContainer.new()
	host.size = Vector2(600, 400)
	tree.root.add_child(host)
	var r1 := HBoxContainer.new()
	host.add_child(r1)
	var l := W.label("You are there.", 18)
	r1.add_child(l)
	r1.add_child(W.button("Seen", func(): pass))
	var r2 := HBoxContainer.new()
	host.add_child(r2)
	var b := W.button("Lock and tag (as the I&C technician)", func(): pass)
	W.wrap_text(b)
	r2.add_child(b)
	r2.add_child(W.button("Go there", func(): pass))
	for i in 3:
		await tree.process_frame
	for s in squeezed(host):
		p.append("a row of wrapped text and a button: " + s)
	host.queue_free()


## Each visible wrapped Label or Button under `root` narrower than its longest word and than three letters, in words.
static func squeezed(root: Node) -> Array:
	var out: Array = []
	_walk(root, out)
	return out


static func _walk(n: Node, out: Array) -> void:
	for c in n.get_children():
		if (c is Label or c is Button) and c.is_visible_in_tree() and c.get("autowrap_mode") != TextServer.AUTOWRAP_OFF:
			var text: String = String(c.text).strip_edges()
			if text.length() >= 2:
				var font: Font = c.get_theme_font("font")
				var fs: int = c.get_theme_font_size("font_size")
				var longest := ""
				for w in text.split(" ", false):
					if w.length() > longest.length():
						longest = w
				var need: float = font.get_string_size(longest, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
				var avail: float = c.size.x
				if c is Button:
					var sb: StyleBox = c.get_theme_stylebox("normal")
					avail -= sb.get_margin(SIDE_LEFT) + sb.get_margin(SIDE_RIGHT)
				if avail + 1.0 < need and avail < 3.0 * fs:
					out.append("\"%s\" is %.0f px wide (its word \"%s\" needs %.0f)" % [text.left(60), avail, longest, need])
		_walk(c, out)
