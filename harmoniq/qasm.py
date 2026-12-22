"""Puente de interoperabilidad: exportación a OpenQASM 2.0.

El formato nativo de HarmoniQ es HQC (ver hqc.py y HQC.md), que no pierde
nada: rejilla, ruido, configuración de ejecución y el vocabulario completo de
la plataforma. OpenQASM 2.0 no puede cargar nada de eso y rechaza varias
compuertas, pero lo lee todo el ecosistema, así que este puente se mantiene
para llevar circuitos a Qiskit, Cirq o tket. Es solo de salida.
"""
from __future__ import annotations

import math

from .errors import UnsupportedInQASM
from .expansion import expand_for_qasm
from .gates import Gate, GateKind


def _format_angle(value: float) -> str:
    """Ángulos en notación de pi, para que el archivo se lea bien."""
    if value == 0:
        return "0"
    ratio = value / math.pi
    for denominator in (1.0, 2.0, 4.0, 8.0, 16.0):
        scaled = ratio * denominator
        if abs(round(scaled) - scaled) < 1e-9:
            numerator = int(round(scaled))
            if numerator == 0:
                return "0"
            head = "pi" if numerator == 1 else ("-pi" if numerator == -1 else f"{numerator}*pi")
            return head if denominator == 1 else f"{head}/{int(denominator)}"
    return f"{value:.10g}"


def _line(gate: Gate, qreg: str) -> str:
    def ref(q: int) -> str:
        return f"{qreg}[{q}]"

    def args(angles) -> str:
        return "(" + ",".join(_format_angle(a) for a in angles) + ")" if angles else ""

    if gate.kind is GateKind.BARRIER:
        if not gate.targets:
            return f"barrier {qreg};"
        return "barrier " + ",".join(ref(q) for q in gate.targets) + ";"
    if gate.kind is GateKind.RESET and gate.targets:
        return f"reset {ref(gate.targets[0])};"
    if gate.kind.is_structural:
        raise UnsupportedInQASM(gate.kind)

    targets = ",".join(ref(q) for q in gate.targets)

    if not gate.controls:
        name = "id" if gate.kind is GateKind.I else gate.kind.value
        return f"{name}{args(gate.angles)} {targets};"

    if len(gate.controls) == 1:
        control = ref(gate.controls[0])
        mapping = {GateKind.X: "cx", GateKind.CX: "cx", GateKind.Z: "cz",
                   GateKind.Y: "cy", GateKind.H: "ch"}
        if gate.kind in mapping:
            return f"{mapping[gate.kind]} {control},{targets};"
        if gate.kind is GateKind.P:
            return f"cu1{args(gate.angles)} {control},{targets};"
        if gate.kind is GateKind.RZ:
            return f"crz{args(gate.angles)} {control},{targets};"
        raise UnsupportedInQASM(gate.kind)

    if len(gate.controls) == 2 and gate.kind in (GateKind.X, GateKind.CCX):
        controls = ",".join(ref(q) for q in gate.controls)
        return f"ccx {controls},{targets};"

    raise UnsupportedInQASM(gate.kind)


def _lines(gate: Gate, qreg: str) -> list[str]:
    parts = expand_for_qasm(gate)
    if len(parts) == 1:
        return [_line(gate, qreg)]
    return [line for part in parts for line in _lines(part, qreg)]


def to_openqasm(circuit, qreg: str = "q", creg: str = "c") -> str:
    """Exporta el circuito a OpenQASM 2.0."""
    lines = ["OPENQASM 2.0;", 'include "qelib1.inc";',
             f"qreg {qreg}[{circuit.qubit_count}];"]
    if circuit.clbit_count > 0:
        lines.append(f"creg {creg}[{circuit.clbit_count}];")
    for placed in circuit.placed_gates:
        lines.extend(_lines(placed.gate, qreg))
    for measurement in circuit.measurements:
        for qubit, bit in zip(measurement.qubits, measurement.classical_bits):
            lines.append(f"measure {qreg}[{qubit}] -> {creg}[{bit}];")
    return "\n".join(lines) + "\n"
