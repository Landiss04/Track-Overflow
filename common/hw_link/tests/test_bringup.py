"""Owner tooling stays on the same agent, codecs and transport paths."""

import csv
import json
import os
import subprocess
import sys
import tarfile

import pytest
from common.hw_link import protocol as p
from common.hw_link.agent import PiLinkServer
from common.hw_link.bringup import recording
from common.hw_link.provision import build
from common.hw_link.tests.test_protocol_agent import hello, step


def test_echo_is_explicit_and_preserves_core_state():
    """Check echo is explicit and preserves core state."""
    request = dict(hello(), echo="x" * 20480)
    normal = PiLinkServer("train-controller-hw")
    assert "echo" not in normal.handle(request)[0]
    echo = PiLinkServer("train-controller-hw", echo_test=True)
    assert echo.handle(request)[0]["echo"] == request["echo"]
    assert not echo.cache


@pytest.mark.parametrize("module", p.MODULES)
def test_bundle_is_offline_stdlib_and_shell_parses(tmp_path, module):
    """Check bundle is offline stdlib and shell parses."""
    archive = tmp_path / "pi.tar.gz"
    result = build(module, archive)
    assert len(result["sha256"]) == 64
    folder = tmp_path / "bundle"
    with tarfile.open(archive) as stream:
        stream.extractall(folder, filter="data")
    subprocess.run(
        ["sha256sum", "-c", "SHA256SUMS"],
        cwd=folder,
        check=True,
        capture_output=True,
    )
    for script in ("install.sh", "track-overflow-gadget"):
        subprocess.run(["sh", "-n", str(folder / script)], check=True)
    # -S proves that neither Qt nor any site-installed dependency is
    # needed.
    env = dict(os.environ, PYTHONPATH=str(folder / "source"))
    request = dict(hello(), module=module)
    child = subprocess.run(
        [
            sys.executable,
            "-S",
            "-m",
            "common.hw_link.agent",
            "--module",
            module,
            "--journal",
            str(tmp_path / "journal"),
        ],
        cwd=folder,
        input=p.encode(request),
        capture_output=True,
        env=env,
        check=True,
    )
    response = p.decode(child.stdout)
    assert response["module"] == module
    manifest = json.loads((folder / "manifest.json").read_text())
    assert response["agent_hash"] == manifest["agent_hash"]
    assert not any(
        b"from PySide" in path.read_bytes()
        for path in (folder / "source").rglob("*.py")
    )
    assert not child.stderr


@pytest.mark.parametrize("transport", ("process", "pty"))
def test_cli_echo_and_recording(tmp_path, transport):
    """Check CLI echo and recording."""
    if transport == "pty" and sys.platform != "linux":
        pytest.skip("Linux raw tty")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    base = [
        sys.executable,
        "-m",
        "common.hw_link.bringup",
        "--module",
        "train-controller-hw",
        "--transport",
        transport,
    ]
    for args in (
        ["--echo-bytes", "20480", "--count", "5"],
        ["--recording", str(tmp_path / "recording")],
    ):
        (tmp_path / "recording").write_text(
            json.dumps({"request": step()}) + "\n"
        )
        child = subprocess.run(
            base + args, capture_output=True, env=env, timeout=30, check=True
        )
        output = json.loads(child.stdout)
        assert output["error"] is None
        assert output["samples"] > 0
        assert 0 <= output["rtt_over_10ms"] <= output["samples"]
        assert output["hello_s"] < 20
        assert not output["hardware_test"]
        assert not child.stderr


def test_recording_preserves_actions_and_steps(tmp_path):
    """Check recording preserves actions and steps."""
    path = tmp_path / "recording"
    action = p.message(
        p.ACTION, 5, action="test_engineer_gains", args={"kp": 1, "ki": 2}
    )
    frames = [action, step()]
    path.write_text("\n".join(json.dumps({"request": f}) for f in frames))
    assert recording(path) == frames


