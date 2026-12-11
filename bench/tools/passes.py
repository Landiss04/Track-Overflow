"""Benchmark repeated replays through the hardware agent."""

import os
import sys
import uuid
import tempfile
import time
import pathlib
import statistics
sys.path.insert(0, os.getcwd())
# Resolve imports from the checkout selected by this script.
from common.hw_link import agent as a  # noqa: E402
from common.hw_link import protocol as p  # noqa: E402
from common.hw_link import bringup as b  # noqa: E402
frames = b.recording(pathlib.Path(sys.argv[1]))[: int(sys.argv[2])]
passes = int(sys.argv[3])
srv = a.PiLinkServer(
    "track-controller-hw",
    pathlib.Path(tempfile.mkdtemp()) / "j.json",
    durable=False,
)


def feed(m):
    """Deliver a wire message to the agent."""
    return list(srv._replies(p.frame(p.encode(m)) + b"\n"))


for n in range(1, passes + 1):
    hello = p.message(
        p.HELLO,
        protocol=p.VERSION,
        module="track-controller-hw",
        session=uuid.uuid4().hex,
        agent_version="1",
        agent_hash=a.AGENT_HASH,
    )
    feed(hello)
    core, wall = [], []
    for f in frames:
        t = time.perf_counter()
        for r, line in feed(f):
            if r["op"] == "OUTPUTS":
                core.append(r["metrics"]["core_step_s"] * 1000)
        wall.append((time.perf_counter() - t) * 1000)
    third = len(core) // 3
    print(
        f"pass {n}: steps {len(core)}  "
        f"core mean {statistics.mean(core):.3f} ms  "
        f"p99 {sorted(core)[int(.99 * len(core))]:.3f}  "
        f"first third {statistics.mean(core[:third]):.3f}  "
        f"last third {statistics.mean(core[-third:]):.3f}  "
        "waysides in view ",
        flush=True,
    )
