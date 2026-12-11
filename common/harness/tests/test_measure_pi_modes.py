"""measure --system: each hardware Pi is physical or simulated on its
own.
"""

from __future__ import annotations

import pytest

from common.harness import measure
from common.harness.modules import TRACK_CONTROLLER_HW, TRAIN_CONTROLLER_HW


def _options(*argv):
    return measure._parse_args(["--system", *argv])


def test_default_waits_for_both_physical_pis():
    """Check default waits for both physical pis."""
    options = _options()
    assert options.pi_modes == {
        TRACK_CONTROLLER_HW: "physical",
        TRAIN_CONTROLLER_HW: "physical",
    }
    assert measure._pi_args(options) == {}


def test_global_flag_simulates_both_as_before():
    """Check global flag simulates both as before."""
    options = _options("--test-pi", "process")
    assert measure._pi_args(options) == {
        TRACK_CONTROLLER_HW: ["--test-pi", "process"],
        TRAIN_CONTROLLER_HW: ["--test-pi", "process"],
    }


def test_train_physical_and_track_simulated():
    """Check train physical and track simulated."""
    options = _options(
        "--track-controller-pi", "process", "--train-controller-pi", "physical"
    )
    assert measure._pi_args(options) == {
        TRACK_CONTROLLER_HW: ["--test-pi", "process"]
    }


def test_track_physical_and_train_simulated():
    """Check track physical and train simulated."""
    options = _options(
        "--track-controller-pi", "physical", "--train-controller-pi", "process"
    )
    assert measure._pi_args(options) == {
        TRAIN_CONTROLLER_HW: ["--test-pi", "process"]
    }


def test_one_module_flag_leaves_the_other_physical():
    """Check one module flag leaves the other physical."""
    assert measure._pi_args(_options("--train-controller-pi", "process")) == {
        TRAIN_CONTROLLER_HW: ["--test-pi", "process"]
    }


def test_a_physical_override_beats_the_global_flag():
    """Check a physical override beats the global flag."""
    options = _options(
        "--test-pi", "process", "--train-controller-pi", "physical"
    )
    assert measure._pi_args(options) == {
        TRACK_CONTROLLER_HW: ["--test-pi", "process"]
    }


@pytest.mark.parametrize(
    "flag", ["--test-pi", "--track-controller-pi", "--train-controller-pi"]
)
def test_pi_options_need_system_mode(flag, capsys):
    """Check Pi options need system mode."""
    with pytest.raises(SystemExit):
        measure._parse_args([flag, "process"])
    assert "require --system" in capsys.readouterr().err


def test_unknown_mode_is_a_usage_error(capsys):
    """Check unknown mode is a usage error."""
    with pytest.raises(SystemExit):
        measure._parse_args(["--system", "--train-controller-pi", "usb"])
    assert "invalid choice" in capsys.readouterr().err


class _Stop(Exception):
    pass


@pytest.mark.parametrize(
    ("argv", "simulated"),
    [
        (["--track-controller-pi", "process"], {TRACK_CONTROLLER_HW}),
        (["--train-controller-pi", "process"], {TRAIN_CONTROLLER_HW}),
        (["--test-pi", "process"], {TRACK_CONTROLLER_HW, TRAIN_CONTROLLER_HW}),
        ([], set()),
    ],
)
def test_main_hands_test_pi_only_to_the_simulated_modules(
    argv, simulated, monkeypatch, capsys
):
    """Check main hands test Pi only to the simulated modules."""
    seen = {}

    def capture(module_options):
        seen.update(module_options)
        raise _Stop

    monkeypatch.setattr(measure, "system_specs", capture)
    with pytest.raises(_Stop):
        measure.main(["--system", "--seconds", "1", *argv])
    for name in (TRACK_CONTROLLER_HW, TRAIN_CONTROLLER_HW):
        assert ("--test-pi" in seen[name]
                ) == (name in simulated), (name, seen[name])
    out = capsys.readouterr().out
    expected_waiting = sorted(
        {TRACK_CONTROLLER_HW, TRAIN_CONTROLLER_HW} - simulated
    )
    if expected_waiting:
        assert "Waiting for the assigned USB Pi(s): " + \
                                                ", ".join(
                                                    expected_waiting) in out
    else:
        assert "Waiting" not in out


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        ([], ["G1:Green:73"]),
        (["--dispatch", "R1:Red:16"], ["R1:Red:16"]),
        (["--dispatch", "G1:Green:65", "--dispatch", "R1:Red:16"],
         ["G1:Green:65", "R1:Red:16"]),
    ],
)
def test_main_sends_the_chosen_trains_to_the_ctc_office(
    argv, expected, monkeypatch
):
    """Check main sends the chosen trains to the CTC office."""
    from common.harness.modules import CTC_OFFICE

    seen = {}

    def capture(module_options):
        seen.update(module_options)
        raise _Stop

    monkeypatch.setattr(measure, "system_specs", capture)
    with pytest.raises(_Stop):
        measure.main(["--system", "--test-pi",
                     "process", "--seconds", "1", *argv])
    options = seen[CTC_OFFICE]
    assert options[0] == "--run-on-ready"
    sent = [
        options[i + 1]
        for i, value in enumerate(options)
        if value == "--dispatch"
    ]
    assert sent == expected


def test_dispatch_needs_system_mode(capsys):
    """Check dispatch needs system mode."""
    with pytest.raises(SystemExit):
        measure._parse_args(["--dispatch", "R1:Red:16"])
    assert "require --system" in capsys.readouterr().err


