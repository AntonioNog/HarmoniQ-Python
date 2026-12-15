"""Simulador local: vector de estado sin ruido, matriz de densidad con ruido."""
from __future__ import annotations

import math

import numpy as np

from .counts import Counts
from .errors import TooManyQubits, UnsupportedInSimulator
from .gates import GateKind
from .noise import NoiseModel

INV_ROOT2 = 1 / math.sqrt(2)


def gate_matrix(gate) -> np.ndarray | None:
    """Matriz 2x2 de una compuerta de un cúbit."""
    k = gate.kind
    if k is GateKind.I:
        return np.eye(2, dtype=complex)
    if k is GateKind.X:
        return np.array([[0, 1], [1, 0]], dtype=complex)
    if k is GateKind.Y:
        return np.array([[0, -1j], [1j, 0]], dtype=complex)
    if k is GateKind.Z:
        return np.array([[1, 0], [0, -1]], dtype=complex)
    if k is GateKind.H:
        return np.array([[INV_ROOT2, INV_ROOT2], [INV_ROOT2, -INV_ROOT2]], dtype=complex)
    if k is GateKind.S:
        return np.array([[1, 0], [0, 1j]], dtype=complex)
    if k is GateKind.SDG:
        return np.array([[1, 0], [0, -1j]], dtype=complex)
    if k is GateKind.T:
        return np.array([[1, 0], [0, np.exp(1j * math.pi / 4)]], dtype=complex)
    if k is GateKind.TDG:
        return np.array([[1, 0], [0, np.exp(-1j * math.pi / 4)]], dtype=complex)
    if k is GateKind.SX:
        return np.array([[0.5 + 0.5j, 0.5 - 0.5j], [0.5 - 0.5j, 0.5 + 0.5j]], dtype=complex)
    if k is GateKind.SXDG:
        return np.array([[0.5 - 0.5j, 0.5 + 0.5j], [0.5 + 0.5j, 0.5 - 0.5j]], dtype=complex)
    if k is GateKind.RX:
        t = gate.angle
        return np.array([[math.cos(t / 2), -1j * math.sin(t / 2)],
                         [-1j * math.sin(t / 2), math.cos(t / 2)]], dtype=complex)
    if k is GateKind.RY:
        t = gate.angle
        return np.array([[math.cos(t / 2), -math.sin(t / 2)],
                         [math.sin(t / 2), math.cos(t / 2)]], dtype=complex)
    if k is GateKind.RZ:
        t = gate.angle
        return np.array([[np.exp(-1j * t / 2), 0], [0, np.exp(1j * t / 2)]], dtype=complex)
    if k is GateKind.P:
        return np.array([[1, 0], [0, np.exp(1j * gate.angle)]], dtype=complex)
    if k is GateKind.U:
        theta, phi, lam = gate.angles
        c, s = math.cos(theta / 2), math.sin(theta / 2)
        return np.array([[c, -np.exp(1j * lam) * s],
                         [np.exp(1j * phi) * s, np.exp(1j * (phi + lam)) * c]], dtype=complex)
    return None


def label(index: int, width: int) -> str:
    """El índice de un estado base como cadena de bits de ancho fijo."""
    return format(index, "b").zfill(width)


