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