def test_inventory_names_missing_and_ambiguous():
    """Check inventory names missing and ambiguous."""
    from common.hw_link.bringup import inventory

    assert all(
        entry["status"] == "missing"
        for entry in inventory([])["modules"].values()
    )

    class Port:
        """Supply port information or behavior for the serial fixture.
        """

        # pylint: disable-next=invalid-name
        def hasVendorIdentifier(self):  # noqa: N802
            """Return whether the test port reports a vendor ID."""
            return True

        # pylint: disable-next=invalid-name
        def hasProductIdentifier(self):  # noqa: N802
            """Return whether the test port reports a product ID."""
            return True

        # pylint: disable-next=invalid-name
        def vendorIdentifier(self):  # noqa: N802
            """Return the vendor ID reported by the test port."""
            return 0x1D6B

        # pylint: disable-next=invalid-name
        def productIdentifier(self):  # noqa: N802
            """Return the product ID reported by the test port."""
            return 0x0104

        # pylint: disable-next=invalid-name
        def serialNumber(self):  # noqa: N802
            """Return the serial number reported by the test port."""
            return "TO-TRACK-CTRL-HW-01"

        # pylint: disable-next=invalid-name
        def systemLocation(self):  # noqa: N802
            """Return the device path reported by the test port."""
            return "/dev/ttyACM0"

        def manufacturer(self):
            """Return the manufacturer reported by the test port."""
            return "Track Overflow"

        def description(self):
            """Return the description reported by the test port."""
            return "Track Overflow Track Controller HW"

    result = inventory([Port(), Port()])
    assert result["modules"]["track-controller-hw"]["status"] == "ambiguous"
    assert result["modules"]["train-controller-hw"]["status"] == "missing"


def test_bundle_hash_covers_core_and_protocol_bytes():
    """Check bundle hash covers core and protocol bytes."""
    from common.hw_link.manifest import content_hash, sources

    original = sources()
    for name in (
        "common/hw_link/protocol.py",
        "Train-Ctrl_HW/train_ctrl/control.py",
        "TrackCtrlHw/track_ctrl_hw/controller.py",
    ):
        changed = dict(original)
        changed[name] += b"\n# changed core\n"
        assert content_hash(changed) != content_hash(original)


def test_relay_refuses_wrong_bundle_and_version():
    """Check relay refuses wrong bundle and version."""
    from common.hw_link.relay import HardwareRelay
    from common.hw_link.transport import ByteTransport

    class Idle(ByteTransport):
        """Provide a transport with no incoming data."""
        def start(self):
            """Start the test transport."""
            pass

        def write(self, data):
            """Handle bytes written to the test transport."""
            pass

        def close(self):
            """Close the test connection."""
            pass

    relay = HardwareRelay("train-controller-hw", Idle())
    ready, events = [], []
    relay.ready.connect(lambda: ready.append(True))
    relay.diagnosticEvent.connect(events.append)
    frame = dict(
        hello(),
        session=relay.session,
        agent_version="1",
        agent_hash=relay.expected_agent_hash,
        boot="boot",
    )
    relay._handle(dict(frame, agent_hash="wrong"))
    relay._handle(dict(frame, agent_version="wrong"))
    assert not ready and len(events) == 2
    assert all("PI_HELLO_REJECTED" in event for event in events)
    relay._handle(frame)
    assert ready
    relay.close()


@pytest.mark.parametrize("module", p.MODULES)
def test_bundle_identity_comes_only_from_shared_table(
    tmp_path, monkeypatch, module
):
    """Check bundle identity comes only from shared table."""
    from common.hw_link.transport import IDENTITIES

    # Changing the shared identity must change all generated USB fields.
    identity = dict(
        manufacturer="Owner Test",
        product="Test Controller",
        serial="TEST-01",
        vid=0x1234,
        pid=0x5678,
    )
    monkeypatch.setitem(IDENTITIES, module, identity)
    archive = tmp_path / "identity.tar.gz"
    build(module, archive)
    with tarfile.open(archive) as bundle:
        gadget = bundle.extractfile("track-overflow-gadget").read().decode()
        manifest = json.load(bundle.extractfile("manifest.json"))
    assert "printf '0x1234' > idVendor" in gadget
    assert "printf '0x5678' > idProduct" in gadget
    for key, target in (
        ("manufacturer", "manufacturer"),
        ("product", "product"),
        ("serial", "serialnumber"),
    ):
        assert f"'{identity[key]}' > strings/0x409/{target}" in gadget
    assert manifest["identity"] == identity
    assert not any(
        marker in gadget
        for marker in (
            "@VID@",
            "@PID@",
            "@MANUFACTURER@",
            "@PRODUCT@",
            "@SERIAL@",
        )
    )


def test_summary_reports_nearest_rank_p99():
    """Check summary reports nearest rank p99."""
    from common.hw_link.bringup import summary

    values = [float(n) for n in range(1, 101)]
    assert summary(values) == dict(
        mean=50.5, p95=95.0, p99=99.0, maximum=100.0
    )
    assert summary([]) == dict(mean=None, p95=None, p99=None, maximum=None)


