import math

import pytest

import harmoniq as hq
from harmoniq.errors import WrongAngleCount, RepeatedQubit


def test_bell_structure():
    bell = hq.QuantumCircuit.bell()
    assert bell.qubit_count == 2
    assert [g.kind for g in bell.gates] == [hq.GateKind.H, hq.GateKind.CX]
    assert bell.gates[1].controls == (0,)
    assert bell.gates[1].targets == (1,)
    assert bell.has_measurements


def test_column_packing():
    """Compuertas en cúbits distintos comparten columna; en el mismo, avanzan."""
    c = hq.QuantumCircuit(2).h(0).h(1).cx(0, 1)
    assert [p.column for p in c.placed_gates] == [0, 0, 1]
    assert c.depth == 2


def test_gate_counts():
    assert hq.QuantumCircuit.ghz(3).gate_counts == (1, 2)


def test_measure_into_expands_classical_bits():
    c = hq.QuantumCircuit(1, clbits=1).measure(0, into=4)
    assert c.clbit_count == 5


def test_validate_rejects_wrong_angle_count():
    c = hq.QuantumCircuit(1)
    c.apply(hq.Gate(hq.GateKind.RX, (0,)))
    with pytest.raises(WrongAngleCount):
        c.validate()


def test_validate_rejects_repeated_qubit():
    c = hq.QuantumCircuit(2)
    c.apply(hq.Gate(hq.GateKind.CX, (0,), (0,)))
    with pytest.raises(RepeatedQubit):
        c.validate()


def test_valid_circuits_pass():
    hq.QuantumCircuit.bell().validate()
    hq.QuantumCircuit.qft(4).validate()


def test_append_remaps_qubits():
    host = hq.QuantumCircuit(4).append(hq.QuantumCircuit.bell(), on=[2, 3])
    assert host.gates[0].targets == (2,)
    assert host.gates[1].controls == (2,)
    assert host.gates[1].targets == (3,)


def test_qft_shape():
    qft = hq.QuantumCircuit.qft(3, swaps=False)
    assert sum(1 for g in qft.gates if g.kind is hq.GateKind.H) == 3
    assert sum(1 for g in qft.gates if g.kind is hq.GateKind.P) == 3


def test_diagram_renders():
    diagram = hq.QuantumCircuit.bell().diagram()
    assert "H" in diagram and "●" in diagram and "q0" in diagram


def test_out_of_range_qubit():
    with pytest.raises(IndexError):
        hq.QuantumCircuit(2).h(5)


class TestQASM:
    def test_bell(self):
        qasm = hq.to_openqasm(hq.QuantumCircuit.bell())
        assert qasm.startswith("OPENQASM 2.0;")
        assert "qreg q[2];" in qasm
        assert "h q[0];" in qasm
        assert "cx q[0],q[1];" in qasm
        assert "measure q[1] -> c[1];" in qasm

    def test_pi_notation(self):
        c = hq.QuantumCircuit(1).rx(0, math.pi / 2)
        assert "rx(pi/2) q[0];" in hq.to_openqasm(c)

    def test_controlled_z(self):
        c = hq.QuantumCircuit(2).cz(0, 1)
        assert "cz q[0],q[1];" in hq.to_openqasm(c)

    def test_unsupported_raises(self):
        c = hq.QuantumCircuit(1)
        c.apply(hq.Gate(hq.GateKind.PHASE_DISK, (0,)))
        with pytest.raises(hq.CircuitError):
            hq.to_openqasm(c)