def test_main_gives_the_engineer_gains_to_both_train_controllers(monkeypatch):
    """Check main gives the engineer gains to both train controllers."""
    from common.harness.modules import TRAIN_CONTROLLER_SW

    seen = {}

    def capture(module_options):
        seen.update(module_options)
        raise _Stop

    monkeypatch.setattr(measure, "system_specs", capture)
    with pytest.raises(_Stop):
        measure.main(["--system", "--test-pi", "process", "--seconds", "1"])
    gains = ["--engineer-gains", *measure.ENGINEER_GAINS]
    # The hardware controller needs them too, or a Red train waits
    # (D024).
    for name in (TRAIN_CONTROLLER_SW, TRAIN_CONTROLLER_HW):
        assert seen[name][:3] == gains, (name, seen[name])


def _ctc_options(monkeypatch, *argv):
    from common.harness.modules import CTC_OFFICE

    seen = {}

    def capture(module_options):
        seen.update(module_options)
        raise _Stop

    monkeypatch.setattr(measure, "system_specs", capture)
    with pytest.raises(_Stop):
        measure.main(["--system", "--test-pi",
                     "process", "--seconds", "1", *argv])
    return seen[CTC_OFFICE]


def test_a_schedule_replaces_the_default_train_and_is_given_by_full_path(
    tmp_path, monkeypatch
):
    """Check a schedule replaces the default train and is given by full
    path.
    """
    schedule = tmp_path / "schedule.json"
    schedule.write_text("{}", encoding="utf-8")
    options = _ctc_options(monkeypatch, "--schedule", str(schedule))
    assert "--dispatch" not in options
    assert options[options.index("--schedule") + 1] == str(schedule.resolve())


def test_a_schedule_and_a_dispatch_can_be_given_together(
    tmp_path, monkeypatch
):
    """Check a schedule and a dispatch can be given together."""
    schedule = tmp_path / "schedule.json"
    schedule.write_text("{}", encoding="utf-8")
    options = _ctc_options(
        monkeypatch, "--schedule", str(schedule), "--dispatch", "R1:Red:60"
    )
    assert "R1:Red:60" in options and "--schedule" in options


def test_a_missing_schedule_is_a_usage_error(tmp_path, capsys):
    """Check a missing schedule is a usage error."""
    with pytest.raises(SystemExit):
        measure._parse_args(
            ["--system", "--schedule", str(tmp_path / "nope.json")])
    assert "no such file" in capsys.readouterr().err


def test_schedule_needs_system_mode(tmp_path, capsys):
    """Check schedule needs system mode."""
    schedule = tmp_path / "schedule.json"
    schedule.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        measure._parse_args(["--schedule", str(schedule)])
    assert "require --system" in capsys.readouterr().err


def test_the_stress_schedule_loads_with_the_ctc_loader():
    """Check the stress schedule loads with the CTC loader."""
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    if str(root / "CTC-Office") not in sys.path:
        sys.path.insert(0, str(root / "CTC-Office"))
    from ctc.schedule import load_schedule

    assert load_schedule(root / "utils/schedule_stress.json")


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        ([], "one train (G1:Green:73)"),
        (["--dispatch", "R1:Red:60"], "one train (R1:Red:60)"),
        (["--dispatch", "G1:Green:65", "--dispatch", "R1:Red:60"],
         "2 trains (G1:Green:65, R1:Red:60)"),
    ],
)
def test_the_report_names_the_workload(argv, expected):
    """Check the report names the workload."""
    assert measure._workload(measure._parse_args(
        ["--system", *argv])) == expected


def test_the_report_names_the_schedule(tmp_path):
    """Check the report names the schedule."""
    schedule = tmp_path / "busy.json"
    schedule.write_text("{}", encoding="utf-8")
    options = measure._parse_args(["--system", "--schedule", str(schedule)])
    assert measure._workload(options) == "schedule busy.json"


def test_the_pi_log_dir_goes_to_each_simulated_pi_only(tmp_path):
    """Check the Pi log dir goes to each simulated Pi only."""
    options = _options(
        "--track-controller-pi",
        "process",
        "--train-controller-pi",
        "physical",
        "--pi-log-dir",
        str(tmp_path),
    )
    assert measure._pi_args(options) == {
        TRACK_CONTROLLER_HW: [
            "--test-pi", "process",
            "--pi-log", str(tmp_path / "track-controller-hw.log"),
        ]
    }


def test_the_pi_log_dir_is_made_absolute(tmp_path, monkeypatch):
    """Check the Pi log dir is made absolute."""
    monkeypatch.chdir(tmp_path)
    options = _options("--test-pi", "process", "--pi-log-dir", "logs")
    args = measure._pi_args(options)[TRACK_CONTROLLER_HW]
    assert args[args.index("--pi-log") + 1] == str(
        tmp_path / "logs" / "track-controller-hw.log"
    )


def test_without_the_option_nothing_is_added():
    """Check without the option nothing is added."""
    options = _options("--test-pi", "process")
    assert "--pi-log" not in measure._pi_args(options)[TRACK_CONTROLLER_HW]


def test_the_pi_log_dir_needs_system(tmp_path):
    """Check the Pi log dir needs system."""
    with pytest.raises(SystemExit):
        measure._parse_args(["--pi-log-dir", str(tmp_path)])
