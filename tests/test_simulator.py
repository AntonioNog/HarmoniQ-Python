"""El simulador se contrasta contra valores calculables a mano."""
import math

import pytest

import harmoniq as hq

SIM = hq.LocalSimulator(seed=20261214)


def test_initial_state_is_zero():
    state = SIM.statevector(hq.QuantumCircuit(2))
    assert state.probability("00") == pytest.approx(1.0, abs=1e-12)
    assert state.norm == pytest.approx(1.0, abs=1e-12)


def test_x_flips_to_one():
    state = SIM.statevector(hq.QuantumCircuit(1).x(0))
    assert state.probability("1") == pytest.approx(1.0, abs=1e-12)


def test_qubit_order_convention():
    """El cúbit 0 es el carácter de más a la izquierda."""
    state = SIM.statevector(hq.QuantumCircuit(3).x(0))
    assert state.probability("100") == pytest.approx(1.0, abs=1e-12)


def test_bell_statevector():
    state = SIM.statevector(hq.QuantumCircuit.bell())
    assert state.probability("00") == pytest.approx(0.5, abs=1e-12)
    assert state.probability("11") == pytest.approx(0.5, abs=1e-12)
    assert state.probability("01") == pytest.approx(0.0, abs=1e-12)


def test_entanglement_shrinks_bloch_vector():
    state = SIM.statevector(hq.QuantumCircuit.bell())
    for qubit in (0, 1):
        x, y, z = state.bloch(qubit)
        assert math.sqrt(x * x + y * y + z * z) == pytest.approx(0.0, abs=1e-12)


def test_bloch_for_pure_states():
    assert SIM.statevector(hq.QuantumCircuit(1)).bloch(0)[2] == pytest.approx(1.0, abs=1e-12)
    plus = SIM.statevector(hq.QuantumCircuit(1).h(0))
    assert plus.bloch(0)[0] == pytest.approx(1.0, abs=1e-12)
    plus_i = SIM.statevector(hq.QuantumCircuit(1).h(0).s(0))
    assert plus_i.bloch(0)[1] == pytest.approx(1.0, abs=1e-12)


def test_rx_pi_equals_x():
    state = SIM.statevector(hq.QuantumCircuit(1).rx(0, math.pi))
    assert state.probability("1") == pytest.approx(1.0, abs=1e-12)


def test_ry_follows_theory():
    """La probabilidad tras RY(θ) sigue sin²(θ/2)."""
    for step in range(9):
        theta = step / 8 * math.pi
        state = SIM.statevector(hq.QuantumCircuit(1).ry(0, theta))
        assert state.probability("1") == pytest.approx(math.sin(theta / 2) ** 2, abs=1e-12)


def test_rz_only_changes_phase():
    state = SIM.statevector(hq.QuantumCircuit(1).h(0).rz(0, 1.234))
    assert state.probability("0") == pytest.approx(0.5, abs=1e-12)


def test_ccx_truth_table():
    on = SIM.statevector(hq.QuantumCircuit(3).x(0).x(1).ccx(0, 1, 2))
    assert on.probability("111") == pytest.approx(1.0, abs=1e-12)
    off = SIM.statevector(hq.QuantumCircuit(3).x(0).ccx(0, 1, 2))
    assert off.probability("100") == pytest.approx(1.0, abs=1e-12)


def test_swap():
    state = SIM.statevector(hq.QuantumCircuit(2).x(0).swap(0, 1))
    assert state.probability("01") == pytest.approx(1.0, abs=1e-12)


def test_cz_phase():
    state = SIM.statevector(hq.QuantumCircuit(2).x(0).x(1).cz(0, 1))
    assert state.amplitude("11").real == pytest.approx(-1.0, abs=1e-12)


def test_rzz_is_diagonal():
    state = SIM.statevector(hq.QuantumCircuit(2).h(0).h(1).rzz(0, 1, 0.7))
    for base in ("00", "01", "10", "11"):
        assert state.probability(base) == pytest.approx(0.25, abs=1e-12)


def test_qft_on_zero_is_uniform():
    state = SIM.statevector(hq.QuantumCircuit.qft(3))
    for index in range(8):
        assert state.probabilities[index] == pytest.approx(1 / 8, abs=1e-12)


def test_reset_returns_to_zero():
    state = SIM.statevector(hq.QuantumCircuit(1).x(0).reset(0))
    assert state.probability("0") == pytest.approx(1.0, abs=1e-12)


def test_norm_is_preserved():
    c = (hq.QuantumCircuit(4).h_all().cx(0, 1).ry(2, 0.9)
         .ccx(0, 1, 3).rzz(1, 2, 0.4).swap(0, 3))
    assert SIM.statevector(c).norm == pytest.approx(1.0, abs=1e-10)


def test_sampling_is_reproducible():
    a = hq.LocalSimulator(seed=7).run(hq.QuantumCircuit.bell(), shots=512)
    b = hq.LocalSimulator(seed=7).run(hq.QuantumCircuit.bell(), shots=512)
    assert a.counts == b.counts


def test_sampling_matches_distribution():
    run = SIM.run(hq.QuantumCircuit.bell(), shots=8192)
    assert run.counts.total == 8192
    assert run.counts.probability("00") == pytest.approx(0.5, abs=0.03)
    assert run.counts.probability("01") == 0.0


def test_partial_measurement():
    c = hq.QuantumCircuit(3).x(0).measure(0, into=0)
    assert SIM.run(c, shots=64).counts == {"1": 64}


def test_x_basis_measurement():
    c = hq.QuantumCircuit(1).h(0).measure_all()
    run = SIM.run(c, options=hq.RunOptions(shots=256, basis="X"))
    assert run.counts == {"0": 256}


def test_too_many_qubits():
    with pytest.raises(hq.TooManyQubits):
        SIM.statevector(hq.QuantumCircuit(hq.LocalSimulator.MAX_QUBITS + 1))
