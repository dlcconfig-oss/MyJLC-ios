extends Node
## Independent 2D runtime services. No Unity code or asset dependencies.
signal state_changed
signal screen_changed(screen: StringName)

const SCREENS = [&"home", &"play", &"settings"]
const DEFAULTS = {"variant": 0, "sound_enabled": true, "visits": 0}
var state: Dictionary = DEFAULTS.duplicate(true)
var screen: StringName = &"home"
var save_path := "user://runtime_state.cfg"

func navigate(next: StringName) -> bool:
	if next not in SCREENS:
		return false
	if next == screen:
		return true
	screen = next
	if screen == &"play":
		state["visits"] += 1
		state_changed.emit()
	screen_changed.emit(screen)
	return true

func set_variant(index: int) -> bool:
	if index < 0 or index > 2:
		return false
	state["variant"] = index
	state_changed.emit()
	return true

func set_sound(enabled: bool) -> void:
	state["sound_enabled"] = enabled
	state_changed.emit()

func save_state() -> Error:
	var cfg := ConfigFile.new()
	cfg.set_value("state", "version", 1)
	for key in DEFAULTS:
		cfg.set_value("state", key, state[key])
	return cfg.save(save_path)

func load_state() -> Error:
	var cfg := ConfigFile.new()
	var err := cfg.load(save_path)
	if err != OK:
		return err
	if cfg.get_value("state", "version", 0) != 1:
		return ERR_INVALID_DATA
	var variant_value = cfg.get_value("state", "variant", 0)
	var sound_value = cfg.get_value("state", "sound_enabled", true)
	var visits_value = cfg.get_value("state", "visits", 0)
	if not variant_value is int or not sound_value is bool or not visits_value is int:
		return ERR_INVALID_DATA
	if variant_value < 0 or variant_value > 2 or visits_value < 0:
		return ERR_INVALID_DATA
	state = {"variant": variant_value, "sound_enabled": sound_value, "visits": visits_value}
	state_changed.emit()
	return OK

func play_clip(player: AnimationPlayer, clip: StringName) -> bool:
	if not is_instance_valid(player) or not player.has_animation(clip):
		return false
	player.play(clip)
	return true