def test_a_measurement_opts_out_of_power_throttling(monkeypatch, tmp_path):
    """Check a measurement opts out of power throttling."""
    from PySide6.QtCore import QObject, QTimer, Signal
    from common.hw_link import bringup

    class Gone(QObject):
        """Simulate an unavailable transport endpoint."""
        connected = Signal()
        received = Signal(bytes)
        diagnostic = Signal(str)
        disconnected = Signal()

        def __init__(self, *args, **kwargs):
            super().__init__()

        def start(self):
            # After app.exec() has begun, or quit() has nothing to stop.
            """Start the test transport."""
            QTimer.singleShot(0, self.disconnected.emit)

        def close(self):
            """Close the test connection."""
            pass

    calls = []
    monkeypatch.setattr(bringup, "keep_full_speed", lambda: calls.append(1))
    monkeypatch.setattr(bringup, "SerialTransport", Gone)
    code = bringup.main(
        ["--module", "train-controller-hw",
            "--output", str(tmp_path / "r.json")]
    )
    assert code == 1 and calls == [1]


def test_connected_line_names_the_board_and_its_port(capsys):
    """Check connected line names the board and its port."""
    from common.hw_link import bringup

    class Port:
        """Supply port information or behavior for the serial fixture.
        """

        # pylint: disable-next=invalid-name
        def portName(self):  # noqa: N802
            """Return the test port name."""
            return "COM3"

    class Transport:
        """Provide a transport substitute for the test."""
        port = Port()

    bringup._announce("train-controller-hw", Transport(), 0.034)
    line = capsys.readouterr().err
    assert line.startswith(
        "CONNECTED train-controller-hw serial=TO-TRAIN-CTRL-HW-01")
    assert "port=COM3" in line and "hello=0.034 s" in line


def test_progress_lines_report_count_rate_and_worst_round_trip(tmp_path):
    """Check progress lines report count rate and worst round trip."""
    if sys.platform != "linux":
        pytest.skip("Linux raw tty")
    child = subprocess.run(
        [
            sys.executable, "-m", "common.hw_link.bringup",
            "--module", "train-controller-hw", "--transport", "pty",
            "--echo-bytes", "1024", "--count", "200", "--hz", "50",
            "--progress-s", "1",
        ],
        capture_output=True, text=True, timeout=60, check=True,
        env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
    )
    assert json.loads(child.stdout)["samples"] == 200
    lines = child.stderr.splitlines()
    assert len(lines) >= 2, child.stderr
    for line in lines:
        assert " of 200 requests, " in line
        assert " Hz and worst round trip " in line
    counts = [int(line.split("] ")[1].split(" ")[0]) for line in lines]
    assert counts == sorted(counts) and counts[-1] <= 200


def test_count_over_counts_only_round_trips_above_the_limit():
    """Check count over counts only round trips above the limit."""
    from common.hw_link.bringup import count_over

    assert count_over([1.0, 10.0, 10.1, 250.0]) == 2
    assert count_over([]) == 0


# Host-side line damage for the probe tests. The agent is untouched;
# only what
# this process reads is changed, as a dropped USB packet would change
# it.
_DAMAGE = """
import sys
from common.hw_link import bringup, protocol as p
from utils.harness_protocol import LineBuffer, ProtocolError

mode, kind, nth = sys.argv[1], sys.argv[2], int(sys.argv[3])
seen = {"n": 0}


def is_kind(line):
    view = isinstance(line, bytes) and line[9:21] == b'{"op":"VIEW"'
    return view == (kind == "view")


def hit(line):
    if not is_kind(line):
        return False
    seen["n"] += 1
    return seen["n"] == nth


if mode == "damage":
    original = p.unframe

    def unframe(line):
        if hit(line):
            raise ProtocolError("line checksum does not match")
        return original(line)

    p.unframe = unframe
else:  # "drop": the line never arrives

    class Dropping(LineBuffer):
        def feed(self, data):
            return [line for line in super().feed(data) if not hit(line)]

    bringup.LineBuffer = Dropping
raise SystemExit(bringup.main(sys.argv[4:]))
"""


def _probe(tmp_path, mode, kind, nth, *extra):
    (tmp_path / "recording").write_text(
        "\n".join(json.dumps({"request": step(tick)}) for tick in range(1, 31))
    )
    child = subprocess.run(
        [
            sys.executable, "-c", _DAMAGE, mode, kind, str(nth),
            "--module", "train-controller-hw", "--transport", "process",
            "--recording", str(tmp_path / "recording"), "--hz", "100",
            "--progress-s", "0", *extra,
        ],
        capture_output=True, text=True, timeout=60,
        env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
    )
    return json.loads(child.stdout), child.stderr


