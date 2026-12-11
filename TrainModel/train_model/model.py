"""Train Model implementation.

Point-mass longitudinal dynamics for one fixed consist, per the Train
Model backend design, section 1 and sections 5.1 to 5.95. State is SI
internally. The boundary uses degrees Celsius for temperature and
degrees for grade. The physics calculations use radians for grade.

Sites that take a default for an item the design leaves open are
marked ``OPEN(<section>)``.
"""

from __future__ import annotations

import math
import random

from utils.beacon_codec import encode_beacon
from train_model.interface import (
    Beacon,
    ControllerOutputs,
    FailureState,
    TrainConfig,
    TrainModelInputs,
    TrainModelOutputs,
    TrainModelSnapshot,
    TrackOutputs,
)

STUB = False

# OPEN(5.4): first-order lag toward the setpoint, k = 1/300 per second.
CABIN_TEMP_RATE_PER_S = 1.0 / 300.0
# OPEN(5.4): the design gives no initial cabin temperature.
INITIAL_CABIN_TEMP_C = 20.0

# No Track Info has been received before the first step.
_NO_BLOCK_ID = ""

#: The largest count the views can carry: Qt and QML hold counts as
#: 32-bit signed ints.
MAX_COUNT = 2**31 - 1

#: The longest step accepted, in s. The shared clock ticks 0.1 s
#: (D006); a far longer step overflowed elapsed time (Kevin).
MAX_DT_S = 60.0


class TrainModelError(Exception):
    """Base class for every Train Model error."""


class InvalidTimeStepError(TrainModelError):
    """Raised for a nonfinite or nonpositive time step."""


class InvalidInputError(TrainModelError, ValueError):
    """Raised for invalid numeric inputs, before state is changed."""


def _is_number(value: object) -> bool:
    # An int or a float. A bool is an int in Python but not a number
    # here: True would be 1 W, or one passenger.
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_finite(value: float) -> bool:
    # An int too large for a float overflows math.isfinite; to the model
    # it is no more finite than infinity.
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _sign(value: float) -> float:
    # Sign as -1.0, 0.0 or 1.0.
    return (value > 0.0) - (value < 0.0)


def _brakes_engaged(
    service_cmd: bool,
    emergency_cmd: bool,
    passenger_pulled: bool,
    brake_failed: bool,
) -> tuple[bool, bool]:
    """Return which brakes are engaged, as Brake State orders them.

    Brake State reports the brakes' actual state, not the commands. The
    braking force and the reported state both come from this function.

    Args:
        service_cmd: The Train Controller's service brake command.
        emergency_cmd: The Train Controller's emergency brake command.
        passenger_pulled: Whether the passenger pulled the brake.
        brake_failed: Whether Murphy has injected a brake failure.

    Returns:
        ``(emergency, service)``: whether each brake is engaged.
    """
    # Brake failure blocks the service brake only; the emergency brake,
    # commanded or pulled by a passenger, still works.
    emergency = emergency_cmd or passenger_pulled
    service = service_cmd and not brake_failed
    return emergency, service


