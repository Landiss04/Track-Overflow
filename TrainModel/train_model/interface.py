"""Train Model boundary contract.

These are the Train Model's own boundary types. The central harness
owns one pure mapping per producer-to-consumer edge and translates
between these types and the other modules' types.

Field names use the backend units in ``truth/conventions/units.md``.
Temperature is in degrees Celsius, grade is in degrees, and authority
is a count of blocks.
"""

import math
from dataclasses import dataclass
from typing import Literal, Protocol


# -------------------------------------------------------------------- #
# Configuration
# -------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class TrainConfig:
    """Configure a five-module Bombardier FLEXITY 2 (Blackpool).

    Primitives only. Everything derived is a property, so the set stays
    consistent if a primitive changes.
    """

    # Vehicle (datasheet)
    m_empty_kg: float = 40_900.0
    m_loaded_kg: float = 56_700.0           # at 4 pass./m^2
    length_m: float = 32.2
    width_m: float = 2.65
    height_m: float = 3.42
    capacity: int = 222                     # 74 seated + 148 standing
    v_max_mps: float = 70.0 / 3.6

    # Occupants (customer Q&A)
    passenger_mass_kg: float = 77.1107      # 170 lb
    n_crew: int = 5                         # 1 per car x 5 modules

    # Propulsion
    p_max_w: float = 480_000.0              # 4 x 120 kW, confirmed 2026-10-20

    # Rated performance, all at 2/3 load (datasheet)
    ref_load_fraction: float = 2.0 / 3.0
    # The medium-load 0 to 70 km/h average is a rating, not a cap.
    accel_ref_mps2: float = 0.5
    decel_service_mps2: float = 1.2
    decel_emergency_mps2: float = 2.73
    max_gradient: float = 0.06              # 60 per mille, datasheet

    # Environment
    c_rr: float = 0.002                     # rolling resistance, assumed
    g_mps2: float = 9.81

    # Disembark RNG, one generator instance per train
    seed: int = 0

    @property
    def m_ref_kg(self) -> float:
        """Return the reference mass at two-thirds payload in kg."""
        load_kg = self.m_loaded_kg - self.m_empty_kg
        return self.m_empty_kg + self.ref_load_fraction * load_kg

    @property
    def f_max_n(self) -> float:
        """Return the force in N to hold full load on the max grade."""
        m_full_kg = (
            self.m_empty_kg
            + (self.capacity + self.n_crew) * self.passenger_mass_kg
        )
        theta = math.atan(self.max_gradient)
        return (
            m_full_kg * self.g_mps2
            * (math.sin(theta) + self.c_rr * math.cos(theta))
        )

    @property
    def f_service_n(self) -> float:
        """Return the service brake force at the reference load in N."""
        return self.m_ref_kg * self.decel_service_mps2

    @property
    def f_emergency_n(self) -> float:
        """Return the emergency brake force at reference load in N."""
        return self.m_ref_kg * self.decel_emergency_mps2


# -------------------------------------------------------------------- #
# Shared value types
# -------------------------------------------------------------------- #

PlatformSide = Literal["L", "R", "LR"]  # "LR": platforms on both sides


@dataclass(frozen=True, slots=True)
class Beacon:
    """Represent a station beacon that fits in 128 characters."""

    # The size limit includes JSON syntax and ASCII escaping, so keep
    # the fields typed until encoding.
    station_name: str
    platform_side: PlatformSide
    underground: bool


@dataclass(frozen=True, slots=True)
class FailureState:
    """Independent and composable. All three true at once is valid."""

    engine: bool = False
    signal_pickup: bool = False
    brake: bool = False


# -------------------------------------------------------------------- #
# Inputs
# -------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class ControllerCommands:
    """From the Train Controller, every tick."""

    power_cmd_w: float
    service_brake: bool
    # Controller path only; a passenger pull is internal.
    emergency_brake: bool
    interior_lights: bool
    exterior_lights: bool
    door_left_open: bool
    door_right_open: bool
    temp_setpoint_c: float
    announcement: str


@dataclass(frozen=True, slots=True)
class TrackInfo:
    """From the Track Model, every tick.

    Terrain; unaffected by signal pickup failure.
    """

    block_id: str
    grade_deg: float                # positive uphill
    elevation_m: float
    speed_limit_mps: float
    polarity: bool
    # Station display metadata; None where absent. Not a boarding gate.
    station_name: str | None = None


