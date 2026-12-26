extends Control

const Runtime = preload("res://runtime.gd")
const PALETTE = [Color("#d5a35c"), Color("#74c2b8"), Color("#a996e8")]
var runtime := Runtime.new()
var pages: Dictionary = {}
var actor: Polygon2D
var actor_player: AnimationPlayer
var status: Label
var sound_toggle: CheckButton

func _ready() -> void:
	add_child(runtime)
	runtime.load_state()
	var background := ColorRect.new()
	background.color = Color("#19232e")
	background.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	background.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(background)
	var margin := MarginContainer.new()
	margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	for side in ["left", "right", "top", "bottom"]:
		margin.add_theme_constant_override("margin_" + side, 24)
	add_child(margin)
	var layout := VBoxContainer.new()
	layout.add_theme_constant_override("separation", 12)
	margin.add_child(layout)
	var nav := HBoxContainer.new()
	layout.add_child(nav)
	add_button(nav, "Home", func(): runtime.navigate(&"home"))
	add_button(nav, "Test scene", func(): runtime.navigate(&"play"))
	add_button(nav, "Settings", func(): runtime.navigate(&"settings"))
	for screen_name in Runtime.SCREENS:
		var page := VBoxContainer.new()
		page.size_flags_vertical = Control.SIZE_EXPAND_FILL
		page.add_theme_constant_override("separation", 12)
		layout.add_child(page)
		pages[screen_name] = page
	add_text(pages[&"home"], "2D runtime smoke test")
	add_text(pages[&"home"], "Original test geometry; no imported game content.")
	add_button(pages[&"home"], "Start", func(): runtime.navigate(&"play"))
	var play_page: VBoxContainer = pages[&"play"]
	var view := Control.new()
	view.custom_minimum_size = Vector2(300, 250)
	view.size_flags_vertical = Control.SIZE_EXPAND_FILL
	play_page.add_child(view)
	actor = Polygon2D.new()
	actor.name = "Actor"
	actor.position = Vector2(140, 115)
	actor.polygon = PackedVector2Array([Vector2(-60, -45), Vector2(60, -45), Vector2(60, 45), Vector2(-60, 45)])
	view.add_child(actor)
	actor_player = AnimationPlayer.new()
	view.add_child(actor_player)
	var clip := Animation.new()
	clip.length = 0.4
	var track := clip.add_track(Animation.TYPE_VALUE)
	clip.track_set_path(track, NodePath("Actor:rotation"))
	clip.track_insert_key(track, 0.0, 0.0)
	clip.track_insert_key(track, 0.2, 0.18)
	clip.track_insert_key(track, 0.4, 0.0)
	var library := AnimationLibrary.new()
	library.add_animation(&"pulse", clip)
	actor_player.add_animation_library(&"", library)
	var controls := HBoxContainer.new()
	play_page.add_child(controls)
	add_button(controls, "Change color", func(): runtime.set_variant((runtime.state["variant"] + 1) % 3))
	add_button(controls, "Animate", func(): runtime.play_clip(actor_player, &"pulse"))
	var settings: VBoxContainer = pages[&"settings"]
	sound_toggle = CheckButton.new()
	sound_toggle.text = "Sound preference"
	sound_toggle.button_pressed = runtime.state["sound_enabled"]
	sound_toggle.toggled.connect(runtime.set_sound)
	settings.add_child(sound_toggle)
	add_button(settings, "Save", func():
		status.text = "Save result: " + str(runtime.save_state())
	)
	add_button(settings, "Load", func():
		status.text = "Load result: " + str(runtime.load_state())
	)
	status = Label.new()
	layout.add_child(status)
	runtime.screen_changed.connect(update_page)
	runtime.state_changed.connect(update_state)
	update_page(runtime.screen)
	update_state()

func add_text(parent: Control, value: String) -> void:
	var label := Label.new()
	label.text = value
	label.add_theme_font_size_override("font_size", 20)
	parent.add_child(label)

func add_button(parent: Control, title: String, action: Callable) -> Button:
	var button := Button.new()
	button.text = title
	button.custom_minimum_size = Vector2(130, 48)
	button.pressed.connect(action)
	parent.add_child(button)
	return button

func update_page(next: StringName) -> void:
	for key in pages:
		pages[key].visible = key == next

func update_state() -> void:
	actor.color = PALETTE[runtime.state["variant"]]
	sound_toggle.set_pressed_no_signal(runtime.state["sound_enabled"])
	status.text = "Visits: %d" % runtime.state["visits"]
