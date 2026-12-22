"""Compuertas compuestas escritas con las que el motor aplica directamente."""
from __future__ import annotations

import math

from .gates import Gate, GateKind as K


def _relative_toffoli_tail(a: int, b: int, t: int) -> list[Gate]:
    return [Gate(K.CX, (t,), (a,)), Gate(K.T, (t,)),
            Gate(K.CX, (t,), (b,)), Gate(K.TDG, (t,))]


def expand(gate: Gate) -> list[Gate]:
    """Equivalente exacto, fase global incluida, con compuertas de un cúbit,
    controladas, `swap`, `rxx` y `rzz`. Lo que ya es directo sale igual."""
    k, theta = gate.kind, gate.angle

    if k is K.SWAP and gate.controls:
        a, b = gate.targets
        return [Gate(K.CX, (a,), (b,)),
                Gate(K.X, (b,), (*gate.controls, a)),
                Gate(K.CX, (a,), (b,))]

    if k is K.RYY:
        a, b = gate.targets
        return [Gate(K.SDG, (a,)), Gate(K.SDG, (b,)),
                Gate(K.RXX, (a, b), angles=(theta,)),
                Gate(K.S, (a,)), Gate(K.S, (b,))]

    if k is K.RZX:
        a, b = gate.targets
        return [Gate(K.H, (b,)), Gate(K.RZZ, (a, b), angles=(theta,)), Gate(K.H, (b,))]

    if k is K.ISWAP:
        half = -math.pi / 2
        return [Gate(K.RXX, gate.targets, angles=(half,)),
                *expand(Gate(K.RYY, gate.targets, angles=(half,)))]

    if k is K.ECR:
        quarter = math.pi / 4
        return [*expand(Gate(K.RZX, gate.targets, angles=(quarter,))),
                Gate(K.X, gate.targets[:1]),
                *expand(Gate(K.RZX, gate.targets, angles=(-quarter,)))]

    if k is K.RCCX and len(gate.controls) == 2:
        (a, b), t = gate.controls, gate.targets[0]
        return [Gate(K.H, (t,)), Gate(K.T, (t,)),
                Gate(K.CX, (t,), (b,)), Gate(K.TDG, (t,)),
                *_relative_toffoli_tail(a, b, t), Gate(K.H, (t,))]

    if k is K.RC3X and len(gate.controls) == 3:
        (a, b, c), t = gate.controls, gate.targets[0]
        side = [Gate(K.H, (t,)), Gate(K.T, (t,)),
                Gate(K.CX, (t,), (c,)), Gate(K.TDG, (t,)), Gate(K.H, (t,))]
        middle = _relative_toffoli_tail(a, b, t)
        return [*side, *middle, *middle, *side]

    return [gate]


def expand_for_qasm(gate: Gate) -> list[Gate]:
    """Como `expand`, y además lo que qelib1.inc no trae como controlada."""
    controls, k = gate.controls, gate.kind
    if len(controls) == 1:
        c, t = controls[0], gate.targets[0]
        if k is K.SX:
            return [Gate(K.H, (t,)), Gate(K.P, (t,), controls, (math.pi / 2,)),
                    Gate(K.H, (t,))]
        if k is K.RX:
            return [Gate(K.H, (t,)), Gate(K.RZ, (t,), controls, gate.angles),
                    Gate(K.H, (t,))]
        if k is K.RY:
            half = gate.angle / 2
            return [Gate(K.RY, (t,), angles=(half,)), Gate(K.CX, (t,), (c,)),
                    Gate(K.RY, (t,), angles=(-half,)), Gate(K.CX, (t,), (c,))]
    if len(controls) == 2 and k is K.Z:
        t = gate.targets[0]
        return [Gate(K.H, (t,)), Gate(K.CCX, (t,), controls), Gate(K.H, (t,))]
    return expand(gate)
