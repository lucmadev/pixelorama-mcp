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


func get_project_count() -> int:
	return Global.projects.size()


func get_project_index() -> int:
	return Global.current_project_index


func get_project_info(index: int) -> Dictionary:
	var project := Global.projects[index]
	var tags := []
	for tag in project.animation_tags:
		# Pixelorama numbers the frames of a tag from 1.
		tags.append({"name": tag.name, "first": tag.from - 1, "last": tag.to - 1})
	return (
		_describe(project)
		. merged(
			{
				"path": project.save_path,
				"unsaved_changes": project.has_changed,
				"fps": project.fps,
				"frame_durations": project.frames.map(func(frame: Frame): return frame.duration),
				"tags": tags,
				"palettes": project.palettes.keys(),
			}
		)
	)


func list_projects() -> Array:
	var projects := []
	for i in Global.projects.size():
		var project := Global.projects[i]
		projects.append(
			{
				"index": i,
				"name": project.name,
				"width": project.size.x,
				"height": project.size.y,
				"unsaved_changes": project.has_changed,
				"current": project == Global.current_project,
			}
		)
	return projects


func switch_project(index: int) -> void:
	Global.tabs.current_tab = index


## Opens the file in a new tab, or focuses it if it is already open. Returns whether it was,
## or null if Pixelorama could not open it.
func open_project(path: String) -> Variant:
	for i in Global.projects.size():
		if _is_same_file(Global.projects[i].save_path, path):
			switch_project(i)
			return true
	var count := Global.projects.size()
	# By default it reuses the current project if it is empty, along with its undo history.
	OpenSave.open_pxo_file(path, false, false)
	return false if Global.projects.size() == count + 1 else null


func _is_same_file(a: String, b: String) -> bool:
	if OS.get_name() == "Windows":
		return a.simplify_path().to_lower() == b.simplify_path().to_lower()
	return a.simplify_path() == b.simplify_path()


func save_project(path: String) -> bool:
	return OpenSave.save_pxo_file(path, false)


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


## Returns the cel as a PNG the size of the canvas, or an empty array if it has no pixels.
func get_cel_image(frame: int, layer: int) -> PackedByteArray:
	var project := Global.current_project
	var cel := project.frames[frame].cels[layer]
	if not cel is PixelCel:
		return PackedByteArray()
	var pixels := Image.new()
	pixels.copy_from(cel.get_image())
	pixels.convert(Image.FORMAT_RGBA8)
	var image := Image.create(project.size.x, project.size.y, false, Image.FORMAT_RGBA8)
	image.blit_rect(pixels, Rect2i(Vector2i.ZERO, pixels.get_size()), cel.offset)
	return image.save_png_to_buffer()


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


## Returns [code, message] if the layer can't be removed, or an empty array.
func get_remove_problem(index: int) -> Array:
	var project := Global.current_project
	var layer := project.layers[index]
	if layer.is_locked_in_hierarchy():
		return ["LOCKED", "layer %s is locked" % index]
	if layer.get_child_count(true) + 1 == project.layers.size():
		return ["INVALID_PARAMS", "a project needs at least one layer"]
	return []


## The timeline removes the selected layers.
func remove_layer(index: int) -> void:
	ExtensionsApi.project.select_cels([[Global.current_project.current_frame, index]])
	Global.animation_timeline._on_RemoveLayer_pressed()


func rename_layer(index: int, name: String) -> void:
	_set_layer_property(index, "Rename Layer", "name", name)


## Pixelorama leaves this out of the undo history by default, but ours are always undoable.
func set_layer_visible(index: int, visible: bool) -> void:
	_set_layer_property(index, "Change Layer Visibility", "visible", visible)


func _set_layer_property(index: int, action: String, property: String, value: Variant) -> void:
	var project := Global.current_project
	var layer := project.layers[index]
	if layer.get(property) == value:
		return
	project.undo_redo.create_action(action)
	project.undo_redo.add_do_property(layer, property, value)
	project.undo_redo.add_undo_property(layer, property, layer.get(property))
	project.undo_redo.add_do_property(Global.canvas, "update_all_layers", true)
	project.undo_redo.add_undo_property(Global.canvas, "update_all_layers", true)
	project.undo_redo.add_do_method(Global.undo_or_redo.bind(false))
	project.undo_redo.add_undo_method(Global.undo_or_redo.bind(true))
	project.undo_redo.commit_action()


func get_child_count(index: int) -> int:
	return Global.current_project.layers[index].get_child_count(true)


