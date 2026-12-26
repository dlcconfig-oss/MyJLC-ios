import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from convert import convert, batch, Unsupported

SAMPLE = '''using System;
public class Counter {
    private int total = 2;
    public int Add(int amount) {
        if (amount > 0) {
            total += amount;
        } else {
            total -= 1;
        }
        return total;
    }
    public int Sum(int count) {
        int n = 0;
        while (count > 0) {
            n += count;
            count--;
        }
        return n;
    }
    public int Twice(int value) { return Add(value) + Add(value); }
    public string Label(string text) { return "test: " + text; }
    public float Ratio(int n) { return n / 2.0f; }
    public bool InRange(int n) { return n >= 0 && n < 10; }
}
'''
MONO = '''using UnityEngine;
public class Timer : MonoBehaviour {
    public float elapsed = 0f;
    void Start() { elapsed = 1f; Debug.Log("ready"); }
    void Update() { elapsed += Time.deltaTime; }
    void FixedUpdate() { elapsed += Time.deltaTime; }
}
'''

class Tests(unittest.TestCase):
    def test_subset(self):
        self.assertIn('func fn_Add(v_amount: int) -> int:', convert(SAMPLE))
        self.assertIn('extends Node', convert(MONO))
        self.assertIn('func _process(delta: float) -> void:', convert(MONO))
        self.assertIn('@export var v_elapsed: float', convert(MONO))

    def test_rejected(self):
        cases = [
            'class A { int x; void F() { x = Unknown(); } }',
            'class A { int F() { return 1.5f; } }',
            'class A { int x; void F() { for (;;) {} } }',
            'class A { int x; static void F() {} }',
            'class A { public int F() { return 1; } public int F(int a) { return a; } }',
            'class A { void F() { if (true) { int x=1; } x=2; } }',
            'class A : MonoBehaviour { void Awake() { GetComponent(); } }',
            'class A { string s; }',
            'class A { int x; int y=x; }',
            'class A : MonoBehaviour { void Update(int x) {} }',
            'class A { int F() { return 1; } } class B {}',
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(Unsupported): convert(case)

    def test_batch_and_report(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); src=root/'src'; src.mkdir(); (src/'sub').mkdir()
            (src/'sub'/'good.cs').write_text(SAMPLE)
            (src/'bad.cs').write_text('class A { void F() { Missing(); } }')
            dst=root/'out'; self.assertEqual(batch(src,dst),2)
            self.assertTrue((dst/'sub'/'good.gd').is_file())
            self.assertFalse((dst/'bad.gd').exists())
            r=json.loads((dst/'report.json').read_text())
            self.assertEqual((r['translated'],r['not_translated']),(1,1))
            with self.assertRaises(ValueError):batch(src,dst)
            with self.assertRaises(ValueError):batch(src,src/'nested')

    @unittest.skipUnless(shutil.which('godot'), 'Godot executable missing')
    def test_godot_execution(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/'project.godot').write_text('[application]\nconfig/name="ConverterTests"\n[rendering]\nrenderer/rendering_method="gl_compatibility"\n')
            (root/'counter.gd').write_text(convert(SAMPLE)); (root/'timer.gd').write_text(convert(MONO))
            (root/'test.gd').write_text('''extends SceneTree
func _initialize():
\tvar c = preload("res://counter.gd").new()
\tvar t = preload("res://timer.gd").new()
\tvar checks = [c.fn_Add(3) == 5, c.fn_Add(0) == 4, c.fn_Sum(4) == 10, c.fn_Twice(2) == 14, c.fn_Label("ok") == "test: ok", is_equal_approx(c.fn_Ratio(5), 2.5), c.fn_InRange(3), not c.fn_InRange(10)]
\tt._ready()
\tt._process(0.5)
\tt._physics_process(0.25)
\tchecks.append(is_equal_approx(t.v_elapsed, 1.75))
\tt.free()
\tif checks.has(false):
\t\tprinterr(checks)
\t\tquit(1)
\telse:
\t\tprint("RUNTIME PASS: ", checks.size(), " checks")
\t\tquit(0)
''')
            p=subprocess.run(['godot','--headless','--path',str(root),'--script','res://test.gd'], capture_output=True,text=True,timeout=30)
            print(p.stdout,p.stderr)
            self.assertEqual(p.returncode,0)
            self.assertIn('RUNTIME PASS: 9 checks',p.stdout)
            self.assertNotIn('SCRIPT ERROR',p.stderr)

if __name__ == '__main__': unittest.main(verbosity=2)
