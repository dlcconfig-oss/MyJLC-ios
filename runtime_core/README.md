# Independent 2D runtime test

This standalone Godot project tests reusable core services without referencing the original game archives, scripts, or assets. It is not a recreation of an existing game.

- Home, test scene, and settings navigation.
- Touch-compatible Godot buttons, procedural test geometry and color variants.
- AnimationPlayer with an original rotation test.
- Validated configuration save/load (sound is a stored preference only).
- Smoke tests for state, routes, persistence and animation binding.

Open project.godot in Godot 4, or run:
```sh
godot --headless --path runtime_core --editor --import
godot --headless --path runtime_core --script tests/smoke.gd
```

The local test on Godot 4.8 returned PASS (0 errors). The CI workflow pins Godot 4.4.1 for compatibility testing. No iOS build or device test has been performed. This does not implement the original game's proprietary gameplay, animations or UI.
