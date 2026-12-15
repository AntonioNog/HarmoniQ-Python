"""Cada canal contra su fórmula analítica."""
import pytest

import harmoniq as hq

SIM = hq.LocalSimulator(seed=99)


def one_qubit(build):
    c = hq.QuantumCircuit(1)
    build(c)
    return c


def test_depolarizing_three_quarters_is_maximally_mixed():
    rho = SIM.density_matrix(one_qubit(lambda c: c.i(0)),
                             hq.NoiseModel(depolarizing_single=0.75))
    assert rho.probability("0") == pytest.approx(0.5, abs=1e-12)
    assert rho.purity == pytest.approx(0.5, abs=1e-12)
    assert rho.trace == pytest.approx(1.0, abs=1e-12)


def test_depolarizing_population_follows_theory():
    """Partiendo de |0>, deja P(1) = 2p/3."""
    for p in (0.0, 0.1, 0.3, 0.6):
        rho = SIM.density_matrix(one_qubit(lambda c: c.i(0)),
                                 hq.NoiseModel(depolarizing_single=p))
        assert rho.probability("1") == pytest.approx(2 * p / 3, abs=1e-12)
        assert rho.trace == pytest.approx(1.0, abs=1e-12)


def test_dephasing_shrinks_coherence_only():
    """<X> = 1 - 2p, sin mover poblaciones."""
    for p in (0.0, 0.2, 0.5):
        rho = SIM.density_matrix(one_qubit(lambda c: c.h(0)), hq.NoiseModel(dephasing=p))
        assert rho.bloch(0)[0] == pytest.approx(1 - 2 * p, abs=1e-12)
        assert rho.probability("0") == pytest.approx(0.5, abs=1e-12)


def test_amplitude_damping_follows_theory():
    """Partiendo de |1>, queda P(1) = 1 - gamma."""
    for gamma in (0.0, 0.25, 0.5, 0.9, 1.0):
        rho = SIM.density_matrix(one_qubit(lambda c: c.x(0)),
                                 hq.NoiseModel(amplitude_damping=gamma))
        assert rho.probability("1") == pytest.approx(1 - gamma, abs=1e-12)
        assert rho.trace == pytest.approx(1.0, abs=1e-12)


def test_density_matrix_agrees_with_statevector_when_ideal():
    for circuit in (hq.QuantumCircuit.bell(), hq.QuantumCircuit.ghz(3), hq.QuantumCircuit.qft(3)):
        state = SIM.statevector(circuit)
        rho = SIM.density_matrix(circuit, hq.NoiseModel.ideal())
        assert rho.is_pure()
        for index in range(1 << circuit.qubit_count):
            assert rho.probabilities[index] == pytest.approx(
                state.probabilities[index], abs=1e-10)


def test_noise_reduces_purity():
    previous = 1.0
    for p in (0.0, 0.05, 0.15, 0.4):
        rho = SIM.density_matrix(hq.QuantumCircuit.bell(), hq.NoiseModel(depolarizing_two=p))
        assert rho.purity <= previous + 1e-12
        assert rho.trace == pytest.approx(1.0, abs=1e-10)
        previous = rho.purity
    assert previous < 1.0


def test_noisy_bell_leaks():
    rho = SIM.density_matrix(hq.QuantumCircuit.bell(), hq.NoiseModel(depolarizing_two=0.2))
    correlated = rho.probability("00") + rho.probability("11")
    leak = rho.probability("01") + rho.probability("10")
    assert correlated > leak > 0
    assert correlated + leak == pytest.approx(1.0, abs=1e-10)


def test_readout_error_always_flips():
    c = hq.QuantumCircuit(1).x(0).measure_all()
    run = SIM.run(c, options=hq.RunOptions(shots=128, noise=hq.NoiseModel(readout_error=1.0)))
    assert run.counts == {"0": 128}


def test_readout_error_is_statistical():
    c = hq.QuantumCircuit(1).x(0).measure_all()
    run = SIM.run(c, options=hq.RunOptions(shots=4096, noise=hq.NoiseModel(readout_error=0.25)))
    assert run.counts.probability("0") == pytest.approx(0.25, abs=0.03)


def test_readout_error_keeps_statevector_path():
    run = SIM.run(hq.QuantumCircuit.bell(),
                  options=hq.RunOptions(shots=64, noise=hq.NoiseModel(readout_error=0.1)))
    assert run.hardware_stats["method"] == "statevector"


def test_physical_parameters_produce_noise():
    """El defecto corregido: los parámetros físicos ya no se ignoran."""
    options = hq.RunOptions(shots=10, magnetic_field_stability=0.5)
    model = options.resolved_noise()
    assert not model.is_ideal
    assert model.dephasing > 0


def test_perfect_parameters_mean_no_noise():
    options = hq.RunOptions(shots=10, magnetic_field_stability=1.0,
                            temperature=0.0, laser_intensity_noise=0.0)
    assert options.resolved_noise().is_ideal


def test_explicit_noise_wins():
    options = hq.RunOptions(shots=10, magnetic_field_stability=0.1,
                            noise=hq.NoiseModel(depolarizing_single=0.02))
    model = options.resolved_noise()
    assert model.depolarizing_single == 0.02
    assert model.dephasing == 0


def test_no_options_means_ideal():
    assert hq.RunOptions(shots=10).resolved_noise().is_ideal


def test_calibration_is_adjustable():
    soft = hq.NoiseModel.trapped_ion(temperature=5)
    calibration = hq.TrappedIonCalibration(two_qubit_error_per_millikelvin=0.01)
    strong = hq.NoiseModel.trapped_ion(temperature=5, calibration=calibration)
    assert strong.depolarizing_two > soft.depolarizing_two


def test_noisy_run_reports_density_matrix():
    run = SIM.run(hq.QuantumCircuit.bell(),
                  options=hq.RunOptions(shots=256, noise=hq.NoiseModel(depolarizing_two=0.05)))
    assert run.hardware_stats["method"] == "density-matrix"
    assert "purity" in run.hardware_stats


def test_noisy_run_has_lower_ceiling():
    big = hq.QuantumCircuit.ghz(hq.LocalSimulator.MAX_NOISY_QUBITS + 1)
    with pytest.raises(hq.TooManyQubits):
        SIM.run(big, options=hq.RunOptions(shots=8, noise=hq.NoiseModel(dephasing=0.01)))


def test_ideal_run_keeps_high_ceiling():
    big = hq.QuantumCircuit.ghz(hq.LocalSimulator.MAX_NOISY_QUBITS + 1)
    assert SIM.run(big, shots=16).counts.total == 16
