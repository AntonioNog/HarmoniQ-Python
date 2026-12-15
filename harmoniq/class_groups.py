"""Class-group arithmetic. Wire indices are zero-based, least significant bit first."""

from dataclasses import dataclass
import re
from .circuit import QuantumCircuit
from .gates import GateKind
from ._speculum import e2, composicion_lineal as v1, speculum_rapido as rp


@dataclass(frozen=True)
class Resources:
    wires: int
    ccx: int


def resources(width: int, variant="r_plus"):
    """Count a clean operation, including uncomputation. No gate expansion."""
    if type(width) is not int or width < 2:
        raise ValueError("width >= 2")
    if variant == "reduction":
        return Resources(97 * width + 223, 14 * width * (85 * (width + 5) + 10))
    if variant == "r_plus":
        return Resources(*rp.costs(width, True))
    if variant == "v1":
        return Resources(*v1.costs(width))
    raise ValueError("variant must be reduction, r_plus or v1")


def gate_stream(width: int, variant="r_plus"):
    """Each tuple lists controls first and the target last."""
    resources(width, variant)
    if variant == "reduction":
        return e2.compile_reducer(width)[2]()
    if variant == "v1":
        return v1.compile_composition(width)[1]()
    return rp.Speculum(width, shared=True).gates()


def _circuit(wires, gates):
    circuit = QuantumCircuit(wires, clbits=0)
    ops = (None, circuit.x, circuit.cx, circuit.ccx)
    for g in gates:
        ops[len(g)](*g)
    return circuit


def _materialize(width, variant):
    size = resources(width, variant)
    if width > 5:
        raise ValueError("Use resources() or gate_stream() above width 5")
    return _circuit(size.wires, gate_stream(width, variant))


def gauss_reduction(width: int):
    return _materialize(width, "reduction")


def class_group_multiply(width: int, variant="r_plus"):
    if variant not in ("v1", "r_plus"):
        raise ValueError("invalid composition variant")
    return _materialize(width, variant)


def tuples(circuit):
    if circuit.has_measurements:
        raise ValueError("measurements are not reversible gates")
    for placed in circuit.placed_gates:
        g = placed.gate
        if (
            (g.kind, len(g.controls))
            not in ((GateKind.X, 0), (GateKind.CX, 1), (GateKind.CCX, 2))
            or len(g.targets) != 1
            or g.angles
        ):
            raise ValueError("only X, CX and CCX are supported")
        yield g.controls + g.targets


class ReversiblePermutationEngine:
    """One integer per wire, one bit per independent input. No statevector."""

    def run(self, circuit, bits):
        return self.run_stream(circuit.qubit_count, tuples(circuit), bits)

    def run_stream(self, wires, gates, planes, *, lanes=1):
        q = list(planes)
        if type(lanes) is not int or lanes < 1 or len(q) != wires:
            raise ValueError("shape")
        mask = (1 << lanes) - 1
        if any(type(v) is not int or not 0 <= v <= mask for v in q):
            raise ValueError("invalid bit plane")
        for g in gates:
            if (
                not 1 <= len(g) <= 3
                or len(set(g)) != len(g)
                or any(type(i) is not int or not 0 <= i < wires for i in g)
            ):
                raise ValueError(f"invalid operands {g}")
            q[g[-1]] ^= (
                mask if len(g) == 1 else q[g[0]] if len(g) == 2 else q[g[0]] & q[g[1]]
            )
        return q


def export_reversible(circuit, version=3):
    """Write only the exact reversible subset. Use HarmoniQ's exporter for general QASM 2."""
    if version not in (2, 3):
        raise ValueError("QASM version")
    w = circuit.qubit_count
    header = (
        f'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[{w}];\n'
        if version == 2
        else f'OPENQASM 3.0;\ninclude "stdgates.inc";\nqubit[{w}] q;\n'
    )
    return header + "".join(
        ("", "x", "cx", "ccx")[len(g)] + " " + ",".join(f"q[{i}]" for i in g) + ";\n"
        for g in tuples(circuit)
    )


def import_reversible(text):
    """Read the line-oriented q register subset emitted here and by SPECULUM."""
    lines = iter(s.strip() for s in text.splitlines() if s.strip())
    header = (next(lines, ""), next(lines, ""))
    if header == ("OPENQASM 3.0;", 'include "stdgates.inc";'):
        pat = r"qubit\[(\d+)\] q;"
    elif header == ("OPENQASM 2.0;", 'include "qelib1.inc";'):
        pat = r"qreg q\[(\d+)\];"
    else:
        raise ValueError("unsupported QASM header")
    m = re.fullmatch(pat, next(lines, ""))
    if not m:
        raise ValueError("invalid register")
    w = int(m[1])
    if not 1 <= w <= 1_000_000:
        raise ValueError("wire count")

    def gates():
        for line in lines:
            match = re.fullmatch(r"(x|cx|ccx)\s+q\[\d+\](,\s*q\[\d+\]){0,2};", line)
            if not match:
                raise ValueError(line)
            indices = tuple(map(int, re.findall(r"\d+", line)))
            if len(indices) != len(match[1]):
                raise ValueError(line)
            yield indices

    return _circuit(w, gates())