class TrainModel:
    """Train Model. Constructed as ``TrainModel(config)``."""

    def __init__(self, config: TrainConfig) -> None:
        """Start at rest with crew only, no failures, and no inputs."""
        self.config = config
        self._rng = random.Random(config.seed)

        self._velocity_mps = 0.0
        self._accel_mps2 = 0.0
        self._offset_m = 0.0
        self._n_passengers = 0
        self._cabin_temp_c = INITIAL_CABIN_TEMP_C
        self._failures = FailureState()
        self._passenger_ebrake_pulled = False
        # Whether last tick's controller emergency brake was on while a
        # pull was latched. The pull clears when that command goes off.
        self._pull_held_by_controller = False
        # The last beacon heard. A beacon comes on the block before a
        # station and is reported while the train is on that station.
        self._held_beacon: Beacon | None = None
        self._last_polarity: bool | None = None
        self._door_left_open = False
        self._door_right_open = False
        # Whether this stop has drawn its disembark; a stop ends
        # when the train moves.
        self._stop_drawn = False
        self._last_inputs: TrainModelInputs | None = None
        self._elapsed_s = 0.0
        # Rounding lost from the running sum of dt so far (Kahan). Steps
        # of 0.1 s are not exact in binary; summed plainly, the clock
        # falls a second behind on whole seconds within an hour.
        self._elapsed_carry_s = 0.0

        self._outputs = self._build_outputs(
            inputs=None, block_changed=False
        )

    # ---------------------------------------------------------------- #
    # Protocol
    # ---------------------------------------------------------------- #

    def step(self, dt: float, inputs: TrainModelInputs) -> TrainModelOutputs:
        """Advance one tick of length ``dt`` seconds.

        Args:
            dt: Finite, positive sample period in seconds.
            inputs: This tick's controller commands and track inputs.

        Returns:
            The outputs for this tick.

        Raises:
            InvalidTimeStepError: If ``dt`` is outside the valid range.
            InvalidInputError: If numeric inputs are invalid.
        """
        self.validate_inputs(dt, inputs)
        cmd = inputs.controller
        track = inputs.track
        if self._pull_held_by_controller and not cmd.emergency_brake:
            # A passenger pull stays latched until the Train Controller
            # sends emergency brake false (Kevin Schillinger
            # 2026-10-28). A pull made since its last true is kept.
            self._passenger_ebrake_pulled = False
        self._pull_held_by_controller = (
            cmd.emergency_brake and self._passenger_ebrake_pulled
        )
        if track.beacon is not None:
            self._held_beacon = track.beacon

        # Train Controller owns the door interlock (October 20 review).
        # Model follows commands at any speed; the disabled historical
        # interlock below is not a pending ownership decision.
        stopped = self._velocity_mps == 0.0
        # door_left = cmd.door_left_open and stopped
        # door_right = cmd.door_right_open and stopped
        door_left = cmd.door_left_open
        door_right = cmd.door_right_open
        self._update_passengers(
            door_left, door_right, track.passengers_boarded,
            stopped=stopped,
        )
        self._door_left_open = door_left
        self._door_right_open = door_right

        block_changed = self._detect_block_change(track.track_info.polarity)
        if block_changed:
            self._offset_m = 0.0

        grade_rad = math.radians(track.track_info.grade_deg)
        self._integrate(dt, inputs, grade_rad)
        if self._velocity_mps != 0.0:
            # The controller now owns the historical door interlock.
            # self._door_left_open = False
            # self._door_right_open = False
            self._stop_drawn = False
        self._update_cabin_temp(dt, cmd.temp_setpoint_c)

        self._last_inputs = inputs
        self._add_elapsed(dt)
        self._outputs = self._build_outputs(inputs, block_changed)
        return self._outputs

    @staticmethod
    def validate_inputs(dt: float, inputs: TrainModelInputs) -> None:
        """Validate a step before any state changes or test actions.

        Args:
            dt: Proposed step duration in seconds.
            inputs: Controller commands and track inputs for the tick.
        """
        if not _is_number(dt) or not _is_finite(dt) or dt <= 0.0:
            raise InvalidTimeStepError(
                f"dt must be finite and positive, got {dt!r}"
            )
        if dt > MAX_DT_S:
            raise InvalidTimeStepError(
                f"dt must be at most {MAX_DT_S} s, got {dt}"
            )

        cmd = inputs.controller
        track = inputs.track
        # On/off inputs must be bools: a string "false" is truthy, and
        # sent as the service brake it engaged it (Kevin).
        flags = {
            "service_brake": cmd.service_brake,
            "emergency_brake": cmd.emergency_brake,
            "interior_lights": cmd.interior_lights,
            "exterior_lights": cmd.exterior_lights,
            "door_left_open": cmd.door_left_open,
            "door_right_open": cmd.door_right_open,
            "polarity": track.track_info.polarity,
        }
        if track.beacon is not None:
            flags["underground"] = track.beacon.underground
        for name, flag in flags.items():
            if not isinstance(flag, bool):
                raise InvalidInputError(
                    f"{name} must be True or False, got {flag!r}"
                )
        numeric = {
            "power_cmd_w": cmd.power_cmd_w,
            "temp_setpoint_c": cmd.temp_setpoint_c,
            "grade_deg": track.track_info.grade_deg,
            "elevation_m": track.track_info.elevation_m,
            "speed_limit_mps": track.track_info.speed_limit_mps,
            "commanded_speed_mps": track.track_signal.commanded_speed_mps,
            "passengers_boarded": track.passengers_boarded,
        }
        for name, value in numeric.items():
            if not _is_number(value):
                raise InvalidInputError(
                    f"{name} must be a number, got {value!r}"
                )
            if not _is_finite(value):
                raise InvalidInputError(f"{name} must be finite, got {value}")
        texts = {
            "block_id": track.track_info.block_id,
            "announcement": cmd.announcement,
        }
        if track.track_info.station_name is not None:
            texts["station_name"] = track.track_info.station_name
        if track.beacon is not None:
            texts["beacon station_name"] = track.beacon.station_name
        for name, text in texts.items():
            if not isinstance(text, str):
                raise InvalidInputError(f"{name} must be text, got {text!r}")
        if track.beacon is not None:
            try:
                encode_beacon(
                    track.beacon.station_name, track.beacon.platform_side,
                    track.beacon.underground,
                )
            except ValueError as error:
                raise InvalidInputError(str(error)) from error
        if cmd.power_cmd_w < 0.0:
            raise InvalidInputError("power_cmd_w must be nonnegative")
        # Values with no physical meaning (Kevin 2026-10-06).
        grade_deg = track.track_info.grade_deg
        if not -90.0 < grade_deg < 90.0:
            raise InvalidInputError(
                f"grade_deg must be between -90 and 90, got {grade_deg}"
            )
        if track.track_info.speed_limit_mps < 0.0:
            raise InvalidInputError("speed_limit_mps must be nonnegative")
        if track.track_signal.commanded_speed_mps < 0.0:
            raise InvalidInputError("commanded_speed_mps must be nonnegative")
        if not _is_number(track.passengers_boarded) or not isinstance(
                track.passengers_boarded, int
        ):
            raise InvalidInputError("passengers_boarded must be an integer")
        if track.passengers_boarded < 0:
            raise InvalidInputError("passengers_boarded must be nonnegative")
        if track.passengers_boarded > MAX_COUNT:
            raise InvalidInputError(
                f"passengers_boarded must be at most {MAX_COUNT}"
            )
        authority_blocks = track.track_signal.authority_blocks
        if not _is_number(authority_blocks) or not isinstance(
                authority_blocks, int
        ):
            raise InvalidInputError("authority_blocks must be an integer")
        if authority_blocks < 0:
            raise InvalidInputError("authority_blocks must be nonnegative")
        if authority_blocks > MAX_COUNT:
            raise InvalidInputError(
                f"authority_blocks must be at most {MAX_COUNT}"
            )

    def _add_elapsed(self, dt: float) -> None:
        # Compensated (Kahan) summation: the sum stays within an ulp of
        # exact however many steps it adds.
        step = dt - self._elapsed_carry_s
        total = self._elapsed_s + step
        self._elapsed_carry_s = (total - self._elapsed_s) - step
        self._elapsed_s = total

    def snapshot(self) -> TrainModelSnapshot:
        """Return the current state for display. No side effects."""
        return TrainModelSnapshot(
            mass_kg=self._mass_kg(),
            acceleration_mps2=self._accel_mps2,
            velocity_mps=self._velocity_mps,
            n_crew=self.config.n_crew,
            n_passengers=self._n_passengers,
            passenger_ebrake_pulled=self._passenger_ebrake_pulled,
            failures=self._failures,
            outputs=self._outputs,
            inputs=self._last_inputs,
            elapsed_s=self._elapsed_s,
        )

    def set_failures(self, failures: FailureState) -> None:
        """Apply discrete fault effects before the next physics step.

        Args:
            failures: Complete set of fault flags.
        """
        self._failures = failures
        self._refresh_discrete_outputs()

    def pull_passenger_emergency_brake(self) -> None:
        """Pull the passenger emergency brake."""
        self._passenger_ebrake_pulled = True
        self._refresh_discrete_outputs()

    def clear_passenger_brake_for_test(self) -> None:
        """Clear the passenger brake latch for a test override."""
        self._passenger_ebrake_pulled = False
        self._pull_held_by_controller = False
        self._refresh_discrete_outputs()

    def _refresh_discrete_outputs(self) -> None:
        # Report actions immediately, including while paused. Motion is
        # still integrated only by step(); do not advance time here.
        self._outputs = self._build_outputs(
            self._last_inputs, self._outputs.track.block_changed
        )

    # ---------------------------------------------------------------- #
    # Physics
    # ---------------------------------------------------------------- #

    def _mass_kg(self) -> float:
        # Operating mass; crew counts toward it.
        cfg = self.config
        occupants = cfg.n_crew + self._n_passengers
        return cfg.m_empty_kg + occupants * cfg.passenger_mass_kg

    def _traction_n(self, power_cmd_w: float, velocity_mps: float) -> float:
        # Section 1: P/|v| saturated at F_max. The motors push forward
        # only, so while the train rolls back they oppose the rollback.
        cfg = self.config
        if self._failures.engine:
            return 0.0
        # OPEN(1): no speed governing here; power is capped at P_max.
        p_eff_w = min(power_cmd_w, cfg.p_max_w)
        speed = abs(velocity_mps)
        if speed > 0.0:
            return min(p_eff_w / speed, cfg.f_max_n)
        # At v = 0, P/v saturates to F_max for any positive power.
        return cfg.f_max_n if p_eff_w > 0.0 else 0.0

    def _brake_n(self, service: bool, emergency: bool) -> float:
        # Brake forces come from m_ref, so the deceleration they
        # produce scales with operating mass; no cap.
        cfg = self.config
        emergency_on, service_on = _brakes_engaged(
            service, emergency,
            self._passenger_ebrake_pulled, self._failures.brake,
        )
        return (
            (cfg.f_emergency_n if emergency_on else 0.0)
            + (cfg.f_service_n if service_on else 0.0)
        )

    def _integrate(
        self, dt: float, inputs: TrainModelInputs, grade_rad: float
    ) -> None:
        # Commands are held throughout this tick. Solve traction at the
        # midpoint velocity: F * dx <= P * h, even on launch. Previous
        # ticks' accelerations never enter this tick's force balance.
        cfg = self.config
        cmd = inputs.controller
        m = self._mass_kg()
        f_brake = self._brake_n(cmd.service_brake, cmd.emergency_brake)
        f_grade = m * cfg.g_mps2 * math.sin(grade_rad)
        f_roll = cfg.c_rr * m * cfg.g_mps2 * math.cos(grade_rad)
        hold = f_brake + f_roll
        power = 0.0 if self._failures.engine else min(
            cmd.power_cmd_w, cfg.p_max_w
        )
        remaining = dt
        v = self._velocity_mps
        while remaining > 0.0:
            direction = _sign(v)
            if direction == 0.0:
                drive = self._traction_n(power, 0.0) - f_grade
                if abs(drive) <= hold:
                    break
                direction = _sign(drive)

            resistance = f_grade + direction * hold
            h = remaining
            if direction > 0.0 and power > 0.0:
                # Resolve the P/v transition and its relaxation time.
                # This bounds midpoint steps without a speed governor.
                v_base = power / cfg.f_max_n
                scale = max(v, v_base, math.ulp(0.0))
                h = min(h, m * scale * (scale / power))
                if 0.0 < resistance < cfg.f_max_n:
                    equilibrium = power / resistance
                    if math.isclose(
                        v, equilibrium, rel_tol=1e-12,
                        abs_tol=math.ulp(equilibrium)
                    ):
                        # At floating-point equilibrium, skip vanishing
                        # substeps rather than accumulating roundoff.
                        v = equilibrium
                        self._offset_m += v * remaining
                        break
                # A substep stays in one traction regime: it ends at the
                # base speed v_base = P / F_max rather than straddle it.
                if v < v_base or (
                        v == v_base and resistance > cfg.f_max_n
                ):
                    # This is exact because the force limit is constant.
                    v_next = v + h * (cfg.f_max_n - resistance) / m
                    if v_next > v_base:
                        h = min(
                            h, (v_base - v) * m
                            / (cfg.f_max_n - resistance)
                        )
                        v_next = v_base
                else:
                    # Power-limited. Scale the midpoint quadratic by
                    # speed to avoid squaring tiny velocities at very
                    # small powers.
                    b = v / scale - (h / scale) * resistance / (2.0 * m)
                    c = (h / scale) * (power / scale) / (2.0 * m)
                    root = math.hypot(b, 2.0 * math.sqrt(c))
                    u = (
                        (b + root) / 2.0 if b >= 0.0
                        else 2.0 * c / (root - b)
                    )
                    v_next = 2.0 * scale * u - v
                    if v_next < v_base < v:
                        # Slowing into the force limit: end where the
                        # same midpoint rule reaches v_base.
                        net = power / ((v + v_base) / 2.0) - resistance
                        if net < 0.0:
                            h = min(h, m * (v_base - v) / net)
                            v_next = v_base
            elif direction < 0.0 and power > 0.0:
                # Rolling back, the motors still push forward. The same
                # solve as above, in the backward speed w = -v.
                w = -v
                w_base = power / cfg.f_max_n
                if 0.0 < resistance < cfg.f_max_n:
                    equilibrium = power / resistance
                    if math.isclose(
                        w, equilibrium, rel_tol=1e-12,
                        abs_tol=math.ulp(equilibrium)
                    ):
                        # Traction balances the rollback.
                        v = -equilibrium
                        self._offset_m += v * remaining
                        break
                if w < w_base or (
                        w == w_base and resistance <= cfg.f_max_n
                ):
                    # Force-limited: F_max is constant: exact.
                    w_next = w + h * (resistance - cfg.f_max_n) / m
                    if w_next > w_base:
                        h = min(
                            h, (w_base - w) * m
                            / (resistance - cfg.f_max_n)
                        )
                        w_next = w_base
                else:
                    # Power-limited: traction P/u at the midpoint
                    # backward speed u takes exactly P*h out of the
                    # rollback. Both bounds on h keep the roots real.
                    scale = max(w, w_base, math.ulp(0.0))
                    h = min(h, m * scale * (scale / power) / 8.0)
                    if resistance < 0.0:
                        h = min(h, m * w / -resistance)
                    b = w / scale + (h / scale) * resistance / (2.0 * m)
                    c = (h / scale) * (power / scale) / (2.0 * m)
                    root = math.sqrt(max(b * b - 4.0 * c, 0.0))
                    u = scale * (b + root) / 2.0
                    w_next = 2.0 * u - w
                    if w_next < w_base < w:
                        # Slowing into the force limit: end where the
                        # same midpoint rule reaches w_base.
                        net = power / ((w + w_base) / 2.0) - resistance
                        if net > 0.0:
                            h = min(h, m * (w - w_base) / net)
                            w_next = w_base
                v_next = -w_next
            else:
                # No traction; all forces are constant.
                v_next = v - h * resistance / m

            if (v > 0.0 and v_next <= 0.0) or (v < 0.0 and v_next >= 0.0):
                # Integrate to the stop, then evaluate static holding or
                # gravity-driven reversal for the remainder of the tick.
                traction = self._traction_n(power, v / 2.0)
                a_stop = (traction - resistance) / m
                h = min(h, -v / a_stop)
                v_next = 0.0
            self._offset_m += h * (v + v_next) / 2.0
            remaining -= h
            v = v_next

        self._velocity_mps = v
        drive = self._traction_n(power, v) - f_grade
        if v == 0.0:
            self._accel_mps2 = (
                0.0 if abs(drive) <= hold
                else (drive - _sign(drive) * hold) / m
            )
        else:
            self._accel_mps2 = (drive - _sign(v) * hold) / m

    # ---------------------------------------------------------------- #
    # Blocks, passengers, cabin
    # ---------------------------------------------------------------- #

    def _detect_block_change(self, polarity: bool) -> bool:
        # OPEN(5.3): a block change is the tick polarity differs from
        # the previous tick. The first tick has no previous polarity.
        changed = (
            self._last_polarity is not None
            and polarity != self._last_polarity
        )
        self._last_polarity = polarity
        return changed

    def _update_passengers(
        self, door_left: bool, door_right: bool, boarded: int, *,
        stopped: bool,
    ) -> None:
        # Section 5.2: disembark first, then board, bounded both ways.
        # Passengers move only with the train at rest. With the door
        # interlock commented out, an open door no longer implies that,
        # so it is checked here.
        cfg = self.config
        # OPEN(5.2): uniform integer 0..onboard, drawn once per stop
        # (Kevin), on the first tick at rest with a door open. A stop
        # need not be at a station: with a door open, passengers can get
        # off (Kevin 2026-10-07). Without
        # the interlock a door can open before the train stops, so the
        # draw no longer waits for a door to open at rest.
        door_open = door_left or door_right
        if door_open and stopped and not self._stop_drawn:
            self._n_passengers -= self._rng.randint(0, self._n_passengers)
            self._stop_drawn = True
        # Track Model sends boarding events only at stations. The model
        # checks rest, doors, count and capacity without a station gate.
        # An ineligible event boards nobody and is not retained.
        if not (stopped and (door_left or door_right)):
            return
        room = cfg.capacity - self._n_passengers
        self._n_passengers += max(0, min(boarded, room))

    def _update_cabin_temp(self, dt: float, setpoint_c: float) -> None:
        # OPEN(5.4): exact discrete step of dT/dt = k (T_set - T).
        decay = math.exp(-CABIN_TEMP_RATE_PER_S * dt)
        self._cabin_temp_c = (
            setpoint_c + (self._cabin_temp_c - setpoint_c) * decay
        )

    # ---------------------------------------------------------------- #
    # Outputs
    # ---------------------------------------------------------------- #

    def _build_outputs(
        self, inputs: TrainModelInputs | None, block_changed: bool
    ) -> TrainModelOutputs:
        # Assemble outputs from state; before any step, no inputs exist.
        failures = self._failures
        service_cmd = False
        emergency_cmd = False
        commanded_speed_mps: float | None = 0.0
        authority_blocks: int | None = 0
        block_id = _NO_BLOCK_ID
        interior = False
        exterior = False
        beacon = None
        if inputs is not None:
            cmd = inputs.controller
            track = inputs.track
            service_cmd = cmd.service_brake
            emergency_cmd = cmd.emergency_brake
            block_id = track.track_info.block_id
            interior = cmd.interior_lights
            exterior = cmd.exterior_lights
            # The beacon of the block the train is on: the one heard on
            # the block before, while this block is its station; None
            # elsewhere (Kevin Schillinger 2026-10-28).
            held = self._held_beacon
            station = track.track_info.station_name
            if held is not None and station == held.station_name:
                beacon = held
            # Under signal pickup failure the track signal cannot be
            # read: commanded speed and authority are null, invalid
            # data, not a valid 0 (Kevin Schillinger 2026-10-28).
            if failures.signal_pickup:
                commanded_speed_mps = None
                authority_blocks = None
            else:
                commanded_speed_mps = track.track_signal.commanded_speed_mps
                authority_blocks = track.track_signal.authority_blocks
        ebrake, service = _brakes_engaged(
            service_cmd, emergency_cmd,
            self._passenger_ebrake_pulled, failures.brake,
        )

        return TrainModelOutputs(
            controller=ControllerOutputs(
                actual_speed_mps=self._velocity_mps,
                emergency_brake_active=ebrake,
                service_brake_active=service,
                door_left_open=self._door_left_open,
                door_right_open=self._door_right_open,
                interior_lights_on=interior,
                exterior_lights_on=exterior,
                cabin_temp_c=self._cabin_temp_c,
                commanded_speed_mps=commanded_speed_mps,
                authority_blocks=authority_blocks,
                beacon=beacon,
            ),
            track=TrackOutputs(
                block_id=block_id,
                offset_m=self._offset_m,
                actual_speed_mps=self._velocity_mps,
                block_changed=block_changed,
                passenger_capacity=self.config.capacity - self._n_passengers,
            ),
        )
