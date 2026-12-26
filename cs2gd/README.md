# CS2GD v0.1

Offline, dependency-free Python 3.10+ translator for a conservative subset of C# into Godot 4 GDScript. Use it on your own or otherwise authorized source files with actual method bodies. It never reads compiled assemblies or extracts game assets. The included examples and tests are original standalone code. No AI key, Unity, or Unity license is needed.

```sh
python3 cs2gd/convert.py path/to/authorized/csharp new-output --check
python3 -m unittest discover -s cs2gd/tests -v
```

`--check` requires `godot` on PATH and invokes Godot's parser only. Without it, only the translator's own checks are performed. Output paths mirror the input folder. The new output directory must be outside the input tree and must not exist. The `report.json` records each file's status and unsupported line/reason; no partial script is emitted on a rejected file. Exit codes: 0 all translated, 2 some rejected, 1 setup error. A translated file is a candidate for review, not proof of behavioral equivalence.

Supported: a single simple class per file, scalar fields/locals/parameters, assignments, arithmetic and comparisons, boolean operations, simple functions and calls, braced if/else and while, return. A basic MonoBehaviour maps to Node, Start/Update/FixedUpdate to _ready/_process/_physics_process, Time.deltaTime in the latter two callbacks, Debug.Log to print. Public MonoBehaviour fields get @export. Fields/locals have a `v_` prefix; ordinary methods `fn_`. Only a small subset of the language and Unity API is implemented.

Not supported: IL2CPP/decompiled stubs, assemblies, generics, collections, overloads, events, arrays, properties, structs, constructors, inheritance apart from MonoBehaviour, coroutines, other Unity APIs, scene binding, physics behavior, animations, asset references and cross-class calls. Godot and C# differ in numeric width/precision, overflow, lifecycle timing, serialization, and runtime semantics. Each converted class must be integrated and reviewed manually; this is not an automatic game port or IPA builder.

GitHub Actions workflow **CS2GD self-test** runs only the included original examples and tests, validating syntax and uploading the example result. The CLI can also be run separately on explicitly supplied, authorized sources.
