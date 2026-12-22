"""Compuertas de varios cúbits contra su definición algebraica."""
import json
import math

import numpy as np
import pytest

import harmoniq as hq
from harmoniq.gates import Gate, GateKind as K

I = np.eye(2)
X = np.array([[0, 1], [1, 0]], dtype=complex)
Y = np.array([[0, -1j], [1j, 0]])
Z = np.diag([1, -1]).astype(complex)
H = (X + Z) / math.sqrt(2)
SX = np.array([[1 + 1j, 1 - 1j], [1 - 1j, 1 + 1j]]) / 2
SWAP = np.eye(4)[[0, 2, 1, 3]]
T = 0.7


def exp_i(g, t=T):
    return math.cos(t / 2) * np.eye(len(g)) - 1j * math.sin(t / 2) * g


def controlled(m, controls=1):
    out = np.eye(len(m) * 2 ** controls, dtype=complex)
    out[-len(m):, -len(m):] = m
    return out


CASES = [
    ("cy", 2, (), controlled(Y)),
    ("cz", 2, (), controlled(Z)),
    ("ch", 2, (), controlled(H)),
    ("csx", 2, (), controlled(SX)),
    ("cp", 2, (T,), controlled(np.diag([1, np.exp(1j * T)]))),
    ("crx", 2, (T,), controlled(exp_i(X))),
    ("cry", 2, (T,), controlled(exp_i(Y))),
    ("crz", 2, (T,), controlled(exp_i(Z))),
    ("ccz", 3, (), controlled(Z, 2)),
    ("cswap", 3, (), controlled(SWAP)),
    ("rxx", 2, (T,), exp_i(np.kron(X, X))),
    ("ryy", 2, (T,), exp_i(np.kron(Y, Y))),
    ("rzz", 2, (T,), exp_i(np.kron(Z, Z))),
    ("rzx", 2, (T,), exp_i(np.kron(Z, X))),
    ("iswap", 2, (), np.diag([1, 1j, 1j, 1]) @ SWAP),
    ("ecr", 2, (), (np.kron(X, I) - np.kron(Y, X)) / math.sqrt(2)),
]


def unitary(build, n):
    columns = []
    for basis in range(2 ** n):
        c = hq.QuantumCircuit(n)
        for q in range(n):
            if basis >> (n - 1 - q) & 1:
                c.x(q)
        build(c)
        columns.append(hq.local().statevector(c).amplitudes)
    return np.array(columns).T


@pytest.mark.parametrize("name,n,angles,expected", CASES, ids=[c[0] for c in CASES])
def test_matrix(name, n, angles, expected):
    got = unitary(lambda c: getattr(c, name)(*range(n), *angles), n)
    np.testing.assert_allclose(got, expected, atol=1e-12)


@pytest.mark.parametrize("name,controls", [("rccx", 2), ("rc3x", 3)])
def test_relative_toffoli(name, controls):
    n = controls + 1
    got = unitary(lambda c: getattr(c, name)(*range(n)), n)
    np.testing.assert_allclose(np.abs(got), controlled(X, controls), atol=1e-12)
    assert not np.allclose(got, controlled(X, controls))


@pytest.mark.parametrize("name,n,angles,expected", CASES, ids=[c[0] for c in CASES])
def test_density_agrees_with_statevector(name, n, angles, expected):
    c = hq.QuantumCircuit(n).h_all().ry(0, 0.4)
    getattr(c, name)(*range(n), *angles)
    psi = hq.local().statevector(c).amplitudes
    rho = hq.local().density_matrix(c, hq.NoiseModel.ideal()).elements
    np.testing.assert_allclose(rho, np.outer(psi, psi.conj()), atol=1e-12)


ALL = [(c[0], c[1], c[2]) for c in CASES] + [("rccx", 3, ()), ("rc3x", 4, ())]


@pytest.mark.parametrize("name,n,angles", ALL, ids=[c[0] for c in ALL])
def test_round_trips(name, n, angles):
    c = getattr(hq.QuantumCircuit(n), name)(*range(n), *angles)
    gate = c.gates[0]
    assert hq.from_hqc(hq.to_hqc(c)).circuit.gates == [gate]
    assert hq.from_hqc_json(hq.to_hqc_json(c)).circuit.gates == [gate]

    stored = json.loads(json.dumps(hq.circuit_create_body(c, "x")))
    assert stored["gates"][0]["type"] == name
    assert hq.circuit_from_stored(stored).gates == [gate]


@pytest.mark.parametrize("name,n,angles", ALL, ids=[c[0] for c in ALL])
def test_openqasm_only_uses_qelib(name, n, angles):
    qelib = {"h", "x", "s", "sdg", "t", "tdg", "ry", "cx", "cy", "cz", "ch", "crz",
             "cu1", "ccx", "rxx", "rzz"}
    c = getattr(hq.QuantumCircuit(n), name)(*range(n), *angles)
    body = hq.to_openqasm(c).splitlines()[4:]
    assert body and {line.split("(")[0].split()[0] for line in body} <= qelib


def test_noise_counts_once_per_gate():
    noise = hq.NoiseModel(depolarizing_two=0.1)
    ideal = hq.QuantumCircuit(2).h(0)
    rho = hq.local().density_matrix(hq.QuantumCircuit(2).h(0).iswap(0, 1), noise)
    ref = hq.local().density_matrix(hq.QuantumCircuit(2).h(0).cz(0, 1), noise)
    assert ideal.depth == 1
    assert rho.purity == pytest.approx(ref.purity)


def test_wire_keeps_base_gate_and_controls():
    body = hq.simulation_body(hq.QuantumCircuit(3).crx(0, 1, T).cswap(0, 1, 2),
                              hq.RunOptions())
    assert body["gates"] == [
        {"name": "rx", "targets": [1], "controls": [0], "angle": T},
        {"name": "swap", "targets": [1, 2], "controls": [0]},
    ]


class TestExecute:
    def test_composer_code_runs(self, monkeypatch):
        sent = {}

        def request(self, method, path, body=None, **_):
            sent.update(path=path, body=body, key=self.credential.value)
            return {"counts": {"00": 512, "11": 512}, "status": "done"}

        monkeypatch.setattr(hq.HarmoniQClient, "_request", request)
        hq.configure(api_key="qk_test_x", log_level=hq.LogLevel.SILENT)

        circuit = hq.Circuit(qubits=2, bits=2)
        circuit.h(0)
        circuit.p(0, math.pi / 2)
        circuit.u(1, theta=0.1, phi=0.2, lam=0.3)
        circuit.id(1)
        circuit.cx(0, 1)
        circuit.measure(0, 0)
        circuit.measure(1, 1)
        result = hq.execute.circuit(circuit, shots=1024, computer="Hopper", seed=7)

        assert result.counts.total == 1024
        assert sent["path"] == "/api-keys/backends"
        assert sent["key"] == "qk_test_x"
        assert sent["body"]["servicio"] == "Hopper"
        assert (sent["body"]["shots"], sent["body"]["seed"]) == (1024, 7)

    def test_needs_a_credential(self, monkeypatch):
        monkeypatch.setattr(hq.execute, "_client", None)
        monkeypatch.delenv("HARMONIQ_API_KEY", raising=False)
        with pytest.raises(hq.MissingCredential):
            hq.execute.circuit(hq.QuantumCircuit.bell())


def test_saved_gates_carry_the_ids_the_api_requires():
    body = hq.circuit_create_body(hq.QuantumCircuit(2).cz(0, 1).measure_all(), "x")
    ids = [g[key] for g in body["gates"] for key in ("id", "gate_id")]
    assert len(set(ids)) == len(ids) == 6
