extends Node
## Local TCP server: one JSON object per line, one client at a time.
## Further clients wait in the listen backlog until the current one leaves.

const Commands := preload("Commands.gd")

const PROTOCOL := 2
const DEFAULT_PORT := 8765
const TOKEN_DIR := "user://pixelorama_mcp"
const TOKEN_PATH := TOKEN_DIR + "/token"
const MAX_LINE_BYTES := 16 * 1024 * 1024
const AUTH_TIMEOUT_MS := 3000
const IDLE_TIMEOUT_MS := 30000

var _server := TCPServer.new()
var _commands := Commands.new()
var _token_hash := ""
var _peer: StreamPeerTCP
var _inbox := PackedByteArray()
var _outbox := PackedByteArray()
var _authenticated := false
var _closing := false
var _last_activity := 0


func _ready() -> void:
	# Pixelorama pauses the tree when it loses focus, which is the normal case here.
	process_mode = Node.PROCESS_MODE_ALWAYS
	var port := _get_port()
	var err := _server.listen(port, "127.0.0.1")
	if err != OK:
		set_process(false)
		Global.popup_error(
			"Pixelorama MCP could not listen on port %s (%s)." % [port, error_string(err)]
		)
		return
	# Written only once we own the port, so a second Pixelorama can't replace a token in use.
	if not _write_token():
		_server.stop()
		set_process(false)
		Global.popup_error("Pixelorama MCP could not write its token file.")
		return
	var token_path := ProjectSettings.globalize_path(TOKEN_PATH)
	print("Pixelorama MCP listening on 127.0.0.1:%s, token file: %s" % [port, token_path])
	Global.notification_label("Pixelorama MCP ready. Token file: %s" % token_path)


func _exit_tree() -> void:
	_drop_peer()
	_server.stop()


func _process(_delta: float) -> void:
	if _peer == null:
		if not _server.is_connection_available():
			return
		_peer = _server.take_connection()
		_last_activity = Time.get_ticks_msec()
	_peer.poll()
	if _peer.get_status() != StreamPeerTCP.STATUS_CONNECTED:
		_drop_peer()
		return
	_flush()
	if _peer == null:
		return
	if _closing:
		if _outbox.is_empty():
			_drop_peer()
		return
	_receive()
	if _peer == null:
		return
	_flush()
	var timeout := IDLE_TIMEOUT_MS if _authenticated else AUTH_TIMEOUT_MS
	if _peer != null and Time.get_ticks_msec() - _last_activity > timeout:
		_drop_peer()


func _get_port() -> int:
	var value := OS.get_environment("PIXELORAMA_MCP_PORT")
	if value.is_valid_int() and int(value) > 0 and int(value) < 65536:
		return int(value)
	return DEFAULT_PORT


func _write_token() -> bool:
	var token := Crypto.new().generate_random_bytes(32).hex_encode()
	DirAccess.make_dir_recursive_absolute(TOKEN_DIR)
	var file := FileAccess.open(TOKEN_PATH, FileAccess.WRITE)
	if file == null:
		return false
	file.store_string(token)
	file.close()
	_token_hash = token.sha256_text()
	return true


func _receive() -> void:
	var available := _peer.get_available_bytes()
	if available > 0:
		var chunk := _peer.get_data(available)
		if chunk[0] != OK:
			_drop_peer()
			return
		_inbox.append_array(chunk[1])
		_last_activity = Time.get_ticks_msec()
	var start := 0
	while not _closing:
		var end := _inbox.find(10, start)
		if end == -1:
			break
		_handle_line(_inbox.slice(start, end).get_string_from_utf8())
		start = end + 1
	if start > 0:
		_inbox = _inbox.slice(start)
	if _inbox.size() > MAX_LINE_BYTES:
		_reply(null, Commands.failure("INVALID_PARAMS", "message is too long"))
		_closing = true


func _handle_line(line: String) -> void:
	var json := JSON.new()
	var parsed := json.parse(line) == OK and json.data is Dictionary
	var message: Dictionary = json.data if parsed else {}
	var id: Variant = message.get("id")
	var method: Variant = message.get("method")
	var params: Variant = message.get("params", {})
	if not _authenticated:
		_authenticate(id, method, params)
		return
	if not method is String or not params is Dictionary:
		_reply(id, Commands.failure("INVALID_PARAMS", "expected a JSON object with a method"))
		return
	var response: Variant = _commands.run(method, params)
	# A GDScript runtime error aborts the call and yields null or an empty dictionary.
	if not response is Dictionary or not response.has("ok"):
		response = Commands.failure("INTERNAL", "%s failed; see Pixelorama's log" % method)
	_reply(id, response)


func _authenticate(id: Variant, method: Variant, params: Variant) -> void:
	var valid: bool = method is String and method == "auth" and params is Dictionary
	var token: Variant = params.get("token") if valid else null
	if not token is String or token.sha256_text() != _token_hash:
		_reply(id, Commands.failure("UNAUTHORIZED", "missing or wrong token"))
		_closing = true
		return
	if params.get("protocol") != PROTOCOL:
		_reply(id, Commands.failure("UNSUPPORTED", "this extension speaks protocol %s" % PROTOCOL))
		_closing = true
		return
	_authenticated = true
	_reply(id, Commands.success({"protocol": PROTOCOL}))


func _reply(id: Variant, response: Dictionary) -> void:
	response["id"] = int(id) if id is float else id
	_outbox.append_array((JSON.stringify(response) + "\n").to_utf8_buffer())


## Sends without blocking, so a stalled client can't freeze Pixelorama.
func _flush() -> void:
	if _outbox.is_empty():
		return
	var sent := _peer.put_partial_data(_outbox)
	if sent[0] != OK:
		_drop_peer()
		return
	if sent[1] > 0:
		_outbox = _outbox.slice(sent[1])
		_last_activity = Time.get_ticks_msec()


func _drop_peer() -> void:
	if _peer != null:
		_peer.disconnect_from_host()
	_peer = null
	_inbox.clear()
	_outbox.clear()
	_authenticated = false
	_closing = false
