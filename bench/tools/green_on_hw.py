"""Run a real Green train through the SW controller, replay its inputs
on the HW core.
"""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
# Resolve imports from the checkout selected by this script.
from common.harness.tests.test_harness_train_loop import _Loop  # noqa: E402
loop = _Loop()
rec = []
orig = loop.controller.step


def tap(tick, dt, now, inputs):
    """Record the hardware controller reply during the run."""
    out = orig(tick, dt, now, inputs)
    rec.append(
        (tick, dt, now, json.loads(
            json.dumps(inputs)), json.loads(
            json.dumps(out))))
    return out


loop.controller.step = tap
for _ in range(int(sys.argv[1])):
    loop.step()
trains = {t for r in rec for t in r[3].get("trains", {})}
lines = {e.get("line") for r in rec for e in r[3].get("trains", {}).values()}
print("steps", len(rec), "trains", sorted(trains), "lines", lines)
json.dump(rec, open(sys.argv[2], "w"))
