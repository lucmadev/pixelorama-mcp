extends RefCounted
## Validates each command's parameters and runs it through the adapter.

const Adapter := preload("Adapter.gd")

const MAX_SIDE := 256
const MAX_UNDO := 50
const MAX_COLORS := 64
const MAX_FPS := 144

var _adapter := Adapter.new()
var _handlers: Dictionary[String, Callable] = {
	"status": _status,
	"project_new": _project_new,
	"project_open": _project_open,
	"project_save": _project_save,
	"project_list": _project_list,
	"project_switch": _project_switch,
	"project_info": _project_info,
	"pixels_set": _pixels_set,
	"cels_paint": _cels_paint,
	"canvas_screenshot": _canvas_screenshot,
	"cel_get_image": _cel_get_image,
	"layer_add": _layer_add,
	"layer_remove": _layer_remove,
	"layer_rename": _layer_rename,
	"layer_move": _layer_move,
	"layer_set_visible": _layer_set_visible,
	"frame_add": _frame_add,
	"frame_duplicate": _frame_duplicate,
	"frame_remove": _frame_remove,
	"frame_select": _frame_select,
	"animation_set_fps": _animation_set_fps,
	"palette_create": _palette_create,
	"palette_list": _palette_list,
	"palette_select": _palette_select,
	"undo": _undo,
	"redo": _redo,
}
## Commands that can run while the user is in the middle of an edit.
var _read_only := [
	"status", "project_list", "project_info", "canvas_screenshot", "cel_get_image", "palette_list"
]


static func success(result: Dictionary, undo_steps := 0) -> Dictionary:
	return {"ok": true, "result": result, "undo_steps": undo_steps}


static func failure(code: String, message: String) -> Dictionary:
	return {"ok": false, "error": {"code": code, "message": message}}


func run(method: String, params: Dictionary) -> Variant:
	if not _handlers.has(method):
		return failure("UNSUPPORTED", "unknown method: %s" % method)
	if not method in _read_only and _adapter.is_user_editing():
		return failure("BUSY", "the user is in the middle of an edit; try again in a moment")
	return _handlers[method].call(params)


func _status(_params: Dictionary) -> Dictionary:
	return success(_adapter.get_status())


func _project_new(params: Dictionary) -> Dictionary:
	var name: Variant = params.get("name")
	if not name is String or not name.is_valid_filename():
		return failure("INVALID_PARAMS", "name must be a valid file name")
	for key in ["width", "height"]:
		if not _is_int(params.get(key)) or params[key] < 1 or params[key] > MAX_SIDE:
			return failure("INVALID_PARAMS", "%s must be from 1 to %s" % [key, MAX_SIDE])
	var fill: Variant = params.get("fill_color", "#00000000")
	if not _is_color(fill):
		return failure("INVALID_PARAMS", "fill_color must be a hex color")
	_adapter.new_project(name, Vector2i(params.width, params.height), Color.html(fill))
	return success(_adapter.get_status().project)


## The Python server checks that the path is in its folder and that the file is a project.
func _project_open(params: Dictionary) -> Dictionary:
	var path: Variant = params.get("path")
	if not _is_project_path(path) or not FileAccess.file_exists(path):
		return failure("INVALID_PARAMS", "path must be an existing .pxo file")
	var already_open: Variant = _adapter.open_project(path)
	if already_open == null:
		return failure("INVALID_FILE", "Pixelorama could not open the file")
	return success(_adapter.get_status().project.merged({"already_open": already_open}))


func _project_save(params: Dictionary) -> Dictionary:
	var path: Variant = params.get("path")
	if not _is_project_path(path):
		return failure("INVALID_PARAMS", "path must be an absolute path to a .pxo file")
	if not _adapter.save_project(path):
		return failure("SAVE_FAILED", "Pixelorama could not save the file")
	return success({})


func _project_list(_params: Dictionary) -> Dictionary:
	return success({"projects": _adapter.list_projects()})


func _project_switch(params: Dictionary) -> Dictionary:
	if params.get("project") == null:
		return failure("INVALID_PARAMS", "project is missing")
	var project := _resolve_project(params)
	if project.has("error"):
		return project
	_adapter.switch_project(project.index)
	return success(_adapter.get_status().project)


