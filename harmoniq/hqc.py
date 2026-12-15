"""HQC: el formato nativo de HarmoniQ para circuitos.

Dos serializaciones del mismo modelo, las dos sin pérdida: texto (.hqc) para
leer y editar a mano, JSON (.hqcj) para la web y las APIs. La especificación
completa está en HQC.md.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Any

from .circuit import QuantumCircuit
from .errors import HarmoniQError
from .gates import Gate, GateKind, PlacedGate, QubitMeasurement
from .noise import NoiseModel
from .results import RunOptions

VERSION = 1

# Denominadores que se escriben en notación de pi; cubren lo que aparece en
# circuitos reales, tercios y sextos incluidos.
_PI_DENOMINATORS = (1, 2, 3, 4, 6, 8, 12, 16)

_RUN_KEYS = ("shots", "basis", "method", "priority", "service", "seed", "workspace")
_NOISE_KEYS = ("depolarizing1", "depolarizing2", "dephasing", "damping", "readout")


class HqcError(HarmoniQError):
    """Archivo HQC mal formado, con línea y columna de lo que falló."""

    def __init__(self, message: str, line: int = 0, column: int = 0) -> None:
        location = f" (línea {line}, columna {column})" if line else ""
        super().__init__(f"{message}{location}")
        self.line = line
        self.column = column

    @property
    def hint(self) -> str:
        """Qué revisar para corregir el archivo."""
        return "revisa esa posición del archivo contra la especificación de HQC"


@dataclass
class HqcDocument:
    """Lo que trae un archivo HQC: el circuito y, si venían, sus acompañantes."""

    circuit: QuantumCircuit
    run: RunOptions | None = None
    noise: NoiseModel | None = None
    meta: dict[str, str] = field(default_factory=dict)


# --- Ángulos ----------------------------------------------------------------


def format_angle(value: float) -> str:
    """Texto del ángulo que vuelve al mismo doble, exacto.

    Usa notación de pi solo cuando la reconstrucción coincide bit a bit; si no,
    el decimal más corto que round-trippea.
    """
    if value == 0:
        return "0"
    if not math.isfinite(value):
        raise HqcError(f"HQC no puede representar el ángulo {value!r}")
    for denominator in _PI_DENOMINATORS:
        scaled = value * denominator / math.pi
        # El umbral se mira antes de redondear: con valores enormes el
        # producto se desborda y redondear infinito revienta.
        if not math.isfinite(scaled) or abs(scaled) > 512.5:
            continue
        numerator = round(scaled)
        if numerator == 0:
            continue
        if _pi_value(numerator, denominator) != value:
            continue
        return _pi_text(numerator, denominator)
    for precision in range(1, 18):
        text = "%.*g" % (precision, value)
        if float(text) == value:
            return text
    return repr(value)


def _pi_value(numerator: int, denominator: int) -> float:
    """La misma expresión que evalúa el lector, para que el round-trip sea exacto."""
    return (numerator * math.pi) / denominator


def _pi_text(numerator: int, denominator: int) -> str:
    head = "pi" if numerator == 1 else ("-pi" if numerator == -1 else f"{numerator}*pi")
    return head if denominator == 1 else f"{head}/{denominator}"


def parse_angle(text: str, line: int = 0, column: int = 0) -> float:
    """Lee un ángulo en decimal o en notación de pi."""
    raw = text.strip()
    if not raw:
        raise HqcError("falta el ángulo", line, column)
    if "pi" in raw:
        return _parse_pi(raw, line, column)
    try:
        return float(raw)
    except ValueError as error:
        raise HqcError(f"ángulo inválido: {raw!r}", line, column) from error


def _parse_pi(raw: str, line: int, column: int) -> float:
    body = raw
    denominator = 1
    if "/" in body:
        body, _, divisor = body.partition("/")
        try:
            denominator = int(divisor)
        except ValueError as error:
            raise HqcError(f"divisor inválido en {raw!r}", line, column) from error
        if denominator == 0:
            raise HqcError(f"divisor cero en {raw!r}", line, column)
    body = body.strip()
    if body in ("pi", "+pi"):
        numerator = 1
    elif body == "-pi":
        numerator = -1
    elif body.endswith("*pi"):
        try:
            numerator = int(body[:-3])
        except ValueError as error:
            raise HqcError(f"factor inválido en {raw!r}", line, column) from error
    else:
        raise HqcError(
            f"ángulo inválido: {raw!r}; se esperaba pi, -pi, k*pi o k*pi/n",
            line, column,
        )
    return _pi_value(numerator, denominator)


# --- Escritura de texto ------------------------------------------------------


def to_hqc(circuit: QuantumCircuit, *, run: RunOptions | None = None,
           noise: NoiseModel | None = None,
           meta: dict[str, str] | None = None) -> str:
    """Serializa el circuito al texto .hqc."""
    lines = [f"harmoniq {VERSION}"]

    head = "circuit"
    if circuit.name:
        head += f' "{_escape(circuit.name)}"'
    head += f" qubits {circuit.qubit_count} clbits {circuit.clbit_count}"
    lines.append(head)

    if meta:
        lines.append("meta " + " ".join(
            f'{key}="{_escape(value)}"' for key, value in sorted(meta.items())
        ))

    lines.append("")

    width = max((len(placed.gate.kind.value) for placed in circuit.placed_gates),
                default=7)
    width = max(width, 7)
    for placed in circuit.placed_gates:
        lines.append(_gate_line(placed, width))

    for measurement in circuit.measurements:
        qubits = " ".join(f"q{qubit}" for qubit in measurement.qubits)
        clbits = " ".join(f"c{bit}" for bit in measurement.classical_bits)
        lines.append(f"{'measure'.ljust(width)} {qubits} -> {clbits}")

    run_line = _run_line(run)
    noise_line = _noise_line(noise)
    if run_line or noise_line:
        lines.append("")
        if run_line:
            lines.append(run_line)
        if noise_line:
            lines.append(noise_line)

    return "\n".join(lines).rstrip("\n") + "\n"


def _gate_line(placed: PlacedGate, width: int) -> str:
    gate = placed.gate
    parts = [gate.kind.value.ljust(width)]
    qubits = ""
    if gate.controls:
        qubits = " ".join(f"q{qubit}" for qubit in gate.controls) + " -> "
    qubits += " ".join(f"q{qubit}" for qubit in gate.targets)
    if qubits:
        parts.append(qubits)
    if len(gate.angles) == 1:
        parts.append(f"angle={format_angle(gate.angles[0])}")
    elif gate.angles:
        parts.append("angles=" + ",".join(format_angle(a) for a in gate.angles))
    parts.append(f"@{placed.column},{placed.row}")
    return " ".join(parts)


def _run_line(run: RunOptions | None) -> str:
    if run is None:
        return ""
    values: list[str] = [f"shots={run.shots}", f"basis={run.basis}",
                         f"method={run.method}", f"priority={run.priority}"]
    if run.service is not None:
        values.append(f'service="{_escape(run.service)}"')
    if run.seed is not None:
        values.append(f"seed={run.seed}")
    if run.workspace_id is not None:
        values.append(f'workspace="{_escape(run.workspace_id)}"')
    return "run " + " ".join(values)


def _noise_line(noise: NoiseModel | None) -> str:
    if noise is None or noise.is_ideal:
        return ""
    pairs = (
        ("depolarizing1", noise.depolarizing_single),
        ("depolarizing2", noise.depolarizing_two),
        ("dephasing", noise.dephasing),
        ("damping", noise.amplitude_damping),
        ("readout", noise.readout_error),
    )
    return "noise " + " ".join(
        f"{key}={format_angle(value)}" for key, value in pairs if value
    )


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


# --- Lectura de texto --------------------------------------------------------


def from_hqc(text: str) -> HqcDocument:
    """Lee el texto .hqc y devuelve el circuito con lo que lo acompañe."""
    reader = _TextReader(text)
    return reader.read()


class _TextReader:
    def __init__(self, text: str) -> None:
        self._lines = text.splitlines()
        self._qubits: int | None = None
        self._clbits: int | None = None
        self._name: str | None = None
        self._placed: list[PlacedGate] = []
        self._measurements: list[QubitMeasurement] = []
        self._meta: dict[str, str] = {}
        self._run: RunOptions | None = None
        self._noise: NoiseModel | None = None

    def read(self) -> HqcDocument:
        seen_header = False
        for index, raw in enumerate(self._lines, start=1):
            line = _strip_comment(raw).strip()
            if not line:
                continue
            if not seen_header:
                self._read_header(line, index)
                seen_header = True
                continue
            keyword, _, rest = line.partition(" ")
            if keyword == "circuit":
                self._read_circuit(rest, index)
            elif keyword == "meta":
                self._read_meta(rest, index)
            elif keyword == "run":
                self._read_run(rest, index)
            elif keyword == "noise":
                self._read_noise(rest, index)
            elif keyword == "measure":
                self._read_measure(rest, index)
            else:
                self._read_gate(keyword, rest, index)

        if not seen_header:
            raise HqcError("el archivo está vacío; falta la cabecera 'harmoniq 1'", 1, 1)
        if self._qubits is None:
            raise HqcError("falta la línea 'circuit'", 1, 1)

        circuit = QuantumCircuit.restoring(
            self._qubits, self._qubits if self._clbits is None else self._clbits,
            self._placed, self._measurements, self._name,
        )
        return HqcDocument(circuit, self._run, self._noise, self._meta)

    # --- Sentencias ---------------------------------------------------------

    def _read_header(self, line: str, index: int) -> None:
        parts = line.split()
        if len(parts) != 2 or parts[0] != "harmoniq":
            raise HqcError(
                f"se esperaba la cabecera 'harmoniq {VERSION}' y llegó {line!r}",
                index, 1,
            )
        try:
            version = int(parts[1])
        except ValueError as error:
            raise HqcError(f"versión ilegible: {parts[1]!r}", index, 10) from error
        if version != VERSION:
            raise HqcError(
                f"este lector entiende HQC {VERSION} y el archivo dice {version}",
                index, 10,
            )

    def _read_circuit(self, rest: str, index: int) -> None:
        if self._qubits is not None:
            raise HqcError("la línea 'circuit' aparece dos veces", index, 1)
        body = rest.strip()
        if body.startswith('"'):
            self._name, body = _read_quoted(body, index, 9)
        tokens = body.split()
        values: dict[str, int] = {}
        position = 0
        while position < len(tokens):
            key = tokens[position]
            if key not in ("qubits", "clbits"):
                raise HqcError(
                    f"'circuit' no reconoce {key!r}; usa qubits y clbits", index, 1)
            if position + 1 >= len(tokens):
                raise HqcError(f"falta el valor de {key!r}", index, 1)
            values[key] = _read_int(tokens[position + 1], index, 1)
            position += 2
        if "qubits" not in values:
            raise HqcError("'circuit' necesita 'qubits'", index, 1)
        if values["qubits"] <= 0:
            raise HqcError("el circuito necesita al menos un cúbit", index, 1)
        self._qubits = values["qubits"]
        # Ausente vale lo mismo que qubits; cero es cero de verdad.
        self._clbits = values.get("clbits")

    def _read_meta(self, rest: str, index: int) -> None:
        if self._meta:
            raise HqcError("la línea 'meta' aparece dos veces", index, 1)
        for key, value in _read_pairs(rest, index).items():
            self._meta[key] = value

    def _read_run(self, rest: str, index: int) -> None:
        if self._run is not None:
            raise HqcError("la línea 'run' aparece dos veces", index, 1)
        pairs = _read_pairs(rest, index)
        for key in pairs:
            if key not in _RUN_KEYS:
                raise HqcError(
                    f"'run' no reconoce {key!r}; usa {', '.join(_RUN_KEYS)}", index, 1)
        options = RunOptions()
        if "shots" in pairs:
            options.shots = _read_int(pairs["shots"], index, 1)
        if "basis" in pairs:
            options.basis = pairs["basis"]
        if "method" in pairs:
            options.method = pairs["method"]
        if "priority" in pairs:
            options.priority = pairs["priority"]
        if "service" in pairs:
            options.service = pairs["service"]
        if "seed" in pairs:
            options.seed = _read_int(pairs["seed"], index, 1)
        if "workspace" in pairs:
            options.workspace_id = pairs["workspace"]
        self._run = options

    def _read_noise(self, rest: str, index: int) -> None:
        if self._noise is not None:
            raise HqcError("la línea 'noise' aparece dos veces", index, 1)
        pairs = _read_pairs(rest, index)
        for key in pairs:
            if key not in _NOISE_KEYS:
                raise HqcError(
                    f"'noise' no reconoce {key!r}; usa {', '.join(_NOISE_KEYS)}",
                    index, 1)
        self._noise = NoiseModel(
            depolarizing_single=parse_angle(pairs.get("depolarizing1", "0"), index, 1),
            depolarizing_two=parse_angle(pairs.get("depolarizing2", "0"), index, 1),
            dephasing=parse_angle(pairs.get("dephasing", "0"), index, 1),
            amplitude_damping=parse_angle(pairs.get("damping", "0"), index, 1),
            readout_error=parse_angle(pairs.get("readout", "0"), index, 1),
        )

    def _read_measure(self, rest: str, index: int) -> None:
        left, arrow, right = rest.partition("->")
        if not arrow:
            raise HqcError("'measure' necesita '->' entre cúbits y bits", index, 1)
        qubits = [_read_register(token, "q", index) for token in left.split()]
        clbits = [_read_register(token, "c", index) for token in right.split()]
        if not qubits:
            raise HqcError("'measure' no indica qué cúbits medir", index, 1)
        if len(qubits) != len(clbits):
            raise HqcError(
                f"'measure' tiene {len(qubits)} cúbit(s) y {len(clbits)} bit(s)",
                index, 1)
        self._measurements.append(QubitMeasurement(qubits, clbits))

    def _read_gate(self, keyword: str, rest: str, index: int) -> None:
        try:
            kind = GateKind(keyword)
        except ValueError as error:
            raise HqcError(f"compuerta desconocida: {keyword!r}", index, 1) from error

        body = rest
        column: int | None = None
        row = 0
        if "@" in body:
            body, _, position = body.partition("@")
            column, row = _read_position(position, index)

        angles: list[float] = []
        tokens: list[str] = []
        for token in body.split():
            if token.startswith("angle=") or token.startswith("angles="):
                _, _, values = token.partition("=")
                angles = [parse_angle(piece, index, 1) for piece in values.split(",")]
            else:
                tokens.append(token)

        left, arrow, right = " ".join(tokens).partition("->")
        if arrow:
            controls = [_read_register(t, "q", index) for t in left.split()]
            targets = [_read_register(t, "q", index) for t in right.split()]
        else:
            controls = []
            targets = [_read_register(t, "q", index) for t in left.split()]

        expected = kind.angle_count
        if len(angles) != expected:
            raise HqcError(
                f"la compuerta {keyword} necesita {expected} ángulo(s) y trae {len(angles)}",
                index, 1)

        gate = Gate(kind, targets, controls, angles)
        if column is None:
            # Sin @ la compuerta se coloca sola, como al construir en código.
            self._placed.append(PlacedGate(gate, self._auto_column(gate), row))
        else:
            self._placed.append(PlacedGate(gate, column, row))

    def _auto_column(self, gate: Gate) -> int:
        involved = list(gate.qubits) or list(range(self._qubits or 0))
        column = 0
        for placed in self._placed:
            used = list(placed.gate.qubits) or list(range(self._qubits or 0))
            if any(qubit in used for qubit in involved):
                column = max(column, placed.column + 1)
        return column


# --- Piezas del lector -------------------------------------------------------


def _strip_comment(line: str) -> str:
    inside = False
    for position, char in enumerate(line):
        if char == '"' and (position == 0 or line[position - 1] != "\\"):
            inside = not inside
        elif char == "#" and not inside:
            return line[:position]
    return line


def _read_quoted(body: str, line: int, column: int) -> tuple[str, str]:
    out: list[str] = []
    position = 1
    while position < len(body):
        char = body[position]
        if char == "\\" and position + 1 < len(body):
            out.append(body[position + 1])
            position += 2
            continue
        if char == '"':
            return "".join(out), body[position + 1:].strip()
        out.append(char)
        position += 1
    raise HqcError("falta cerrar la comilla", line, column)


def _read_pairs(rest: str, line: int) -> dict[str, str]:
    pairs: dict[str, str] = {}
    body = rest.strip()
    while body:
        key, separator, remainder = body.partition("=")
        key = key.strip()
        if not separator:
            raise HqcError(f"se esperaba clave=valor y llegó {body!r}", line, 1)
        if not key:
            raise HqcError("falta el nombre de la clave", line, 1)
        remainder = remainder.lstrip()
        if remainder.startswith('"'):
            value, body = _read_quoted(remainder, line, 1)
        else:
            value, _, body = remainder.partition(" ")
            body = body.strip()
        if key in pairs:
            raise HqcError(f"la clave {key!r} aparece dos veces", line, 1)
        pairs[key] = value
    return pairs


def _read_int(token: str, line: int, column: int) -> int:
    try:
        return int(token)
    except ValueError as error:
        raise HqcError(f"se esperaba un entero y llegó {token!r}", line, column) from error


def _read_register(token: str, prefix: str, line: int) -> int:
    if not token.startswith(prefix) or len(token) == 1:
        raise HqcError(
            f"se esperaba {prefix}0, {prefix}1, … y llegó {token!r}", line, 1)
    return _read_int(token[1:], line, 1)


def _read_position(text: str, line: int) -> tuple[int, int]:
    column, separator, row = text.strip().partition(",")
    if not separator:
        raise HqcError("la posición se escribe @columna,fila", line, 1)
    return _read_int(column.strip(), line, 1), _read_int(row.strip(), line, 1)


# --- JSON --------------------------------------------------------------------


def _json_number(value: float | int) -> str:
    """Número canónico: entero sin punto, y si no, el decimal más corto exacto."""
    if isinstance(value, int) or (isinstance(value, float) and value.is_integer()
                                  and abs(value) < 1e16):
        return str(int(value))
    if not math.isfinite(value):
        raise HqcError(f"HQC no puede representar el número {value!r}")
    for precision in range(1, 18):
        text = "%.*g" % (precision, value)
        if float(text) == value:
            return text
    return repr(value)


def _json_string(text: str) -> str:
    """Cadena canónica: escapa lo imprescindible y deja el resto en UTF-8."""
    out = ['"']
    for char in text:
        if char == '"':
            out.append('\\"')
        elif char == "\\":
            out.append("\\\\")
        elif char == "\n":
            out.append("\\n")
        elif char == "\r":
            out.append("\\r")
        elif char == "\t":
            out.append("\\t")
        elif char == "\b":
            out.append("\\b")
        elif char == "\f":
            out.append("\\f")
        elif ord(char) < 0x20:
            out.append("\\u%04x" % ord(char))
        else:
            out.append(char)
    out.append('"')
    return "".join(out)


def _json_scalars(values: list) -> str:
    """Los arreglos de escalares van en una línea: se leen mucho mejor."""
    return "[" + ", ".join(
        _json_string(v) if isinstance(v, str) else _json_number(v) for v in values
    ) + "]"


def to_hqc_json(circuit: QuantumCircuit, *, run: RunOptions | None = None,
                noise: NoiseModel | None = None,
                meta: dict[str, str] | None = None) -> str:
    """Serializa el circuito al JSON .hqcj.

    La serialización está definida en la especificación, no delegada a la
    librería JSON del lenguaje: así los cuatro puertos escriben el mismo
    archivo byte por byte.
    """
    lines = ["{", f'  "harmoniq": {VERSION},', '  "circuit": {']

    body: list[str] = []
    if circuit.name:
        body.append(f'    "name": {_json_string(circuit.name)}')
    body.append(f'    "qubits": {circuit.qubit_count}')
    body.append(f'    "clbits": {circuit.clbit_count}')

    if circuit.placed_gates:
        gates = ['    "gates": [']
        entries = []
        for placed in circuit.placed_gates:
            gate = placed.gate
            fields = [f'        "kind": {_json_string(gate.kind.value)}',
                      f'        "targets": {_json_scalars(list(gate.targets))}']
            if gate.controls:
                fields.append(f'        "controls": {_json_scalars(list(gate.controls))}')
            if gate.angles:
                fields.append(f'        "angles": {_json_scalars(list(gate.angles))}')
            fields.append(f'        "column": {placed.column}')
            fields.append(f'        "row": {placed.row}')
            entries.append("      {\n" + ",\n".join(fields) + "\n      }")
        gates.append(",\n".join(entries))
        gates.append("    ]")
        body.append("\n".join(gates))
    else:
        body.append('    "gates": []')

    if circuit.measurements:
        entries = []
        for measurement in circuit.measurements:
            entries.append(
                "      {\n"
                f'        "qubits": {_json_scalars(list(measurement.qubits))},\n'
                f'        "clbits": {_json_scalars(list(measurement.classical_bits))}\n'
                "      }"
            )
        body.append('    "measurements": [\n' + ",\n".join(entries) + "\n    ]")

    lines.append(",\n".join(body))
    lines.append("  }")

    tail: list[str] = []
    if meta:
        pairs = [f'    {_json_string(key)}: {_json_string(value)}'
                 for key, value in sorted(meta.items())]
        tail.append('  "meta": {\n' + ",\n".join(pairs) + "\n  }")
    if run is not None:
        pairs = [f'    "shots": {run.shots}', f'    "basis": {_json_string(run.basis)}',
                 f'    "method": {_json_string(run.method)}',
                 f'    "priority": {_json_string(run.priority)}']
        if run.service is not None:
            pairs.append(f'    "service": {_json_string(run.service)}')
        if run.seed is not None:
            pairs.append(f'    "seed": {run.seed}')
        if run.workspace_id is not None:
            pairs.append(f'    "workspace": {_json_string(run.workspace_id)}')
        tail.append('  "run": {\n' + ",\n".join(pairs) + "\n  }")
    if noise is not None and not noise.is_ideal:
        channels = (("depolarizing1", noise.depolarizing_single),
                    ("depolarizing2", noise.depolarizing_two),
                    ("dephasing", noise.dephasing),
                    ("damping", noise.amplitude_damping),
                    ("readout", noise.readout_error))
        pairs = [f'    {_json_string(key)}: {_json_number(value)}'
                 for key, value in channels if value]
        tail.append('  "noise": {\n' + ",\n".join(pairs) + "\n  }")

    document = "\n".join(lines)
    if tail:
        document += ",\n" + ",\n".join(tail)
    return document + "\n}\n"


def from_hqc_json(text: str) -> HqcDocument:
    """Lee el JSON .hqcj y devuelve el circuito con lo que lo acompañe."""
    try:
        document = json.loads(text)
    except ValueError as error:
        raise HqcError(f"JSON inválido: {error}") from error
    if not isinstance(document, dict):
        raise HqcError("el documento debe ser un objeto JSON")

    version = document.get("harmoniq")
    if version != VERSION:
        raise HqcError(
            f"este lector entiende HQC {VERSION} y el archivo dice {version!r}")

    body = document.get("circuit")
    if not isinstance(body, dict):
        raise HqcError("falta el objeto 'circuit'")
    qubits = body.get("qubits")
    if not isinstance(qubits, int) or qubits <= 0:
        raise HqcError("'circuit.qubits' debe ser un entero positivo")

    placed: list[PlacedGate] = []
    for entry in body.get("gates", []):
        if not isinstance(entry, dict):
            raise HqcError("cada compuerta debe ser un objeto")
        try:
            kind = GateKind(entry.get("kind"))
        except ValueError as error:
            raise HqcError(f"compuerta desconocida: {entry.get('kind')!r}") from error
        gate = Gate(kind, [int(q) for q in entry.get("targets", [])],
                    [int(q) for q in entry.get("controls", [])],
                    [float(a) for a in entry.get("angles", [])])
        if len(gate.angles) != kind.angle_count:
            raise HqcError(
                f"la compuerta {kind.value} necesita {kind.angle_count} ángulo(s)")
        placed.append(PlacedGate(gate, int(entry.get("column", 0)),
                                 int(entry.get("row", 0))))

    measurements = []
    for entry in body.get("measurements", []):
        qubits_list = [int(q) for q in entry.get("qubits", [])]
        clbits_list = [int(c) for c in entry.get("clbits", qubits_list)]
        if len(qubits_list) != len(clbits_list):
            raise HqcError("una medición tiene distinto número de cúbits y de bits")
        measurements.append(QubitMeasurement(qubits_list, clbits_list))

    circuit = QuantumCircuit.restoring(
        qubits, int(body.get("clbits", qubits)), placed, measurements,
        body.get("name"),
    )

    run = None
    if isinstance(document.get("run"), dict):
        raw = document["run"]
        run = RunOptions(
            shots=int(raw.get("shots", 1024)),
            basis=raw.get("basis", "Z"),
            method=raw.get("method", "auto"),
            priority=raw.get("priority", "normal"),
            service=raw.get("service"),
            seed=raw.get("seed"),
            workspace_id=raw.get("workspace"),
        )

    noise = None
    if isinstance(document.get("noise"), dict):
        raw = document["noise"]
        noise = NoiseModel(
            depolarizing_single=float(raw.get("depolarizing1", 0)),
            depolarizing_two=float(raw.get("depolarizing2", 0)),
            dephasing=float(raw.get("dephasing", 0)),
            amplitude_damping=float(raw.get("damping", 0)),
            readout_error=float(raw.get("readout", 0)),
        )

    meta = document.get("meta") if isinstance(document.get("meta"), dict) else {}
    return HqcDocument(circuit, run, noise, dict(meta))