class Statevector:
    """Estado puro. El cúbit 0 es el carácter de más a la izquierda."""

    def __init__(self, amplitudes: np.ndarray, qubit_count: int) -> None:
        self.amplitudes = amplitudes
        self.qubit_count = qubit_count

    @property
    def probabilities(self) -> np.ndarray:
        """Probabilidad de cada estado base, en el orden del índice."""
        return np.abs(self.amplitudes) ** 2

    def amplitude(self, basis_state: str) -> complex | None:
        """Amplitud compleja de un estado base; None si la cadena no mide lo que el circuito."""
        if len(basis_state) != self.qubit_count:
            return None
        return complex(self.amplitudes[int(basis_state, 2)])

    def probability(self, basis_state: str) -> float:
        """Probabilidad de leer exactamente esa cadena de bits."""
        amp = self.amplitude(basis_state)
        return float(abs(amp) ** 2) if amp is not None else 0.0

    def probability_of_one(self, qubit: int) -> float:
        """Probabilidad de que ese cúbit salga 1, sin importar los demás."""
        mask = 1 << (self.qubit_count - 1 - qubit)
        idx = np.arange(len(self.amplitudes))
        return float(np.sum(self.probabilities[(idx & mask) != 0]))

    def bloch(self, qubit: int) -> tuple[float, float, float]:
        """Vector de Bloch; su longitud menor que 1 señala entrelazamiento."""
        mask = 1 << (self.qubit_count - 1 - qubit)
        idx = np.arange(len(self.amplitudes))
        low = idx[(idx & mask) == 0]
        high = low | mask
        a0, a1 = self.amplitudes[low], self.amplitudes[high]
        rho01 = np.sum(a0 * np.conj(a1))
        z = float(np.sum(np.abs(a0) ** 2) - np.sum(np.abs(a1) ** 2))
        return (float(2 * rho01.real), float(-2 * rho01.imag), z)

    @property
    def norm(self) -> float:
        """Suma de todas las probabilidades: vale 1 salvo error numérico."""
        return float(np.sum(self.probabilities))

    def significant_amplitudes(self, threshold: float = 1e-9) -> dict[str, complex]:
        """Solo las amplitudes con peso por encima del umbral: lo que de verdad se ve."""
        return {label(i, self.qubit_count): complex(a)
                for i, a in enumerate(self.amplitudes)
                if abs(a) ** 2 > threshold}

    def __str__(self) -> str:
        items = sorted(self.significant_amplitudes(1e-10).items())
        if not items:
            return "(estado vacío)"
        return "\n".join(f"|{k}⟩  {v.real:.4f}{v.imag:+.4f}i" for k, v in items)


class DensityMatrix:
    """Estado posiblemente mezclado."""

    def __init__(self, elements: np.ndarray, qubit_count: int) -> None:
        self.elements = elements
        self.qubit_count = qubit_count

    @property
    def dimension(self) -> int:
        """Lado de la matriz: 2 elevado al número de cúbits."""
        return 1 << self.qubit_count

    @property
    def probabilities(self) -> np.ndarray:
        """La diagonal: la probabilidad de cada estado base."""
        return np.real(np.diag(self.elements))

    def probability(self, basis_state: str) -> float:
        """Probabilidad de leer esa cadena de bits."""
        if len(basis_state) != self.qubit_count:
            return 0.0
        index = int(basis_state, 2)
        return float(np.real(self.elements[index, index]))

    @property
    def trace(self) -> float:
        """Traza de la matriz: vale 1 si el estado está bien normalizado."""
        return float(np.real(np.trace(self.elements)))

    @property
    def purity(self) -> float:
        """tr(rho^2): 1 en un estado puro, menos con ruido."""
        return float(np.sum(np.abs(self.elements) ** 2))

    def is_pure(self, tolerance: float = 1e-9) -> bool:
        """Cierto si no hay mezcla: la pureza vale 1 dentro de la tolerancia."""
        return abs(self.purity - 1) < tolerance

    def probability_of_one(self, qubit: int) -> float:
        """Probabilidad de que ese cúbit salga 1, sin importar los demás."""
        mask = 1 << (self.qubit_count - 1 - qubit)
        idx = np.arange(self.dimension)
        return float(np.sum(self.probabilities[(idx & mask) != 0]))

    def bloch(self, qubit: int) -> tuple[float, float, float]:
        """Vector de Bloch del cúbit; se acorta con el ruido y con el entrelazamiento."""
        mask = 1 << (self.qubit_count - 1 - qubit)
        idx = np.arange(self.dimension)
        low = idx[(idx & mask) == 0]
        high = low | mask
        r00 = float(np.real(np.sum(self.elements[low, low])))
        r11 = float(np.real(np.sum(self.elements[high, high])))
        r01 = np.sum(self.elements[low, high])
        return (float(2 * r01.real), float(-2 * r01.imag), r00 - r11)

    def __str__(self) -> str:
        head = f"pureza {self.purity:.4f} · traza {self.trace:.4f}"
        rows = [f"|{label(i, self.qubit_count)}⟩  {p:.4f}"
                for i, p in enumerate(self.probabilities) if p > 1e-9]
        return "\n".join([head] + rows)