func _project_info(params: Dictionary) -> Dictionary:
	var project := _resolve_project(params)
	if project.has("error"):
		return project
	return success(_adapter.get_project_info(project.index))


func _resolve_project(params: Dictionary) -> Dictionary:
	var index: Variant = params.get("project")
	if index == null:
		return {"index": _adapter.get_project_index()}
	if not _is_int(index):
		return failure("INVALID_PARAMS", "project must be an integer")
	var count := _adapter.get_project_count()
	if index < 0 or index >= count:
		return failure(
			"OUT_OF_RANGE",
			"project %s does not exist; there are %s (0 to %s)" % [int(index), count, count - 1]
		)
	return {"index": int(index)}


func _pixels_set(params: Dictionary) -> Dictionary:
	var edit := _parse_edit(params)
	if edit.has("error"):
		return edit
	var edits: Array[Dictionary] = [edit]
	var steps := _adapter.track(_adapter.paint.bind(edits))
	return success(
		{"frame": edit.frame, "layer": edit.layer, "painted": edit.points.size()}, steps
	)


## Paints several cels as one undo step. Each one has the parameters of pixels_set.
func _cels_paint(params: Dictionary) -> Dictionary:
	var cels: Variant = params.get("cels")
	if not cels is Array or cels.is_empty():
		return failure("INVALID_PARAMS", "cels must be a non-empty list")
	var edits: Array[Dictionary] = []
	var painted := 0
	for cel: Variant in cels:
		if not cel is Dictionary:
			return failure("INVALID_PARAMS", "each cel must be an object")
		var edit := _parse_edit(cel)
		if edit.has("error"):
			return edit
		edits.append(edit)
		painted += edit.points.size()
	var steps := _adapter.track(_adapter.paint.bind(edits))
	return success({"cels": edits.size(), "painted": painted}, steps)


## pixels is a list of [x, y, "#rrggbbaa"]. All of it is checked before painting anything.
func _parse_edit(params: Dictionary) -> Dictionary:
	var target := _resolve_cel(params)
	if target.has("error"):
		return target
	var pixels: Variant = params.get("pixels")
	if not pixels is Array or pixels.is_empty():
		return failure("INVALID_PARAMS", "pixels must be a non-empty list")
	var problem := _adapter.get_paint_problem(target.frame, target.layer)
	if not problem.is_empty():
		return failure(problem[0], problem[1])
	var size := _adapter.get_project_size()
	var points: Array[Vector2i] = []
	var colors := PackedColorArray()
	for pixel: Variant in pixels:
		if (
			not pixel is Array
			or pixel.size() != 3
			or not _is_int(pixel[0])
			or not _is_int(pixel[1])
			or not _is_color(pixel[2])
		):
			return failure("INVALID_PARAMS", "each pixel must be [x, y, color]")
		var point := Vector2i(pixel[0], pixel[1])
		if not Rect2i(Vector2i.ZERO, size).has_point(point):
			return failure(
				"OUT_OF_RANGE",
				(
					"pixel (%s, %s) is outside the %sx%s canvas; nothing was painted"
					% [point.x, point.y, size.x, size.y]
				)
			)
		points.append(point)
		colors.append(Color.html(pixel[2]))
	return target.merged({"points": points, "colors": colors})


## Scaling and the coordinate grid are added on the Python side.
func _canvas_screenshot(params: Dictionary) -> Dictionary:
	var frame := _resolve_index(params, "frame", "frame")
	if frame.has("error"):
		return frame
	var png := _adapter.render_frame(frame.index)
	if png.is_empty():
		return failure("INTERNAL", "Pixelorama could not render the frame")
	return success({"frame": frame.index, "png": Marshalls.raw_to_base64(png)})


func _cel_get_image(params: Dictionary) -> Dictionary:
	var target := _resolve_cel(params)
	if target.has("error"):
		return target
	var png := _adapter.get_cel_image(target.frame, target.layer)
	if png.is_empty():
		return failure("WRONG_CEL_TYPE", "layer %s is not a pixel layer" % target.layer)
	return success(target.merged({"png": Marshalls.raw_to_base64(png)}))


