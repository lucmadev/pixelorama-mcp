extends RefCounted
## Validates each command's parameters and runs it through the adapter.

const Adapter := preload("Adapter.gd")

var _adapter := Adapter.new()
var _handlers: Dictionary[String, Callable] = {
	"status": _status,
}


static func success(result: Dictionary, undo_steps := 0) -> Dictionary:
	return {"ok": true, "result": result, "undo_steps": undo_steps}


static func failure(code: String, message: String) -> Dictionary:
	return {"ok": false, "error": {"code": code, "message": message}}


func run(method: String, params: Dictionary) -> Variant:
	if not _handlers.has(method):
		return failure("UNSUPPORTED", "unknown method: %s" % method)
	return _handlers[method].call(params)


func _status(_params: Dictionary) -> Dictionary:
	return success(_adapter.get_status())
