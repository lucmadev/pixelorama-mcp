extends RefCounted
## The only file that touches Pixelorama internals. Checked against v1.2.4.


func get_status() -> Dictionary:
	var project := Global.current_project
	var layers := []
	for layer in project.layers:
		layers.append(
			{
				"index": layer.index,
				"name": layer.name,
				"visible": layer.is_visible_in_hierarchy(),
				"locked": layer.is_locked_in_hierarchy(),
			}
		)
	return {
		"pixelorama_version": ExtensionsApi.general.get_pixelorama_version(),
		"api_version": ExtensionsApi.get_api_version(),
		"project":
		{
			"name": project.name,
			"width": project.size.x,
			"height": project.size.y,
			"layers": layers,
			"frame_count": project.frames.size(),
			"current_frame": project.current_frame,
			"current_layer": project.current_layer,
		},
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


## Paints the way native tools do, as one undo step. Returns the number of undo steps.
func paint(
	frame: int, layer: int, points: Array[Vector2i], colors: PackedColorArray
) -> int:
	var project := Global.current_project
	var cel := project.frames[frame].cels[layer] as PixelCel
	var cels: Array[BaseCel] = [cel]
	var undo_data := {}
	project.serialize_cel_undo_data(cels, undo_data)
	var bounds := Rect2i(points[0], Vector2i.ONE)
	for point in points:
		bounds = bounds.merge(Rect2i(point, Vector2i.ONE))
	# Not ensure_canvas_rect_in_bounds: on an emptied cel it can grow the image past the canvas.
	cel.ensure_canvas_point_in_bounds(bounds.end - Vector2i.ONE, false)
	cel.ensure_canvas_point_in_bounds(bounds.position, false)
	for i in points.size():
		cel.image.set_pixelv(points[i] - cel.offset, colors[i])
	var redo_data := {}
	project.serialize_cel_undo_data(cels, redo_data)
	# Pixelorama only refreshes textures on undo for the action names it knows, like "Draw".
	project.undo_redo.create_action("Draw")
	project.deserialize_cel_undo_data(redo_data, undo_data)
	project.undo_redo.add_do_method(Global.undo_or_redo.bind(false, frame, layer))
	project.undo_redo.add_undo_method(Global.undo_or_redo.bind(true, frame, layer))
	project.undo_redo.commit_action()
	return 1


## Returns a PNG with every visible layer blended.
func render_frame(frame: int) -> PackedByteArray:
	var project := Global.current_project
	var image := project.new_empty_image()
	DrawingAlgos.blend_layers(image, project.frames[frame], Vector2i.ZERO, project)
	return image.save_png_to_buffer()
