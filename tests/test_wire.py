"""El contrato con el servidor y el viaje redondo con el compositor."""
import json

import pytest

import harmoniq as hq
from harmoniq.client import (_map_error, circuit_create_body, circuit_from_stored,
                             simulation_body)


class TestSimulationBody:
    def test_uses_camel_case(self):
        body = simulation_body(hq.QuantumCircuit.bell(), hq.RunOptions(shots=2048))
        assert body["numQubits"] == 2
        assert body["shots"] == 2048
        assert body["basis"] == "Z"
        assert body["simulationMethod"] == "auto"
        assert body["priority"] == "normal"
        assert "gates" in body and "measurements" in body

    def test_gate_names_match_contract(self):
        gates = simulation_body(hq.QuantumCircuit.bell(), hq.RunOptions())["gates"]
        assert gates[0] == {"name": "h", "targets": [0]}
        assert gates[1] == {"name": "cx", "targets": [1], "controls": [0]}

    def test_angle_travels(self):
        c = hq.QuantumCircuit(1).ry(0, 1.25).measure_all()
        gates = simulation_body(c, hq.RunOptions())["gates"]
        assert gates[0]["name"] == "ry"
        assert gates[0]["angle"] == 1.25

    def test_service_travels_as_servicio(self):
        body = simulation_body(hq.QuantumCircuit.bell(),
                               hq.RunOptions(shots=10, service=hq.CURIOSITY))
        assert body["servicio"] == "Curiosity"

    def test_measurements_shape(self):
        body = simulation_body(hq.QuantumCircuit.bell(), hq.RunOptions())
        assert body["measurements"][0] == {"qubits": [0, 1], "classicalBits": [0, 1]}

    def test_noise_never_reaches_the_server(self):
        body = simulation_body(hq.QuantumCircuit.bell(),
                               hq.RunOptions(noise=hq.NoiseModel(dephasing=0.1)))
        assert "noise" not in body


class TestCircuitPersistence:
    def test_uses_snake_case(self):
        body = circuit_create_body(hq.QuantumCircuit.bell(), "Bell")
        assert body["num_qubits"] == 2
        assert body["num_classical_bits"] == 2
        assert body["is_private"] is True

    def test_measurements_are_saved(self):
        """El defecto corregido: antes se perdían al guardar."""
        body = circuit_create_body(hq.QuantumCircuit.bell(), "Bell")
        measures = [g for g in body["gates"] if g["type"] == "measure"]
        assert len(measures) == 2

    def round_trip(self, circuit):
        body = circuit_create_body(circuit, circuit.name or "x")
        body["id"] = "circuito-1"
        return circuit_from_stored(json.loads(json.dumps(body)))

    def test_gates_survive(self):
        original = (hq.QuantumCircuit(3, name="Rico").h(0).rx(1, 0.37).cx(0, 1)
                    .u(2, 0.2, 0.4, 0.6).ccx(0, 1, 2).measure_all())
        back = self.round_trip(original)
        assert back.qubit_count == original.qubit_count
        assert len(back.gates) == len(original.gates)
        for a, b in zip(back.gates, original.gates):
            assert a.kind == b.kind
            assert a.targets == b.targets
            assert a.controls == b.controls
            assert a.angles == pytest.approx(b.angles)

    def test_grid_placement_is_preserved(self):
        original = hq.QuantumCircuit.ghz(3)
        back = self.round_trip(original)
        assert [p.column for p in back.placed_gates] == [p.column for p in original.placed_gates]
        assert back.depth == original.depth

    def test_measurements_survive(self):
        back = self.round_trip(hq.QuantumCircuit.bell())
        assert back.has_measurements
        assert back.measurements[0].qubits == (0, 1)

    def test_recovered_circuit_runs(self):
        back = self.round_trip(hq.QuantumCircuit.ghz(3))
        run = hq.LocalSimulator(seed=5).run(back, shots=1024)
        correlated = run.counts.probability("000") + run.counts.probability("111")
        assert correlated == pytest.approx(1.0, abs=1e-12)

    def test_recovered_circuit_can_be_extended(self):
        back = self.round_trip(hq.QuantumCircuit.bell())
        previous = back.depth
        back.x(0)
        assert back.placed_gates[-1].column == previous
        assert back.depth == previous + 1

    def test_missing_gates_raises(self):
        with pytest.raises(hq.MissingCircuitData):
            circuit_from_stored({"id": "x", "num_qubits": 2})

    def test_sparse_gates_decode(self):
        circuit = circuit_from_stored({
            "id": "x", "num_qubits": 2, "num_classical_bits": 2,
            "gates": [{"type": "h", "column": 0, "row": 0, "qubits": {"targets": [0]}}]})
        assert circuit.gates[0].kind is hq.GateKind.H
        assert circuit.gates[0].controls == ()


class TestErrorMapping:
    def test_insufficient_credits_is_its_own_case(self):
        error = _map_error(400, b'{"detail": "Insufficient credit balance"}', {})
        assert isinstance(error, hq.InsufficientCredits)
        assert not error.retryable

    def test_unauthorized(self):
        assert isinstance(_map_error(401, b"", {}), hq.InvalidAPIKey)

    def test_server_error_is_retryable(self):
        error = _map_error(503, b"", {})
        assert error.retryable and error.status_code == 503

    def test_validation_detail_is_flattened(self):
        error = _map_error(422, b'{"detail": [{"msg": "campo"}, {"msg": "falta"}]}', {})
        assert "campo; falta" in str(error)

    def test_every_error_has_a_hint(self):
        for error in (hq.InvalidAPIKey(), hq.InsufficientCredits(), hq.Forbidden(),
                      hq.NotFound(), hq.InvalidRequest(), hq.RateLimited(),
                      hq.ServerError(500), hq.TransportError(OSError("x")),
                      hq.MissingCredential(), hq.TooManyQubits(30, 22)):
            assert hq.hint_for(error)
