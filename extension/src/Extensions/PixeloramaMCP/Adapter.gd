extends RefCounted
## The only file that touches Pixelorama internals. Checked against v1.2.4.

## Undo history bookkeeping by project instance id. Each entry has:
## agent_steps, how many of the newest undo steps are ours, user_changed, whether the
## history moved without us since then, and what we undid and can redo: redo_user steps of the
## user's, undone by force, followed by redo_agent steps of ours.
## UndoRedo.get_version() can't tell: undoing and then drawing gives back the same number.
const LAYER_TYPES: Array[String] = ["pixel", "group", "3d", "tilemap", "audio"]

var _histories: Dictionary[int, Dictionary] = {}
var _is_agent_acting := false


func get_status() -> Dictionary:
	return {
		"pixelorama_version": ExtensionsApi.general.get_pixelorama_version(),
		"api_version": ExtensionsApi.get_api_version(),
		"project": _describe(Global.current_project),
	}


func _describe(project: Project) -> Dictionary:
	var layers := []
	for layer in project.layers:
		layers.append(
			{
				"index": layer.index,
				"name": layer.name,
				"type": LAYER_TYPES[layer.get_layer_type()],
				"visible": layer.is_visible_in_hierarchy(),
				"locked": layer.is_locked_in_hierarchy(),
				"opacity": layer.opacity,
				"parent": layer.parent.index if is_instance_valid(layer.parent) else null,
			}
		)
	return {
		"name": project.name,
		"width": project.size.x,
		"height": project.size.y,
		"layers": layers,
		"frame_count": project.frames.size(),
		"current_frame": project.current_frame,
		"current_layer": project.current_layer,
	}


func get_position() -> Dictionary:
	var project := Global.current_project
	return {
		"current_frame": project.current_frame,
		"current_layer": project.current_layer,
		"frame_count": project.frames.size(),
		"layer_count": project.layers.size(),
	}


func get_project_size() -> Vector2i:
	return Global.current_project.size


## True during a brush stroke or while a selection is being transformed. Editing then would
## mix our change into the user's undo step, or force their transform to be applied.
func is_user_editing() -> bool:
	return (
		Tools.active_button != -1
		or Global.canvas.selection.transformation_handles.is_transforming()
	)


func new_project(name: String, size: Vector2i, fill: Color) -> void:
	var project := ExtensionsApi.project.new_project([], name, size, fill)
	if fill.a > 0:
		# New cels start at 1x1, so the API only fills their first pixel.
		var cel := project.frames[0].cels[0] as PixelCel
		cel.ensure_canvas_point_in_bounds(size - Vector2i.ONE, false)
		cel.image.fill(fill)
		cel.update_texture()
	ExtensionsApi.project.current_project = project


## Returns [code, message] if the cel can't be painted, or an empty array.
func get_paint_problem(frame: int, layer: int) -> Array:
	var project := Global.current_project
	var cel := project.frames[frame].cels[layer]
	if cel.get_class_name() != "PixelCel":
		return ["WRONG_CEL_TYPE", "layer %s is not a pixel layer" % layer]
	if project.layers[layer].is_locked_in_hierarchy():
		return ["LOCKED", "layer %s is locked" % layer]
	if project.is_indexed():
		return ["UNSUPPORTED", "indexed color projects are not supported yet"]
	return []


## Paints the way native tools do, as one undo step. Each edit has frame, layer, points and
## colors.
func paint(edits: Array[Dictionary]) -> void:
	var project := Global.current_project
	var cels: Array[BaseCel] = []
	for edit in edits:
		cels.append(project.frames[edit.frame].cels[edit.layer])
	var undo_data := {}
	project.serialize_cel_undo_data(cels, undo_data)
	for i in edits.size():
		_paint_cel(cels[i] as PixelCel, edits[i].points, edits[i].colors)
	var redo_data := {}
	project.serialize_cel_undo_data(cels, redo_data)
	# Without a frame and a layer, Pixelorama refreshes every cel.
	var frame: int = edits[0].frame if edits.size() == 1 else -1
	var layer: int = edits[0].layer if edits.size() == 1 else -1
	# Pixelorama only refreshes textures on undo for the action names it knows, like "Draw".
	project.undo_redo.create_action("Draw")
	project.deserialize_cel_undo_data(redo_data, undo_data)
	project.undo_redo.add_do_method(Global.undo_or_redo.bind(false, frame, layer))
	project.undo_redo.add_undo_method(Global.undo_or_redo.bind(true, frame, layer))
	project.undo_redo.commit_action()