@dataclass(frozen=True, slots=True)
class TrackSignal:
    """Track circuit data. Ignored while signal pickup has failed."""

    commanded_speed_mps: float
    # Blocks the train may travel before it must stop; nonnegative.
    authority_blocks: int


@dataclass(frozen=True, slots=True)
class TrackInputs:
    """From the Track Model, every tick."""

    track_info: TrackInfo
    track_signal: TrackSignal
    beacon: Beacon | None           # None when not over a beacon
    # Track Model sends one event at a station, within capacity.
    # Train Model checks rest, doors, count and capacity on any block.
    passengers_boarded: int


@dataclass(frozen=True, slots=True)
class TrainModelInputs:
    """Bundle the controller and track inputs for one tick."""

    controller: ControllerCommands
    track: TrackInputs


# -------------------------------------------------------------------- #
# Outputs
# -------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class ControllerOutputs:
    """To the Train Controller."""

    actual_speed_mps: float
    # Brake State, bool[2]: emergency then service. Engaged, not
    # commanded: failure blocks only service. When both engage, their
    # configured forces sum (October 20 SDD review).
    emergency_brake_active: bool    # controller or passenger
    service_brake_active: bool
    door_left_open: bool
    door_right_open: bool
    interior_lights_on: bool
    exterior_lights_on: bool
    cabin_temp_c: float
    # Passed through; both None (null) under signal pickup failure,
    # invalid data rather than a valid 0.
    commanded_speed_mps: float | None
    authority_blocks: int | None    # 0 = must stop
    # No speed limit: the Train Controller takes commanded speed as its
    # limit (its owner, 2026-10-28).
    # The station beacon of the block the train is on, every tick it is
    # there (heard on the block before); None elsewhere.
    beacon: Beacon | None


@dataclass(frozen=True, slots=True)
class TrackOutputs:
    """To the Track Model."""

    block_id: str
    offset_m: float                # signed front-of-train offset, m
    actual_speed_mps: float         # negative during rollback
    # True on the tick polarity reverses; table says int.
    block_changed: bool
    # Remaining, computed after the disembark draw.
    passenger_capacity: int


@dataclass(frozen=True, slots=True)
class TrainModelOutputs:
    """Bundle the controller and track outputs for one tick."""

    controller: ControllerOutputs
    track: TrackOutputs


@dataclass(frozen=True, slots=True)
class TrainModelSnapshot:
    """Full observable state for the Train Model UI."""

    mass_kg: float
    acceleration_mps2: float
    velocity_mps: float
    n_crew: int
    n_passengers: int
    passenger_ebrake_pulled: bool
    # Expose injected failures only in the Train Model UI.
    failures: FailureState
    outputs: TrainModelOutputs
    inputs: TrainModelInputs | None = None
    elapsed_s: float = 0.0


# -------------------------------------------------------------------- #
# Module contract
# -------------------------------------------------------------------- #

class TrainModel(Protocol):
    """Constructed as TrainModel(config: TrainConfig)."""

    config: TrainConfig

    def step(self, dt: float, inputs: TrainModelInputs) -> TrainModelOutputs:
        """Advance one tick.

dt is fixed by the harness and must be finite, positive and at
most 60 s. On/off inputs must be bools.
Numeric inputs must be finite; power, the speed limit, the
commanded speed, authority and the boarding count must be
nonnegative, and the grade strictly between -90 and 90 degrees.
Invalid inputs are rejected before any state is changed.

        Args:
            dt: Fixed duration in seconds.
            inputs: Controller commands and track inputs for the tick.

        Returns:
            The controller and track outputs for the tick.
        """
        ...

    def snapshot(self) -> TrainModelSnapshot:
        """Current state for display. No side effects."""
        ...

    # Train Model UI actions. Not cross-module inputs.

    def set_failures(self, failures: FailureState) -> None:
        """Murphy fault injection.

        Args:
            failures: Complete set of fault flags.
        """
        ...

    def pull_passenger_emergency_brake(self) -> None:
        """Latch the passenger emergency brake."""
        ...

    def clear_passenger_brake_for_test(self) -> None:
        """Clear the passenger brake for a developer test."""
        ...
