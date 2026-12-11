"""Per-module reply time at a given speed. Wraps measure.main; changes
no repo file.
Run from the repo root: python bench/per_module.py [--per-tick-csv FILE]
<measure args>

--per-tick-csv writes one row per tick (seconds since the first tick,
then each
module's reply time in ms, blank if it did not reply in time) for
bench/estimate_both.py.
"""

import csv
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
# the repo root, whatever the working directory
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# Resolve imports from the checkout selected by this script.
from common.harness import core  # noqa: E402
from common.harness import measure  # noqa: E402

argv = sys.argv[1:]
csv_path = None
if "--per-tick-csv" in argv:
    at = argv.index("--per-tick-csv")
    csv_path = argv[at + 1]
    del argv[at:at + 2]

arrivals, last = {}, Counter()
ticks = {}  # tick start time -> {module: reply ms}
orig = core.Harness._on_message


def patched(self, name, message):
    """Run the wrapped benchmark step and record its timing."""
    if message.get("op") != "STATE" and self._pending.get(
            name) == message.get("id"):
        ms = (time.perf_counter() - self._tick_started_s) * 1000
        arrivals.setdefault(name, []).append(ms)
        ticks.setdefault(self._tick_started_s, {})[name] = ms
        if len(self._pending) == 1:
            last[name] += 1
    return orig(self, name, message)


core.Harness._on_message = patched
code = measure.main(argv)
print("\nreply time from tick start, per module (ms)")
print(
    f"{'module':28} {'n':>6} {'mean':>7} {'p50':>7} {'p95':>7} {'p99':>7} "
    f"{'max':>8} {'last to reply':>14}"
)
total = sum(last.values()) or 1
for name, v in sorted(
    arrivals.items(), key=lambda kv: -statistics.mean(kv[1])
):
    s = sorted(v)

    def percentile(fraction):
        """Return the selected percentile from the sorted timings."""
        return s[min(len(s) - 1, int(fraction * len(s)))]

    print(
        f"{name:28} {len(s):6} {statistics.mean(s):7.2f} "
        f"{percentile(.5):7.2f} {percentile(.95):7.2f} "
        f"{percentile(.99):7.2f} {s[-1]:8.2f} "
        f"{100 * last[name] / total:13.0f}%"
    )
if csv_path:
    modules = sorted(arrivals)
    FIRST_TICK_S = min(ticks) if ticks else 0.0
    with open(csv_path, "w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["t_s"] + modules)
        for started in sorted(ticks):
            row = ticks[started]
            writer.writerow(
                [f"{started - FIRST_TICK_S:.4f}"]
                + [f"{row[m]:.3f}" if m in row else "" for m in modules]
            )
    print(f"per-tick replies written to {csv_path} ({len(ticks)} ticks)")
sys.exit(code)