func _paint_cel(cel: PixelCel, points: Array[Vector2i], colors: PackedColorArray) -> void:
	var bounds := Rect2i(points[0], Vector2i.ONE)
	for point in points:
		bounds = bounds.merge(Rect2i(point, Vector2i.ONE))
	# Not ensure_canvas_rect_in_bounds: on an emptied cel it can grow the image past the canvas.
	cel.ensure_canvas_point_in_bounds(bounds.end - Vector2i.ONE, false)
	cel.ensure_canvas_point_in_bounds(bounds.position, false)
	for i in points.size():
		cel.image.set_pixelv(points[i] - cel.offset, colors[i])


## Returns a PNG with every visible layer blended.
func render_frame(frame: int) -> PackedByteArray:
	var project := Global.current_project
	var image := project.new_empty_image()
	DrawingAlgos.blend_layers(image, project.frames[frame], Vector2i.ZERO, project)
	return image.save_png_to_buffer()


## The API puts the previous layer back in focus, so select the new one.
func add_layer(above: int, name: String) -> void:
	var project := Global.current_project
	var previous := project.layers.duplicate()
	ExtensionsApi.project.add_new_layer(above)
	for layer in project.layers:
		if layer in previous:
			continue
		if not name.is_empty():
			layer.name = name
			var buttons: Container = Global.animation_timeline.layer_vbox
			buttons.get_child(buttons.get_child_count() - 1 - layer.index).label.text = name
		ExtensionsApi.project.select_cels([[project.current_frame, layer.index]])
		return


func add_frame(after: int) -> void:
	ExtensionsApi.project.add_new_frame(after)
	select_cel(after + 1, Global.current_project.current_layer)


func select_cel(frame: int, layer: int) -> void:
	ExtensionsApi.project.select_cels([[frame, layer]])


## Creates a project palette, which is not saved among the user's global ones. Pixelorama
## keeps palettes out of the undo history. Returns the name it ended up with.
func create_palette(name: String, colors: Array) -> String:
	var entries := []
	for i in colors.size():
		entries.append({"color": Color.html(colors[i]), "index": i})
	var data := {"colors": entries, "width": 8, "height": ceili(colors.size() / 8.0)}
	ExtensionsApi.palette.create_palette_from_data(name, data, false)
	return Palettes.current_palette.name


## Runs an edit of ours and returns how many undo steps it created.
func track(edit: Callable) -> int:
	var history := _get_history()
	var before: int = history.agent_steps if not history.user_changed else 0
	history.agent_steps = before
	history.user_changed = false
	_is_agent_acting = true
	edit.call()
	_is_agent_acting = false
	if history.agent_steps != before:
		history.redo_user = 0
		history.redo_agent = 0
	return history.agent_steps - before


func has_user_changes() -> bool:
	return _get_history().user_changed


## Without force, stops where our own steps end. Returns how many steps it undid.
func undo(steps: int, force: bool) -> int:
	var project := Global.current_project
	var history := _get_history()
	var owned: int = history.agent_steps
	var limit := steps if force else mini(steps, owned)
	var undone := 0
	_is_agent_acting = true
	while undone < limit and project.undo_redo.has_undo():
		var version := project.undo_redo.get_version()
		project.commit_undo()
		if project.undo_redo.get_version() == version:
			break
		undone += 1
	_is_agent_acting = false
	history.agent_steps = maxi(0, owned - undone)
	history.user_changed = history.agent_steps == 0 and project.undo_redo.has_undo()
	history.redo_agent += mini(owned, undone)
	history.redo_user += maxi(0, undone - owned)
	return undone


func _get_history() -> Dictionary:
	var project := Global.current_project
	var id := project.get_instance_id()
	if not _histories.has(id):
		_histories[id] = {
			"agent_steps": 0,
			"user_changed": project.undo_redo.has_undo(),
			"redo_user": 0,
			"redo_agent": 0,
		}
		project.undo_redo.version_changed.connect(_on_version_changed.bind(id))
	return _histories[id]


func _on_version_changed(id: int) -> void:
	if not _is_agent_acting:
		_histories[id].agent_steps = 0
		_histories[id].user_changed = true
		_histories[id].redo_user = 0
		_histories[id].redo_agent = 0
		return
	_histories[id].agent_steps += 1