class LocalSimulator:
    """Simulador en el dispositivo: sin red, sin credenciales y sin costo.

    Sin ruido evoluciona un vector de estado (hasta 22 cúbits). Con ruido
    evoluciona una matriz de densidad, exacta pero limitada a 10 cúbits.
    """

    MAX_QUBITS = 22
    MAX_NOISY_QUBITS = 10

    def __init__(self, seed: int | None = None) -> None:
        self.seed = seed

    # --- Estado -------------------------------------------------------------

    def statevector(self, circuit) -> Statevector:
        """Evoluciona el circuito sin ruido y devuelve el estado puro."""
        self._check(circuit, self.MAX_QUBITS)
        return Statevector(self._evolve_state(circuit), circuit.qubit_count)

    def density_matrix(self, circuit, noise: NoiseModel) -> DensityMatrix:
        """Evoluciona con ruido: exacto, pero la memoria crece al cuadrado."""
        self._check(circuit, self.MAX_NOISY_QUBITS)
        return DensityMatrix(self._evolve_density(circuit, noise), circuit.qubit_count)

    def _check(self, circuit, limit: int) -> None:
        circuit.validate()
        if circuit.qubit_count > limit:
            raise TooManyQubits(circuit.qubit_count, limit)

    # --- Vector de estado ------------------------------------------------------

    @staticmethod
    def _pairs(n: int, target: int, controls=()) -> tuple[np.ndarray, np.ndarray]:
        mask = 1 << (n - 1 - target)
        idx = np.arange(1 << n)
        low = idx[(idx & mask) == 0]
        if controls:
            cmask = 0
            for c in controls:
                cmask |= 1 << (n - 1 - c)
            low = low[(low & cmask) == cmask]
        return low, low | mask

    def _apply_state(self, state, m, n, target, controls=()) -> None:
        low, high = self._pairs(n, target, controls)
        a, b = state[low].copy(), state[high].copy()
        state[low] = m[0, 0] * a + m[0, 1] * b
        state[high] = m[1, 0] * a + m[1, 1] * b

    def _evolve_state(self, circuit) -> np.ndarray:
        n = circuit.qubit_count
        state = np.zeros(1 << n, dtype=complex)
        state[0] = 1
        X = np.array([[0, 1], [1, 0]], dtype=complex)
        H = np.array([[INV_ROOT2, INV_ROOT2], [INV_ROOT2, -INV_ROOT2]], dtype=complex)

        for placed in circuit.placed_gates:
            gate = placed.gate
            k = gate.kind
            if k in (GateKind.BARRIER, GateKind.PHASE_DISK, GateKind.Q,
                     GateKind.MEASURE, GateKind.CONTROL, GateKind.CONDITIONAL):
                continue
            if k is GateKind.RESET:
                self._reset_state(state, n, gate.targets[0])
            elif k is GateKind.SWAP:
                self._swap_state(state, n, gate.targets[0], gate.targets[1])
            elif k is GateKind.RZZ:
                self._rzz_state(state, n, gate.targets[0], gate.targets[1], gate.angle)
            elif k is GateKind.RXX:
                a, b = gate.targets
                self._apply_state(state, H, n, a)
                self._apply_state(state, H, n, b)
                self._rzz_state(state, n, a, b, gate.angle)
                self._apply_state(state, H, n, a)
                self._apply_state(state, H, n, b)
            elif k in (GateKind.CX, GateKind.CCX):
                self._apply_state(state, X, n, gate.targets[0], gate.controls)
            else:
                m = gate_matrix(gate)
                if m is None:
                    raise UnsupportedInSimulator(k)
                self._apply_state(state, m, n, gate.targets[0], gate.controls)
        return state

    def _swap_state(self, state, n, a, b) -> None:
        ma, mb = 1 << (n - 1 - a), 1 << (n - 1 - b)
        idx = np.arange(len(state))
        sel = idx[((idx & ma) != 0) & ((idx & mb) == 0)]
        partner = (sel & ~ma) | mb
        state[sel], state[partner] = state[partner].copy(), state[sel].copy()

    def _rzz_state(self, state, n, a, b, theta) -> None:
        ma, mb = 1 << (n - 1 - a), 1 << (n - 1 - b)
        idx = np.arange(len(state))
        sign_a = np.where((idx & ma) != 0, -1.0, 1.0)
        sign_b = np.where((idx & mb) != 0, -1.0, 1.0)
        state *= np.exp(-1j * theta / 2 * sign_a * sign_b)

    def _reset_state(self, state, n, qubit) -> None:
        mask = 1 << (n - 1 - qubit)
        idx = np.arange(len(state))
        low = idx[(idx & mask) == 0]
        p0 = float(np.sum(np.abs(state[low]) ** 2))
        if p0 < 1e-12:
            X = np.array([[0, 1], [1, 0]], dtype=complex)
            self._apply_state(state, X, n, qubit)
            return
        state[idx[(idx & mask) != 0]] = 0
        state /= math.sqrt(p0)

    # --- Matriz de densidad ------------------------------------------------------

    def _apply_density(self, rho, m, n, target, controls=()) -> None:
        low, high = self._pairs(n, target, controls)
        rl, rh = rho[low, :].copy(), rho[high, :].copy()
        rho[low, :] = m[0, 0] * rl + m[0, 1] * rh
        rho[high, :] = m[1, 0] * rl + m[1, 1] * rh
        cl, ch = rho[:, low].copy(), rho[:, high].copy()
        rho[:, low] = cl * np.conj(m[0, 0]) + ch * np.conj(m[0, 1])
        rho[:, high] = cl * np.conj(m[1, 0]) + ch * np.conj(m[1, 1])

    @staticmethod
    def _blocks(rho, n, qubit):
        mask = 1 << (n - 1 - qubit)
        idx = np.arange(rho.shape[0])
        low = idx[(idx & mask) == 0]
        high = low | mask
        return low, high

    def _transform_blocks(self, rho, n, qubit, fn) -> None:
        """Aplica un canal de un cúbit en una sola pasada sobre sus bloques."""
        low, high = self._blocks(rho, n, qubit)
        a00 = rho[np.ix_(low, low)].copy()
        a01 = rho[np.ix_(low, high)].copy()
        a10 = rho[np.ix_(high, low)].copy()
        a11 = rho[np.ix_(high, high)].copy()
        n00, n01, n10, n11 = fn(a00, a01, a10, a11)
        rho[np.ix_(low, low)] = n00
        rho[np.ix_(low, high)] = n01
        rho[np.ix_(high, low)] = n10
        rho[np.ix_(high, high)] = n11

    def _depolarizing(self, rho, n, qubit, p) -> None:
        if p <= 0:
            return
        keep, exchange, coherence = 1 - 2 * p / 3, 2 * p / 3, 1 - 4 * p / 3
        self._transform_blocks(rho, n, qubit, lambda a00, a01, a10, a11: (
            a00 * keep + a11 * exchange, a01 * coherence,
            a10 * coherence, a11 * keep + a00 * exchange))

    def _dephasing(self, rho, n, qubit, p) -> None:
        if p <= 0:
            return
        factor = 1 - 2 * p
        self._transform_blocks(rho, n, qubit, lambda a00, a01, a10, a11: (
            a00, a01 * factor, a10 * factor, a11))

    def _amplitude_damping(self, rho, n, qubit, gamma) -> None:
        if gamma <= 0:
            return
        keep = math.sqrt(1 - gamma)
        self._transform_blocks(rho, n, qubit, lambda a00, a01, a10, a11: (
            a00 + a11 * gamma, a01 * keep, a10 * keep, a11 * (1 - gamma)))

    def _reset_density(self, rho, n, qubit) -> None:
        self._transform_blocks(rho, n, qubit, lambda a00, a01, a10, a11: (
            a00 + a11, np.zeros_like(a01), np.zeros_like(a10), np.zeros_like(a11)))

    def _apply_noise(self, rho, n, noise, qubits, multi) -> None:
        depolarizing = noise.depolarizing_two if multi else noise.depolarizing_single
        for qubit in qubits:
            self._depolarizing(rho, n, qubit, depolarizing)
            self._dephasing(rho, n, qubit, noise.dephasing)
            self._amplitude_damping(rho, n, qubit, noise.amplitude_damping)

    def _evolve_density(self, circuit, noise: NoiseModel) -> np.ndarray:
        n = circuit.qubit_count
        dim = 1 << n
        rho = np.zeros((dim, dim), dtype=complex)
        rho[0, 0] = 1
        X = np.array([[0, 1], [1, 0]], dtype=complex)
        H = np.array([[INV_ROOT2, INV_ROOT2], [INV_ROOT2, -INV_ROOT2]], dtype=complex)

        for placed in circuit.placed_gates:
            gate = placed.gate
            k = gate.kind
            if k in (GateKind.BARRIER, GateKind.PHASE_DISK, GateKind.Q,
                     GateKind.MEASURE, GateKind.CONTROL, GateKind.CONDITIONAL):
                continue
            if k is GateKind.RESET:
                self._reset_density(rho, n, gate.targets[0])
                continue
            if k is GateKind.SWAP:
                self._swap_density(rho, n, gate.targets[0], gate.targets[1])
            elif k is GateKind.RZZ:
                self._rzz_density(rho, n, gate.targets[0], gate.targets[1], gate.angle)
            elif k is GateKind.RXX:
                a, b = gate.targets
                self._apply_density(rho, H, n, a)
                self._apply_density(rho, H, n, b)
                self._rzz_density(rho, n, a, b, gate.angle)
                self._apply_density(rho, H, n, a)
                self._apply_density(rho, H, n, b)
            elif k in (GateKind.CX, GateKind.CCX):
                self._apply_density(rho, X, n, gate.targets[0], gate.controls)
            else:
                m = gate_matrix(gate)
                if m is None:
                    raise UnsupportedInSimulator(k)
                self._apply_density(rho, m, n, gate.targets[0], gate.controls)

            touched = list(gate.qubits)
            if touched:
                self._apply_noise(rho, n, noise, touched, len(touched) >= 2)
        return rho

    def _swap_density(self, rho, n, a, b) -> None:
        ma, mb = 1 << (n - 1 - a), 1 << (n - 1 - b)
        idx = np.arange(rho.shape[0])
        has_a, has_b = (idx & ma) != 0, (idx & mb) != 0
        perm = idx.copy()
        only_a, only_b = has_a & ~has_b, has_b & ~has_a
        perm[only_a] = (idx[only_a] & ~ma) | mb
        perm[only_b] = (idx[only_b] & ~mb) | ma
        rho[:] = rho[np.ix_(perm, perm)]

    def _rzz_density(self, rho, n, a, b, theta) -> None:
        ma, mb = 1 << (n - 1 - a), 1 << (n - 1 - b)
        idx = np.arange(rho.shape[0])
        sign_a = np.where((idx & ma) != 0, -1.0, 1.0)
        sign_b = np.where((idx & mb) != 0, -1.0, 1.0)
        phases = np.exp(-1j * theta / 2 * sign_a * sign_b)
        rho *= np.outer(phases, np.conj(phases))

    # --- Muestreo ------------------------------------------------------------------

    def sample(self, probabilities, circuit, shots: int,
               readout_error: float = 0.0) -> Counts:
        """Sortea los disparos a partir de las probabilidades, con error de lectura opcional."""
        qubit_for_bit: dict[int, int] = {}
        for measurement in circuit.measurements:
            for qubit, bit in zip(measurement.qubits, measurement.classical_bits):
                qubit_for_bit[bit] = qubit
        bits = sorted(qubit_for_bit)
        if not bits or shots <= 0:
            return Counts({})

        probabilities = np.clip(np.asarray(probabilities, dtype=float), 0, None)
        total = probabilities.sum()
        if total <= 0:
            return Counts({})
        probabilities = probabilities / total

        rng = np.random.default_rng(self.seed)
        picks = rng.choice(len(probabilities), size=shots, p=probabilities)
        n = circuit.qubit_count

        values = np.empty((shots, len(bits)), dtype=np.uint8)
        for column, bit in enumerate(bits):
            mask = 1 << (n - 1 - qubit_for_bit[bit])
            values[:, column] = ((picks & mask) != 0).astype(np.uint8)
        if readout_error > 0:
            flips = rng.random(values.shape) < readout_error
            values ^= flips.astype(np.uint8)

        counts: dict[str, int] = {}
        for row in values:
            key = "".join("1" if v else "0" for v in row)
            counts[key] = counts.get(key, 0) + 1
        return Counts(counts)

    # --- Ejecución -----------------------------------------------------------------

    def run(self, circuit, shots: int = 1024, service: str | None = None,
            options=None):
        """Ejecuta el circuito en el dispositivo y devuelve conteos.

        Misma firma que el cliente remoto, así que el mismo código sirve para
        probar en local y para correr en la plataforma.
        """
        import copy
        import time as _time

        from .results import RunOptions, RunResult

        options = options or RunOptions(shots=shots, service=service)
        noise = options.resolved_noise()
        started = _time.monotonic()

        prepared = circuit
        if options.auto_measure and not circuit.has_measurements:
            prepared = copy.deepcopy(circuit)
            prepared.measure_all()

        if noise.affects_evolution:
            self._check(prepared, self.MAX_NOISY_QUBITS)
            rho = self._evolve_density(prepared, noise)
            self._rotate_density(rho, prepared, options.basis)
            probabilities = np.real(np.diag(rho))
            purity = float(np.sum(np.abs(rho) ** 2))
            method = "density-matrix"
        else:
            self._check(prepared, self.MAX_QUBITS)
            state = self._evolve_state(prepared)
            self._rotate_state(state, prepared, options.basis)
            probabilities = np.abs(state) ** 2
            purity = None
            method = "statevector"

        counts = self.sample(probabilities, prepared, options.shots, noise.readout_error)
        single, multi = prepared.gate_counts
        stats = {"simulator": "local", "method": method, "exact": True}
        if not noise.is_ideal:
            stats["noise"] = str(noise)
        if purity is not None:
            stats["purity"] = purity

        return RunResult(
            counts=counts, status="completed", job_id=None,
            measurement_basis=options.basis,
            system_info={"numQubits": prepared.qubit_count,
                         "numClassicalBits": prepared.clbit_count,
                         "gatesApplied": len(prepared.placed_gates),
                         "singleQubitGates": single, "twoQubitGates": multi},
            hardware_stats=stats,
            elapsed=_time.monotonic() - started)

    def _measured_qubits(self, circuit):
        return sorted({q for m in circuit.measurements for q in m.qubits})

    def _rotate_state(self, state, circuit, basis: str) -> None:
        """Medir en otra base equivale a rotar antes de muestrear."""
        if basis == "Z":
            return
        n = circuit.qubit_count
        H = np.array([[INV_ROOT2, INV_ROOT2], [INV_ROOT2, -INV_ROOT2]], dtype=complex)
        SDG = np.array([[1, 0], [0, -1j]], dtype=complex)
        for qubit in self._measured_qubits(circuit):
            if basis == "Y":
                self._apply_state(state, SDG, n, qubit)
            self._apply_state(state, H, n, qubit)

    def _rotate_density(self, rho, circuit, basis: str) -> None:
        if basis == "Z":
            return
        n = circuit.qubit_count
        H = np.array([[INV_ROOT2, INV_ROOT2], [INV_ROOT2, -INV_ROOT2]], dtype=complex)
        SDG = np.array([[1, 0], [0, -1j]], dtype=complex)
        for qubit in self._measured_qubits(circuit):
            if basis == "Y":
                self._apply_density(rho, SDG, n, qubit)
            self._apply_density(rho, H, n, qubit)
