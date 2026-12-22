"""El circuito cuántico: el centro del lenguaje."""
from __future__ import annotations

import math

from .errors import (EmptyCircuit, RepeatedQubit, WrongAngleCount,
                     WrongTargetCount)
from .gates import Gate, GateKind, PlacedGate, QubitMeasurement


class QuantumCircuit:
    """Un circuito cuántico.

    La forma más corta de escribir uno:

    >>> c = QuantumCircuit(2)
    >>> c.h(0).cx(0, 1).measure_all()      # doctest: +ELLIPSIS
    <harmoniq.circuit.QuantumCircuit ...>
    """

    def __init__(self, qubits: int, clbits: int | None = None,
                 name: str | None = None) -> None:
        if qubits <= 0:
            raise EmptyCircuit()
        self.qubit_count = qubits
        self.clbit_count = qubits if clbits is None else clbits
        self.name = name
        self.placed_gates: list[PlacedGate] = []
        self.measurements: list[QubitMeasurement] = []
        self._next_column = [0] * qubits

    # --- Propiedades derivadas ---------------------------------------------

    @property
    def gates(self) -> list[Gate]:
        """Las compuertas en el orden en que se aplicaron, sin su posición en la rejilla."""
        return [p.gate for p in self.placed_gates]

    @property
    def depth(self) -> int:
        """Profundidad: columnas que ocupa el circuito, no cuántas compuertas tiene."""
        return max(self._next_column) if self._next_column else 0

    @property
    def has_measurements(self) -> bool:
        """Cierto si el circuito mide algo. Si no, `run` medirá todos los cúbits por ti."""
        return bool(self.measurements)

    @property
    def gate_counts(self) -> tuple[int, int]:
        """Cuántas compuertas de un cúbit y de varios, sin contar las estructurales."""
        single = multi = 0
        for placed in self.placed_gates:
            if placed.gate.kind.is_structural:
                continue
            if len(placed.gate.qubits) <= 1:
                single += 1
            else:
                multi += 1
        return single, multi

    # --- Aplicación ---------------------------------------------------------

    def apply(self, gate: Gate) -> "QuantumCircuit":
        """Aplica una compuerta ya construida. Toda la API pasa por aquí."""
        for qubit in gate.qubits:
            if not 0 <= qubit < self.qubit_count:
                raise IndexError(f"Cúbit {qubit} fuera de rango (0..{self.qubit_count - 1})")
        involved = list(gate.qubits) or list(range(self.qubit_count))
        column = max(self._next_column[q] for q in involved)
        for qubit in involved:
            self._next_column[qubit] = column + 1
        self.placed_gates.append(PlacedGate(gate=gate, column=column, row=min(involved)))
        return self

    def _apply(self, kind: GateKind, targets, controls=(), angles=()) -> "QuantumCircuit":
        return self.apply(Gate(kind, tuple(targets), tuple(controls), tuple(angles)))

    # --- Un cúbit ------------------------------------------------------------

    def i(self, q: int):
        """Identidad: no cambia el estado. Sirve para reservar un lugar en la rejilla."""
        return self._apply(GateKind.I, [q])
    def x(self, q: int):
        """Intercambia |0> y |1>: la NOT cuántica."""
        return self._apply(GateKind.X, [q])
    def y(self, q: int):
        """Media vuelta alrededor de Y: invierte el cúbit y le suma una fase de i."""
        return self._apply(GateKind.Y, [q])
    def z(self, q: int):
        """Cambia el signo de |1> y deja |0> intacto."""
        return self._apply(GateKind.Z, [q])
    def h(self, q: int):
        """Hadamard: abre la superposición pareja entre |0> y |1>."""
        return self._apply(GateKind.H, [q])
    def s(self, q: int):
        """Cuarto de vuelta de fase: multiplica |1> por i."""
        return self._apply(GateKind.S, [q])
    def sdg(self, q: int):
        """La inversa de `s`: multiplica |1> por -i."""
        return self._apply(GateKind.SDG, [q])
    def t(self, q: int):
        """Octavo de vuelta de fase: multiplica |1> por exp(i pi/4)."""
        return self._apply(GateKind.T, [q])
    def tdg(self, q: int):
        """La inversa de `t`."""
        return self._apply(GateKind.TDG, [q])
    def sx(self, q: int):
        """Raíz cuadrada de `x`: aplicarla dos veces equivale a una `x`."""
        return self._apply(GateKind.SX, [q])
    def sxdg(self, q: int):
        """La inversa de `sx`."""
        return self._apply(GateKind.SXDG, [q])

    def rx(self, q: int, theta: float):
        """Gira theta radianes alrededor del eje X."""
        return self._apply(GateKind.RX, [q], angles=[theta])
    def ry(self, q: int, theta: float):
        """Gira theta radianes alrededor del eje Y: mueve probabilidad sin fases complejas."""
        return self._apply(GateKind.RY, [q], angles=[theta])
    def rz(self, q: int, theta: float):
        """Gira theta radianes alrededor del eje Z: solo cambia la fase."""
        return self._apply(GateKind.RZ, [q], angles=[theta])
    def phase(self, q: int, lam: float):
        """Suma la fase lam a |1> y deja |0> intacto."""
        return self._apply(GateKind.P, [q], angles=[lam])

    id = i
    p = phase

    def u(self, q: int, theta: float, phi: float, lam: float):
        """La compuerta general de un cúbit: cualquier rotación, en tres ángulos."""
        return self._apply(GateKind.U, [q], angles=[theta, phi, lam])

    def h_all(self) -> "QuantumCircuit":
        """Superposición uniforme en una línea."""
        for q in range(self.qubit_count):
            self.h(q)
        return self

    # --- Varios cúbits --------------------------------------------------------

    def cx(self, control: int, target: int):
        """NOT controlada: invierte `target` solo si `control` vale 1."""
        return self._apply(GateKind.CX, [target], controls=[control])

    def cz(self, control: int, target: int):
        """Cambia el signo solo cuando los dos cúbits valen 1."""
        return self._apply(GateKind.Z, [target], controls=[control])

    def swap(self, a: int, b: int):
        """Intercambia el estado de dos cúbits."""
        return self._apply(GateKind.SWAP, [a, b])

    def rxx(self, a: int, b: int, theta: float):
        """Rotación conjunta XX: la interacción nativa entre dos iones atrapados."""
        return self._apply(GateKind.RXX, [a, b], angles=[theta])

    def rzz(self, a: int, b: int, theta: float):
        """Rotación conjunta ZZ: acumula fase según la paridad de los dos cúbits."""
        return self._apply(GateKind.RZZ, [a, b], angles=[theta])

    def ccx(self, c1: int, c2: int, target: int):
        """Toffoli: invierte `target` solo si los dos controles valen 1."""
        return self._apply(GateKind.CCX, [target], controls=[c1, c2])

    def cphase(self, control: int, target: int, lam: float):
        """Aplica la fase lam solo cuando los dos cúbits valen 1."""
        return self._apply(GateKind.P, [target], controls=[control], angles=[lam])

    cp = cphase

    def cy(self, control: int, target: int):
        """Aplica `y` a `target` solo si `control` vale 1."""
        return self._apply(GateKind.Y, [target], controls=[control])

    def ch(self, control: int, target: int):
        """Pone `target` en superposición solo si `control` vale 1."""
        return self._apply(GateKind.H, [target], controls=[control])

    def csx(self, control: int, target: int):
        """Media inversión controlada: dos seguidas equivalen a una `cx`."""
        return self._apply(GateKind.SX, [target], controls=[control])

    def crx(self, control: int, target: int, theta: float):
        """Gira `target` alrededor de X solo si `control` vale 1."""
        return self._apply(GateKind.RX, [target], controls=[control], angles=[theta])

    def cry(self, control: int, target: int, theta: float):
        """Gira `target` alrededor de Y solo si `control` vale 1."""
        return self._apply(GateKind.RY, [target], controls=[control], angles=[theta])

    def crz(self, control: int, target: int, theta: float):
        """Gira `target` alrededor de Z solo si `control` vale 1."""
        return self._apply(GateKind.RZ, [target], controls=[control], angles=[theta])

    def ccz(self, c1: int, c2: int, target: int):
        """Cambia el signo solo cuando los tres cúbits valen 1."""
        return self._apply(GateKind.Z, [target], controls=[c1, c2])

    def cswap(self, control: int, a: int, b: int):
        """Fredkin: intercambia `a` y `b` solo si `control` vale 1."""
        return self._apply(GateKind.SWAP, [a, b], controls=[control])

    def ryy(self, a: int, b: int, theta: float):
        """Rotación conjunta YY: con `rxx` y `rzz` arma la interacción de Heisenberg."""
        return self._apply(GateKind.RYY, [a, b], angles=[theta])

    def rzx(self, a: int, b: int, theta: float):
        """Gira `b` alrededor de X en un sentido u otro según el valor de `a`."""
        return self._apply(GateKind.RZX, [a, b], angles=[theta])

    def iswap(self, a: int, b: int):
        """Intercambia dos cúbits y suma una fase i cuando son distintos."""
        return self._apply(GateKind.ISWAP, [a, b])

    def ecr(self, a: int, b: int):
        """Resonancia cruzada con eco: una `cx` salvo giros de un cúbit."""
        return self._apply(GateKind.ECR, [a, b])

    def rccx(self, c1: int, c2: int, target: int):
        """Toffoli con fases relativas: usa menos compuertas de dos cúbits."""
        return self._apply(GateKind.RCCX, [target], controls=[c1, c2])

    def rc3x(self, c1: int, c2: int, c3: int, target: int):
        """La versión de `rccx` con tres controles."""
        return self._apply(GateKind.RC3X, [target], controls=[c1, c2, c3])

    def controlled(self, kind: GateKind, controls, target: int, angles=()):
        """Versión controlada de cualquier compuerta: de aquí salen `cx`, `ccx` y `cphase`."""
        return self._apply(kind, [target], controls=controls, angles=angles)

    # --- Estructura y medición ------------------------------------------------

    def barrier(self):
        """Separador: no cambia el estado, impide reordenar y se dibuja en el diagrama."""
        return self._apply(GateKind.BARRIER, [])

    def reset(self, q: int):
        """Devuelve el cúbit a |0> a media ejecución."""
        return self._apply(GateKind.RESET, [q])

    def measure(self, qubit: int, into: int) -> "QuantumCircuit":
        """Mide un cúbit hacia un bit clásico concreto."""
        if not 0 <= qubit < self.qubit_count:
            raise IndexError(f"Cúbit {qubit} fuera de rango")
        if into < 0:
            raise IndexError("El bit clásico no puede ser negativo")
        self.measurements.append(QubitMeasurement((qubit,), (into,)))
        self.clbit_count = max(self.clbit_count, into + 1)
        return self

    def measure_all(self) -> "QuantumCircuit":
        """Mide todos los cúbits en el bit clásico del mismo índice."""
        indices = tuple(range(self.qubit_count))
        self.measurements.append(QubitMeasurement(indices, indices))
        self.clbit_count = max(self.clbit_count, self.qubit_count)
        return self

    # --- Composición ----------------------------------------------------------

    def append(self, other: "QuantumCircuit", on: list[int] | None = None) -> "QuantumCircuit":
        """Añade otro circuito al final, opcionalmente remapeando sus cúbits."""
        mapping = on if on is not None else list(range(other.qubit_count))
        if len(mapping) < other.qubit_count:
            raise IndexError(f"El mapeo necesita {other.qubit_count} cúbits")
        for placed in other.placed_gates:
            g = placed.gate
            self.apply(Gate(g.kind,
                            tuple(mapping[t] for t in g.targets),
                            tuple(mapping[c] for c in g.controls),
                            g.angles))
        for m in other.measurements:
            self.measurements.append(
                QubitMeasurement(tuple(mapping[q] for q in m.qubits), m.classical_bits)
            )
            self.clbit_count = max(self.clbit_count, max(m.classical_bits) + 1)
        return self

    def validate(self) -> None:
        """Revisa el circuito antes de enviarlo a ejecutar."""
        if self.qubit_count <= 0:
            raise EmptyCircuit()
        for placed in self.placed_gates:
            g = placed.gate
            expected = g.kind.target_count
            if expected is not None and len(g.targets) != expected:
                raise WrongTargetCount(g.kind, expected, len(g.targets))
            if g.kind.angle_count != len(g.angles):
                raise WrongAngleCount(g.kind, g.kind.angle_count, len(g.angles))
            if len(set(g.qubits)) != len(g.qubits):
                raise RepeatedQubit(g.kind)

    # --- Restauración ----------------------------------------------------------

    @classmethod
    def restoring(cls, qubits: int, clbits: int, placed_gates: list[PlacedGate],
                  measurements: list[QubitMeasurement] | None = None,
                  name: str | None = None) -> "QuantumCircuit":
        """Reconstruye conservando la posición de cada compuerta en la rejilla."""
        circuit = cls(qubits, clbits, name)
        circuit.placed_gates = list(placed_gates)
        circuit.measurements = list(measurements or [])
        for placed in circuit.placed_gates:
            involved = list(placed.gate.qubits) or list(range(qubits))
            for qubit in involved:
                if 0 <= qubit < qubits:
                    circuit._next_column[qubit] = max(
                        circuit._next_column[qubit], placed.column + 1
                    )
        for m in circuit.measurements:
            circuit.clbit_count = max(circuit.clbit_count, max(m.classical_bits) + 1)
        return circuit

    # --- Circuitos listos --------------------------------------------------------

    @classmethod
    def bell(cls) -> "QuantumCircuit":
        """Par de Bell: 50% 00, 50% 11."""
        return cls(2, name="Bell").h(0).cx(0, 1).measure_all()

    @classmethod
    def ghz(cls, qubits: int) -> "QuantumCircuit":
        """Estado GHZ: todos los cúbits salen en 0, o todos en 1, nunca mezclados."""
        if qubits < 2:
            raise ValueError("GHZ necesita al menos 2 cúbits")
        c = cls(qubits, name=f"GHZ-{qubits}").h(0)
        for q in range(1, qubits):
            c.cx(q - 1, q)
        return c.measure_all()

    @classmethod
    def uniform(cls, qubits: int) -> "QuantumCircuit":
        """Superposición pareja: los 2^n estados base con la misma probabilidad."""
        return cls(qubits, name=f"Uniforme-{qubits}").h_all().measure_all()

    @classmethod
    def qft(cls, qubits: int, swaps: bool = True) -> "QuantumCircuit":
        """Transformada cuántica de Fourier; `swaps` deja el resultado en orden natural."""
        c = cls(qubits, name=f"QFT-{qubits}")
        for j in range(qubits):
            c.h(j)
            for k in range(j + 1, qubits):
                c.cphase(k, j, math.pi / (2 ** (k - j)))
        if swaps:
            for j in range(qubits // 2):
                c.swap(j, qubits - 1 - j)
        return c

    @classmethod
    def rotation(cls, theta: float) -> "QuantumCircuit":
        """Un cúbit girado theta en Y: el circuito más chico con probabilidad ajustable."""
        return cls(1, name="RY").ry(0, theta).measure_all()

    # --- Presentación ---------------------------------------------------------

    def diagram(self) -> str:
        """Dibujo ASCII del circuito."""
        columns = max(self.depth, 1)
        cell = 5
        rows = [["─"] * (columns * cell) for _ in range(self.qubit_count)]

        def write(text: str, row: list[str], start: int) -> None:
            chars = text[: cell - 1]
            offset = max((cell - len(chars)) // 2, 0)
            for i, char in enumerate(chars):
                if start + offset + i < len(row):
                    row[start + offset + i] = char

        for placed in self.placed_gates:
            gate = placed.gate
            if gate.kind.is_structural and gate.kind is not GateKind.BARRIER:
                continue
            start = placed.column * cell
            involved = list(gate.qubits) or list(range(self.qubit_count))
            if gate.kind is GateKind.BARRIER:
                for row in involved:
                    rows[row][start + 2] = "┊"
                continue
            for control in gate.controls:
                write("●", rows[control], start)
            symbol = {GateKind.CX: "X", GateKind.CCX: "X", GateKind.SWAP: "x",
                      GateKind.I: "I"}.get(gate.kind, gate.kind.value.upper())
            for target in gate.targets:
                write(symbol, rows[target], start)
            low, high = min(involved), max(involved)
            for row in range(low + 1, high):
                if row not in involved:
                    rows[row][start + 2] = "│"

        width = len(str(self.qubit_count - 1))
        lines = [f"q{str(i).ljust(width)} ├" + "".join(chars) + "┤"
                 for i, chars in enumerate(rows)]
        if self.has_measurements:
            measured = sorted({q for m in self.measurements for q in m.qubits})
            lines.append("meas: " + ",".join(str(q) for q in measured))
        return "\n".join(lines)

    def __repr__(self) -> str:
        return (f"<QuantumCircuit {self.name or 'sin nombre'} "
                f"{self.qubit_count} cúbits, {len(self.placed_gates)} compuertas>")

    def __str__(self) -> str:
        return self.diagram()


class Circuit(QuantumCircuit):
    """El mismo circuito, con los nombres que escribe el compositor de PlanQ.

    >>> circuit = Circuit(qubits=2, bits=2)
    """

    def __init__(self, qubits: int, bits: int | None = None,
                 name: str | None = None) -> None:
        super().__init__(qubits, bits, name)
