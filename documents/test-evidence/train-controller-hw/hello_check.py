"""Send the current host's HELLO to a Pi agent and judge the reply.

argv: repo root, agent source dir, module. Uses the repo's protocol and
expected hash (the host side) and runs the agent from the given dir.
"""
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

repo, agent_dir, module = sys.argv[1:4]
sys.path.insert(0, repo)
from common.hw_link import protocol as p  # noqa: E402
from common.hw_link.manifest import AGENT_VERSION, expected_hash  # noqa: E402

host_hash = expected_hash()
session = uuid.uuid4().hex
with tempfile.TemporaryDirectory() as tmp:
    agent = subprocess.Popen(
        [sys.executable, "-m", "common.hw_link.agent", "--module", module,
         "--journal", str(Path(tmp) / "journal")],
        cwd=agent_dir, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE)
    hello = p.message(p.HELLO, protocol=p.VERSION, module=module,
                      session=session, agent_version=AGENT_VERSION,
                      agent_hash=host_hash)
    agent.stdin.write(p.frame(p.encode(hello)))
    agent.stdin.flush()
    line = agent.stdout.readline()
    agent.kill()
    reply = p.decode(p.unframe(line.rstrip(b"\r\n")))
    ok = p.matches_hello(reply, module=module, session=session,
                         agent_version=AGENT_VERSION, agent_hash=host_hash)
    print(f"{module}: host expects {host_hash[:12]}, Pi reports "
          f"{reply.get('agent_hash', '?')[:12]} -> "
          f"{'ACCEPTED' if ok and reply.get('boot') else 'PI_HELLO_REJECTED'}")
