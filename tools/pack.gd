extends SceneTree
## Packs an extension folder: godot --headless --script tools/pack.gd -- <root> <output.pck>


func _init() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() != 2:
		printerr("usage: pack.gd -- <extension root> <output.pck>")
		quit(1)
		return
	var packer := PCKPacker.new()
	var ok := packer.pck_start(args[1]) == OK
	ok = ok and _add_dir(packer, args[0], "")
	ok = ok and packer.flush() == OK
	quit(0 if ok else 1)


func _add_dir(packer: PCKPacker, root: String, relative: String) -> bool:
	var dir := root.path_join(relative)
	for file in DirAccess.get_files_at(dir):
		var path := relative.path_join(file)
		if packer.add_file("res://" + path, root.path_join(path)) != OK:
			printerr("could not add " + path)
			return false
	for child in DirAccess.get_directories_at(dir):
		if not _add_dir(packer, root, relative.path_join(child)):
			return false
	return true
