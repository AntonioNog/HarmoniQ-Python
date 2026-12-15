"""Compuertas y sus piezas: el vocabulario del lenguaje de circuitos."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class GateKind(str, Enum):
    """Compuerta soportada por el motor.

    El valor es el identificador que viaja al servidor, así que este enum es
    la fuente de verdad del contrato de compuertas.
    """

    I = "id"
    X = "x"
    Y = "y"
    Z = "z"
    H = "h"
    S = "s"
    T = "t"
    SDG = "sdg"
    TDG = "tdg"
    SX = "sx"
    SXDG = "sxdg"
    RX = "rx"
    RY = "ry"
    RZ = "rz"
    P = "p"
    U = "u"
    CX = "cx"
    SWAP = "swap"
    RXX = "rxx"
    RZZ = "rzz"
    CCX = "cxx"
    RCCX = "rccx"
    RC3X = "rc3x"
    CMULT = "cmult"
    BARRIER = "barrier"
    RESET = "reset"
    MEASURE = "measure"
    CONTROL = "control"
    CONDITIONAL = "if"
    PHASE_DISK = "phase_disk"
    Q = "q"

    @property
    def angle_count(self) -> int:
        if self in (GateKind.RX, GateKind.RY, GateKind.RZ,
                    GateKind.P, GateKind.RXX, GateKind.RZZ):
            return 1
        if self is GateKind.U:
            return 3
        return 0

    @property
    def target_count(self) -> int | None:
        """Cúbits objetivo que exige la compuerta; None si es variable."""
        single = {
            GateKind.I, GateKind.X, GateKind.Y, GateKind.Z, GateKind.H,
            GateKind.S, GateKind.T, GateKind.SDG, GateKind.TDG, GateKind.SX,
            GateKind.SXDG, GateKind.RX, GateKind.RY, GateKind.RZ, GateKind.P,
            GateKind.U, GateKind.RESET, GateKind.MEASURE, GateKind.PHASE_DISK,
            GateKind.Q, GateKind.CX, GateKind.CCX, GateKind.RCCX, GateKind.RC3X,
        }
        if self in single:
            return 1
        if self in (GateKind.SWAP, GateKind.RXX, GateKind.RZZ):
            return 2
        return None

    @property
    def is_structural(self) -> bool:
        return self in (GateKind.BARRIER, GateKind.PHASE_DISK, GateKind.Q,
                        GateKind.CONTROL, GateKind.CONDITIONAL)


@dataclass(frozen=True)
class Gate:
    """Una compuerta aplicada a cúbits concretos."""

    kind: GateKind
    targets: tuple[int, ...]
    controls: tuple[int, ...] = ()
    angles: tuple[float, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "targets", tuple(self.targets))
        object.__setattr__(self, "controls", tuple(self.controls))
        object.__setattr__(self, "angles", tuple(float(a) for a in self.angles))

    @property
    def qubits(self) -> tuple[int, ...]:
        """Todos los cúbits que toca: primero los objetivos, después los controles."""
        return self.targets + self.controls

    @property
    def angle(self) -> float | None:
        """El primer ángulo, o None si la compuerta no lleva ninguno."""
        return self.angles[0] if self.angles else None


@dataclass(frozen=True)
class QubitMeasurement:
    """Una medición de cúbits hacia bits clásicos."""

    qubits: tuple[int, ...]
    classical_bits: tuple[int, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "qubits", tuple(self.qubits))
        object.__setattr__(self, "classical_bits", tuple(self.classical_bits))


@dataclass(frozen=True)
class PlacedGate:
    """Compuerta ya ubicada en la rejilla del compositor."""

    gate: Gate
    column: int
    row: int
