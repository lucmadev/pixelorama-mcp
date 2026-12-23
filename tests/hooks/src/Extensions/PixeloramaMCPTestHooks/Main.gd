extends Node
## Plays the user's part in live tests: strokes, Ctrl+Z and window state.

var _server := TCPServer.new()


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_server.listen(int(OS.get_environment("PIXELORAMA_MCP_PORT")) + 1, "127.0.0.1")


func _process(_delta: float) -> void:
	if not _server.is_connection_available():
		return
	var peer := _server.take_connection()
	peer.set_no_delay(true)
	var line := ""
	while not line.ends_with("\n"):
		line += peer.get_utf8_string(1)
	var request: Dictionary = JSON.parse_string(line)
	var result: Variant = await call(request.method, request.get("params", {}))
	peer.put_data((JSON.stringify(result) + "\n").to_utf8_buffer())


func state(_params: Dictionary) -> Dictionary:
	return {
		"paused": get_tree().paused,
		"minimized": get_window().mode == Window.MODE_MINIMIZED,
		"hwnd": DisplayServer.window_get_native_handle(DisplayServer.WINDOW_HANDLE),
		"user_dir": OS.get_user_data_dir(),
		"undo_version": Global.current_project.undo_redo.get_version(),
		"global_palettes": Palettes.palettes.keys(),
		"project_palettes": Global.current_project.palettes.keys(),
		"project_count": Global.projects.size(),
	}


## Moving the mouse over the window unpauses it, so tests can't rely on the real focus alone.
func lose_focus(_params: Dictionary) -> bool:
	get_tree().root.propagate_notification(NOTIFICATION_APPLICATION_FOCUS_OUT)
	return true


## Presses the real shortcut, so the whole Edit > Undo path runs.
func ctrl_z(_params: Dictionary) -> bool:
	var was_paused := get_tree().paused
	get_tree().paused = false
	for pressed in [true, false]:
		var event := InputEventKey.new()
		event.keycode = KEY_Z
		event.physical_keycode = KEY_Z
		event.ctrl_pressed = true
		event.pressed = pressed
		Input.parse_input_event(event)
		await get_tree().process_frame
		await get_tree().process_frame
	get_tree().paused = was_paused
	return true


## Draws with a native tool ("Pencil" or "Eraser") from one point to another.
func stroke(params: Dictionary) -> bool:
	begin_stroke(params)
	return end_stroke(params)


func begin_stroke(params: Dictionary) -> bool:
	Tools.assign_tool(params.tool, MOUSE_BUTTON_LEFT)
	Tools.assign_color(Color(params.get("color", "#ff00ff")), MOUSE_BUTTON_LEFT)
	Tools.active_button = MOUSE_BUTTON_LEFT
	Tools._slots[MOUSE_BUTTON_LEFT].tool_node.draw_start(_point(params.from))
	return true


func end_stroke(params: Dictionary) -> bool:
	var tool_node: Node = Tools._slots[MOUSE_BUTTON_LEFT].tool_node
	tool_node.draw_move(_point(params.to))
	tool_node.draw_end(_point(params.to))
	Tools.active_button = -1
	return true


func set_layer(params: Dictionary) -> bool:
	Global.current_project.layers[params.layer].set(params.property, params.value)
	return true


## Adds a group above a layer, and puts that layer and the count - 1 below it inside.
func add_group(params: Dictionary) -> bool:
	ExtensionsApi.project.add_new_layer(params.above, params.name, Global.LayerTypes.GROUP)
	var layers := Global.current_project.layers
	for i in range(params.above - params.count + 1, params.above + 1):
		layers[i].parent = layers[params.above + 1]
	return true


func add_tag(params: Dictionary) -> bool:
	var project := Global.current_project
	var tags := project.animation_tags.duplicate()
	tags.append(AnimationTag.new(params.name, Color.RED, params.from, params.to))
	project.animation_tags = tags
	return true


## What the timeline shows for each layer, from the bottom up.
func layer_labels(_params: Dictionary) -> Array:
	var labels := []
	for button in Global.animation_timeline.layer_vbox.get_children():
		if not button.is_queued_for_deletion():
			labels.push_front(button.label.text)
	return labels


## The cel's pixels in canvas coordinates, by row. Invisible pixels all read #00000000.
func cel_pixels(params: Dictionary) -> Array:
	var project := Global.current_project
	var cel := project.frames[params.frame].cels[params.layer]
	var image := cel.get_image()
	var rows := []
	for y in project.size.y:
		var row := []
		for x in project.size.x:
			var point := Vector2i(x, y) - cel.offset
			var inside := Rect2i(Vector2i.ZERO, image.get_size()).has_point(point)
			var color := image.get_pixelv(point) if inside else Color.TRANSPARENT
			row.append("#" + color.to_html() if color.a > 0 else "#00000000")
		rows.append(row)
	return rows


func cel_bounds(params: Dictionary) -> Array:
	var cel := Global.current_project.frames[params.frame].cels[params.layer]
	var image_size := cel.get_image().get_size()
	return [cel.offset.x, cel.offset.y, image_size.x, image_size.y]


func _point(value: Array) -> Vector2i:
	return Vector2i(value[0], value[1])
