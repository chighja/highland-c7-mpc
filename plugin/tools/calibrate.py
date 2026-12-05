#!/usr/bin/env python3
"""Sets each preset's Volume so a chord lands at about the same level. Run after building the native .so; then run gen.py and rebuild."""
import re, sys, json, math, os
sys.path.insert(0, "/home/claude/work/plab"); from run import run, stats
H = os.path.dirname(os.path.abspath(__file__)); so = os.path.join(H, "..", "build", "native", "highland-c7.so")
names = re.findall(r'addProgram\("([^"]*)"', open(os.path.join(H, "..", "src", "presets.inc")).read())
cur = json.load(open(os.path.join(H, "vols.json"))) if os.path.exists(os.path.join(H, "vols.json")) else {}
out = {}
for i, nm in enumerate(names):
    notes = [48] if "Bass" in nm or "Pedal" in nm else [48, 52, 55, 60, 64]
    pk, rms = stats(run(so, i, notes))
    v0 = cur.get(nm, 75)
    out[nm] = round(max(25, min(100, v0 * math.sqrt(0.17 / rms)))) if rms > 1e-6 else v0
    print("%-18s rms %.3f pk %.2f -> vol %d" % (nm, rms, pk, out[nm]))
json.dump(out, open(os.path.join(H, "vols.json"), "w"), indent=1)