## A group moves with everything in it, which sits right below the group.
func move_layer(index: int, to: int) -> void:
	if index == to:
		return
	var project := Global.current_project
	var layer := project.layers[index]
	var child_count := layer.get_child_count(true)
	var from_indices := PackedInt32Array(range(index - child_count, index + 1))
	var to_indices := PackedInt32Array(range(to - child_count, to + 1))
	var from_parents := []
	for i in from_indices:
		from_parents.append(project.layers[i].parent)
	var to_parents := from_parents.duplicate()
	to_parents[-1] = _find_parent(layer, to - child_count)
	project.undo_redo.create_action("Change Layer Order")
	project.undo_redo.add_do_method(project.move_layers.bind(from_indices, to_indices, to_parents))
	project.undo_redo.add_undo_method(
		project.move_layers.bind(to_indices, from_indices, from_parents)
	)
	project.undo_redo.add_do_method(project.change_cel.bind(-1, to))
	project.undo_redo.add_undo_method(project.change_cel.bind(-1, project.current_layer))
	project.undo_redo.add_do_method(Global.undo_or_redo.bind(false))
	project.undo_redo.add_undo_method(Global.undo_or_redo.bind(true))
	project.undo_redo.commit_action()


## The parent a layer must have at a position, counted without the layer and its children, so
## that no group is split. If several fit, keeps the one it has.
func _find_parent(layer: BaseLayer, position: int) -> BaseLayer:
	var others: Array[BaseLayer] = []
	for other in Global.current_project.layers:
		if other != layer and not layer.is_ancestor_of(other):
			others.append(other)
	if position >= others.size():
		return null
	var below: BaseLayer = others[position - 1] if position > 0 else null
	var candidate: BaseLayer = others[position]
	if not candidate is GroupLayer:
		candidate = candidate.parent
	var valid := [candidate]
	# Below the last layer of a group, its outer groups fit too.
	while candidate != null and (below == null or not candidate.is_ancestor_of(below)):
		candidate = candidate.parent
		valid.append(candidate)
	return layer.parent if layer.parent in valid else valid[0]


func add_frame(after: int) -> void:
	ExtensionsApi.project.add_new_frame(after)
	select_cel(after + 1, Global.current_project.current_layer)


func duplicate_frame(frame: int) -> void:
	Global.animation_timeline.copy_frames([frame], -1, false)
	select_cel(frame + 1, Global.current_project.current_layer)


func remove_frame(frame: int) -> void:
	Global.animation_timeline.delete_frames(PackedInt32Array([frame]))


func select_cel(frame: int, layer: int) -> void:
	ExtensionsApi.project.select_cels([[frame, layer]])


## Pixelorama keeps the speed out of the undo history.
func set_fps(fps: float) -> float:
	Global.animation_timeline.fps_spinbox.value = fps
	Global.current_project.has_changed = true
	return Global.current_project.fps


## Creates a project palette, which is not saved among the user's global ones. Pixelorama
## keeps palettes out of the undo history. Returns the name it ended up with.
func create_palette(name: String, colors: Array) -> String:
	var entries := []
	for i in colors.size():
		entries.append({"color": Color.html(colors[i]), "index": i})
	var data := {"colors": entries, "width": 8, "height": ceili(colors.size() / 8.0)}
	ExtensionsApi.palette.create_palette_from_data(name, data, false)
	return Palettes.current_palette.name


func has_palette(name: String) -> bool:
	return Palettes.does_palette_exist(name)


func select_palette(name: String) -> void:
	Palettes.select_palette(name)


## Lists the palettes and the colors of the one with that name, or of the current one.
func list_palettes(name: String) -> Dictionary:
	var project := Global.current_project
	var palette := Palettes.current_palette
	if not name.is_empty():
		palette = Palettes.palettes.get(name, project.palettes.get(name))
	var colors := []
	if palette != null:
		var indices := palette.colors.keys()
		indices.sort()
		for index: int in indices:
			colors.append("#" + palette.colors[index].color.to_html())
	return {
		"project": project.palettes.keys(),
		"global": Palettes.palettes.keys(),
		"current": palette.name if palette != null else null,
		"colors": colors,
	}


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


## Redoes only what undo() undid. Returns how many steps it redid.
func redo(steps: int) -> int:
	var project := Global.current_project
	var history := _get_history()
	var owned: int = history.agent_steps
	var limit := mini(steps, history.redo_user + history.redo_agent)
	var redone := 0
	_is_agent_acting = true
	while redone < limit and project.undo_redo.has_redo():
		project.commit_redo()
		redone += 1
		if history.redo_user > 0:
			history.redo_user -= 1
			history.user_changed = true
		else:
			history.redo_agent -= 1
			history.user_changed = false
			owned += 1
	_is_agent_acting = false
	history.agent_steps = owned
	return redone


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