func _layer_add(params: Dictionary) -> Dictionary:
	var above := _resolve_index(params, "above", "layer")
	if above.has("error"):
		return above
	var name: Variant = params.get("name")
	if name == null:
		name = ""
	if not name is String:
		return failure("INVALID_PARAMS", "name must be text")
	return _layer_position(_adapter.track(_adapter.add_layer.bind(above.index, name)))


func _layer_remove(params: Dictionary) -> Dictionary:
	var layer := _require_index(params, "layer", "layer")
	if layer.has("error"):
		return layer
	var problem := _adapter.get_remove_problem(layer.index)
	if not problem.is_empty():
		return failure(problem[0], problem[1])
	var steps := _adapter.track(_adapter.remove_layer.bind(layer.index))
	return _layer_position(steps)


func _layer_rename(params: Dictionary) -> Dictionary:
	var layer := _require_index(params, "layer", "layer")
	if layer.has("error"):
		return layer
	var name: Variant = params.get("name")
	if not name is String or name.strip_edges().is_empty():
		return failure("INVALID_PARAMS", "name must be non-empty text")
	var steps := _adapter.track(_adapter.rename_layer.bind(layer.index, name))
	return success({"layer": layer.index, "name": name}, steps)


func _layer_move(params: Dictionary) -> Dictionary:
	var layer := _require_index(params, "layer", "layer")
	if layer.has("error"):
		return layer
	var to := _require_index(params, "to", "layer")
	if to.has("error"):
		return to
	var child_count := _adapter.get_child_count(layer.index)
	if to.index < child_count:
		return failure(
			"OUT_OF_RANGE",
			"the group has %s layers below it, so its lowest index is %s" % [child_count, child_count]
		)
	var steps := _adapter.track(_adapter.move_layer.bind(layer.index, to.index))
	return success({"layer": to.index}, steps)


func _layer_set_visible(params: Dictionary) -> Dictionary:
	var layer := _require_index(params, "layer", "layer")
	if layer.has("error"):
		return layer
	var visible: Variant = params.get("visible")
	if not visible is bool:
		return failure("INVALID_PARAMS", "visible must be true or false")
	var steps := _adapter.track(_adapter.set_layer_visible.bind(layer.index, visible))
	return success({"layer": layer.index, "visible": visible}, steps)


func _layer_position(steps: int) -> Dictionary:
	var position := _adapter.get_position()
	return success({"layer": position.current_layer, "layer_count": position.layer_count}, steps)


func _frame_add(params: Dictionary) -> Dictionary:
	var after := _resolve_index(params, "after", "frame")
	if after.has("error"):
		return after
	return _frame_position(_adapter.track(_adapter.add_frame.bind(after.index)))


func _frame_duplicate(params: Dictionary) -> Dictionary:
	var frame := _resolve_index(params, "frame", "frame")
	if frame.has("error"):
		return frame
	return _frame_position(_adapter.track(_adapter.duplicate_frame.bind(frame.index)))


func _frame_remove(params: Dictionary) -> Dictionary:
	var frame := _require_index(params, "frame", "frame")
	if frame.has("error"):
		return frame
	if _adapter.get_position().frame_count == 1:
		return failure("INVALID_PARAMS", "a project needs at least one frame")
	return _frame_position(_adapter.track(_adapter.remove_frame.bind(frame.index)))


func _frame_select(params: Dictionary) -> Dictionary:
	var target := _resolve_cel(params)
	if target.has("error"):
		return target
	_adapter.select_cel(target.frame, target.layer)
	return success(target)


func _frame_position(steps: int) -> Dictionary:
	var position := _adapter.get_position()
	return success({"frame": position.current_frame, "frame_count": position.frame_count}, steps)


func _animation_set_fps(params: Dictionary) -> Dictionary:
	var fps: Variant = params.get("fps")
	if not (fps is float or fps is int) or fps < 1 or fps > MAX_FPS:
		return failure("INVALID_PARAMS", "fps must be from 1 to %s" % MAX_FPS)
	return success({"fps": _adapter.set_fps(fps)})