def test_a_clean_probe_run_reports_no_lost_lines(tmp_path):
    """Check a clean probe run reports no lost lines."""
    result, stderr = _probe(tmp_path, "damage", "step", 10_000)
    assert result["error"] is None and result["samples"] == 30
    assert (
        result["lines_lost"], result["views_lost"],
        result["resends"], result["duplicate_replies"],
    ) == (0, 0, 0, 0)
    assert result["strict"] is False
    assert "PI_" not in stderr


def test_a_damaged_view_is_skipped_counted_and_not_resent(tmp_path):
    """Check a damaged view is skipped counted and not resent."""
    result, stderr = _probe(tmp_path, "damage", "view", 1)
    assert result["error"] is None and result["samples"] == 30
    assert result["lines_lost"] == 1 and result["views_lost"] == 1
    assert result["resends"] == 0
    assert "PI_SKIPPED_LINE line checksum does not match" in stderr
    assert "PI_RESENT" not in stderr


def test_a_damaged_reply_is_sent_again_and_counted(tmp_path):
    """Check a damaged reply is sent again and counted."""
    result, stderr = _probe(tmp_path, "damage", "step", 5)
    assert result["error"] is None and result["samples"] == 30
    assert result["lines_lost"] == 1 and result["views_lost"] == 0
    assert result["resends"] == 1 and result["duplicate_replies"] == 0
    assert stderr.count("PI_RESENT") == 1


def test_a_reply_that_never_arrives_is_sent_again_after_the_wait(tmp_path):
    """Check a reply that never arrives is sent again after the wait."""
    result, stderr = _probe(
        tmp_path, "drop", "step", 5, "--resend-ms", "100"
    )
    assert result["error"] is None and result["samples"] == 30
    assert result["lines_lost"] == 0 and result["resends"] == 1
    # The round trip that lost its reply is timed from the first send:
    # about
    # the wait, not the few ms a timing from the second send would show.
    # Qt's
    # coarse timers can fire a few percent early, so allow half the
    # wait.
    assert result["rtt_ms"]["maximum"] >= 50
    assert result["rtt_over_10ms"] >= 1


def test_strict_stops_on_the_first_damaged_line(tmp_path):
    """Check strict stops on the first damaged line."""
    result, stderr = _probe(tmp_path, "damage", "step", 5, "--strict")
    assert result["error"] == "line checksum does not match"
    assert result["strict"] is True
    assert result["samples"] < 30
    assert result["resends"] == 0 and "PI_RESENT" not in stderr


def _trace(tmp_path, mode, kind, nth, *extra):
    path = tmp_path / "trace.csv"
    result, stderr = _probe(
        tmp_path, mode, kind, nth, "--trace-csv", str(path), *extra
    )
    with path.open(newline="") as stream:
        return result, list(csv.DictReader(stream))


def test_trace_csv_has_one_row_per_answered_request(tmp_path):
    """Check trace CSV has one row per answered request."""
    from common.hw_link.bringup import TRACE_COLUMNS

    result, rows = _trace(tmp_path, "damage", "step", 10_000)
    assert result["error"] is None and result["samples"] == 30
    assert tuple(rows[0]) == TRACE_COLUMNS
    assert [int(row["sample"]) for row in rows] == list(range(1, 31))
    assert all(float(row["rtt_ms"]) > 0 for row in rows)
    assert all(float(row["send_late_ms"]) >= 0 for row in rows)
    assert all(row["resent"] == "0" for row in rows)
    # The first step's reply is followed at once by a VIEW, so VIEWs are
    # seen around the later requests, before or after each was sent.
    assert sum(
        int(row["views_before_send"]) + int(row["views_after_send"])
        for row in rows
    ) >= 1


def test_trace_csv_flags_the_request_that_was_sent_again(tmp_path):
    """Check trace CSV flags the request that was sent again."""
    result, rows = _trace(
        tmp_path, "drop", "step", 5, "--resend-ms", "100"
    )
    assert result["samples"] == 30 and result["resends"] == 1
    flagged = [row for row in rows if row["resent"] == "1"]
    assert len(flagged) == 1
    # Timed from the first send, not from the second.
    assert float(flagged[0]["rtt_ms"]) >= 50
    assert int(flagged[0]["sample"]) == 4


def test_nothing_is_written_without_the_trace_option(tmp_path):
    """Check nothing is written without the trace option."""
    _probe(tmp_path, "damage", "step", 10_000)
    assert not (tmp_path / "trace.csv").exists()
