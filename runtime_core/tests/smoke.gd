extends SceneTree

const Runtime = preload("res://runtime.gd")
var errors := 0

func check(value: bool, description: String) -> void:
	if not value:
		printerr("FAIL: ", description)
		errors += 1

func _initialize() -> void:
	call_deferred("run_tests")

func run_tests() -> void:
	var runtime := Runtime.new()
	root.add_child(runtime)
	runtime.save_path = "user://runtime_smoke_test.cfg"
	check(runtime.navigate(&"play"), "valid route")
	check(runtime.state["visits"] == 1, "visit count")
	check(not runtime.navigate(&"unknown"), "invalid route")
	check(runtime.screen == &"play", "invalid route does not alter state")
	check(runtime.set_variant(2), "valid variant")
	check(not runtime.set_variant(3), "invalid variant")
	runtime.set_sound(false)
	check(runtime.save_state() == OK, "save")
	runtime.set_variant(0)
	runtime.set_sound(true)
	check(runtime.load_state() == OK, "load")
	check(runtime.state["variant"] == 2 and not runtime.state["sound_enabled"], "state round trip")
	var cfg := ConfigFile.new()
	cfg.set_value("state", "version", 99)
	cfg.save(runtime.save_path)
	check(runtime.load_state() == ERR_INVALID_DATA, "invalid version")
	check(runtime.state["variant"] == 2, "bad save preserves state")
	DirAccess.remove_absolute(ProjectSettings.globalize_path(runtime.save_path))
	runtime.queue_free()
	var scene := load("res://main.tscn") as PackedScene
	check(scene != null, "test scene loads")
	if scene:
		var ui := scene.instantiate()
		root.add_child(ui)
		await process_frame
		check(ui.runtime.navigate(&"play"), "UI navigation")
		check(ui.pages[&"play"].visible and not ui.pages[&"home"].visible, "page visibility")
		check(ui.runtime.play_clip(ui.actor_player, &"pulse"), "animation bound")
		check(ui.actor_player.is_playing(), "animation playing")
		check(not ui.runtime.play_clip(ui.actor_player, &"unknown"), "unknown animation rejected")
		ui.queue_free()
	await process_frame
	print("Runtime smoke test: ", "PASS" if errors == 0 else "FAIL", " (", errors, " errors)")
	quit(0 if errors == 0 else 1)