func _palette_create(params: Dictionary) -> Dictionary:
	var name: Variant = params.get("name")
	if not name is String or name.strip_edges().is_empty():
		return failure("INVALID_PARAMS", "name must be non-empty text")
	var colors: Variant = params.get("colors")
	if not colors is Array or colors.is_empty() or colors.size() > MAX_COLORS:
		return failure("INVALID_PARAMS", "colors must have from 1 to %s items" % MAX_COLORS)
	if not colors.all(_is_color):
		return failure("INVALID_PARAMS", "colors must be hex colors")
	return success({"name": _adapter.create_palette(name, colors)})


func _palette_list(params: Dictionary) -> Dictionary:
	var name: Variant = params.get("name")
	if name == null:
		return success(_adapter.list_palettes(""))
	return success(_adapter.list_palettes(name)) if _is_palette(name) else _no_palette(name)


func _palette_select(params: Dictionary) -> Dictionary:
	var name: Variant = params.get("name")
	if not _is_palette(name):
		return _no_palette(name)
	_adapter.select_palette(name)
	return success({"name": name})


func _is_palette(name: Variant) -> bool:
	return name is String and not name.is_empty() and _adapter.has_palette(name)


func _no_palette(name: Variant) -> Dictionary:
	return failure("INVALID_PARAMS", "there is no palette named %s" % JSON.stringify(name))


func _undo(params: Dictionary) -> Dictionary:
	var steps: Variant = params.get("steps", 1)
	if not _is_step_count(steps):
		return failure("INVALID_PARAMS", "steps must be from 1 to %s" % MAX_UNDO)
	var force: bool = params.get("force", false) == true
	if _adapter.has_user_changes() and not force:
		return failure(
			"USER_CHANGED",
			"the user edited the project after your last change; undoing would discard their work"
		)
	return success({"undone": _adapter.undo(int(steps), force)})


func _redo(params: Dictionary) -> Dictionary:
	var steps: Variant = params.get("steps", 1)
	if not _is_step_count(steps):
		return failure("INVALID_PARAMS", "steps must be from 1 to %s" % MAX_UNDO)
	return success({"redone": _adapter.redo(int(steps))})


## Returns {frame, layer}, using the current cel for whatever is missing, or a failure.
func _resolve_cel(params: Dictionary) -> Dictionary:
	var frame := _resolve_index(params, "frame", "frame")
	if frame.has("error"):
		return frame
	var layer := _resolve_index(params, "layer", "layer")
	if layer.has("error"):
		return layer
	return {"frame": frame.index, "layer": layer.index}


## Like _resolve_index, but without a default.
func _require_index(params: Dictionary, key: String, kind: String) -> Dictionary:
	if params.get(key) == null:
		return failure("INVALID_PARAMS", "%s is missing" % key)
	return _resolve_index(params, key, kind)


## Returns {index} for the frame or layer that params[key] names, or a failure.
func _resolve_index(params: Dictionary, key: String, kind: String) -> Dictionary:
	var project: Dictionary = _adapter.get_position()
	var index: Variant = params.get(key)
	if index == null:
		return {"index": project["current_" + kind]}
	if not _is_int(index):
		return failure("INVALID_PARAMS", "%s must be an integer" % key)
	var count: int = project[kind + "_count"]
	if index < 0 or index >= count:
		return failure(
			"OUT_OF_RANGE",
			"%s %s does not exist; there are %s (0 to %s)" % [kind, int(index), count, count - 1]
		)
	return {"index": int(index)}


## JSON numbers can arrive as floats.
func _is_int(value: Variant) -> bool:
	return value is int or (value is float and value == floorf(value))


func _is_step_count(value: Variant) -> bool:
	return _is_int(value) and value >= 1 and value <= MAX_UNDO


func _is_project_path(value: Variant) -> bool:
	return value is String and value.is_absolute_path() and value.to_lower().ends_with(".pxo")


func _is_color(value: Variant) -> bool:
	return value is String and value.begins_with("#") and Color.html_is_valid(value)
