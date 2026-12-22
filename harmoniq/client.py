"""Cliente de la API: credenciales, reintentos y errores accionables."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field

from . import errors as err
from .circuit import QuantumCircuit
from .counts import Counts
from .gates import (Gate, GateKind, PlacedGate, QubitMeasurement,
                    kind_from_name)
from .logging import (ConsoleLogger, LogHandler, LogLevel, failure,
                      format_bytes, format_duration, note, success, warn)
from .results import CreditQuote, RunOptions, RunResult

DEFAULT_BASE_URL = "https://api-planq.dev.com.pro"


@dataclass(frozen=True)
class Backend:
    """Servicio remoto donde se ejecutan los circuitos."""

    name: str
    base_url: str

    def __str__(self) -> str:
        return f"{self.name} ({self.base_url})"


PLANQ = Backend("PlanQ", DEFAULT_BASE_URL)


@dataclass
class Credential:
    """API key o token de sesión."""

    kind: str = "none"          # none | api_key | bearer
    value: str = ""

    @property
    def redacted(self) -> str:
        """La credencial recortada, para registrarla sin exponerla."""
        if self.kind == "none":
            return "none"
        if self.kind == "api_key":
            return f"apiKey({self.value[:11]}…)"
        return "bearer(…)"

    @property
    def description(self) -> str:
        """Nombre legible del tipo de credencial."""
        return {"none": "ninguna", "api_key": "API key", "bearer": "sesión"}[self.kind]


def _wire_gate(gate: Gate) -> dict:
    payload = {"name": gate.kind.value, "targets": list(gate.targets)}
    if gate.controls:
        payload["controls"] = list(gate.controls)
    if gate.angles:
        payload["angle"] = gate.angles[0]
        if len(gate.angles) > 1:
            payload["params"] = list(gate.angles)
    return payload


def simulation_body(circuit: QuantumCircuit, options: RunOptions) -> dict:
    """Cuerpo de /backends/simulate y /api-keys/backends (camelCase)."""
    body = {
        "gates": [_wire_gate(p.gate) for p in circuit.placed_gates],
        "numQubits": circuit.qubit_count,
        "shots": options.shots,
        "basis": options.basis,
        "simulationMethod": options.method,
        "priority": options.priority,
    }
    if circuit.measurements:
        body["measurements"] = [
            {"qubits": list(m.qubits), "classicalBits": list(m.classical_bits)}
            for m in circuit.measurements
        ]
    for key, value in (("seed", options.seed), ("temperature", options.temperature),
                       ("magneticFieldStability", options.magnetic_field_stability),
                       ("laserIntensityNoise", options.laser_intensity_noise),
                       ("servicio", options.service), ("workspaceId", options.workspace_id)):
        if value is not None:
            body[key] = value
    return body


def _placement_ids() -> dict:
    """La API exige identificar cada compuerta colocada."""
    return {"id": str(uuid.uuid4()), "gate_id": str(uuid.uuid4())}


def circuit_create_body(circuit: QuantumCircuit, name: str,
                        description: str | None = None,
                        is_private: bool = True) -> dict:
    """Formato de persistencia del compositor (snake_case)."""
    gates = []
    for placed in circuit.placed_gates:
        entry = {
            **_placement_ids(),
            "type": placed.gate.platform_name,
            "column": placed.column,
            "row": placed.row,
            "qubits": {"targets": list(placed.gate.targets)},
        }
        if placed.gate.controls:
            entry["qubits"]["controls"] = list(placed.gate.controls)
        if placed.gate.angles:
            angles = placed.gate.angles
            entry["parameters"] = {
                "theta": angles[0],
                "phi": angles[1] if len(angles) > 1 else None,
                "lam": angles[2] if len(angles) > 2 else None,
            }
        gates.append(entry)
    # Las mediciones también se persisten, o el compositor las perdería.
    column = circuit.depth
    for measurement in circuit.measurements:
        for qubit in measurement.qubits:
            gates.append({**_placement_ids(), "type": "measure", "column": column,
                          "row": qubit, "qubits": {"targets": [qubit]}})
    return {
        "name": name,
        "num_qubits": circuit.qubit_count,
        "num_classical_bits": circuit.clbit_count,
        "num_columns": max(circuit.depth + (1 if circuit.measurements else 0), 1),
        "gates": gates,
        "description": description,
        "is_private": is_private,
    }


def circuit_from_stored(payload: dict) -> QuantumCircuit:
    """Reconstruye un circuito guardado, conservando su rejilla."""
    gates = payload.get("gates")
    qubits = payload.get("num_qubits")
    if not gates or not qubits:
        raise err.MissingCircuitData()

    placed: list[PlacedGate] = []
    measured: list[int] = []
    for entry in gates:
        kind = kind_from_name(entry["type"])
        qubit_config = entry.get("qubits") or {}
        targets = tuple(qubit_config.get("targets") or ())
        if kind is GateKind.MEASURE:
            measured.extend(targets)
            continue
        parameters = entry.get("parameters") or {}
        if kind.angle_count == 1:
            angles = (parameters.get("theta") or 0.0,)
        elif kind.angle_count == 3:
            angles = (parameters.get("theta") or 0.0, parameters.get("phi") or 0.0,
                      parameters.get("lam") or 0.0)
        else:
            angles = ()
        placed.append(PlacedGate(
            gate=Gate(kind, targets, tuple(qubit_config.get("controls") or ()), angles),
            column=entry.get("column", 0), row=entry.get("row", 0)))

    measurements = []
    if measured:
        ordered = tuple(sorted(measured))
        measurements.append(QubitMeasurement(ordered, ordered))
    return QuantumCircuit.restoring(
        qubits, payload.get("num_classical_bits") or qubits,
        placed, measurements, payload.get("name"))


class HarmoniQClient:
    """Cliente de la API de un backend."""

    def __init__(self, credential: Credential, backend: Backend = PLANQ,
                 logger: LogHandler | None = None, max_retries: int = 2,
                 retry_base_delay: float = 0.5, timeout: float = 120.0) -> None:
        self.credential = credential
        self.backend = backend
        self.logger = logger or ConsoleLogger()
        self.max_retries = max_retries
        self.retry_base_delay = retry_base_delay
        self.timeout = timeout

    # --- HTTP -----------------------------------------------------------------

    def _request(self, method: str, path: str, body=None, form=None, query=None):
        url = self.backend.base_url.rstrip("/") + path
        if query:
            url += "?" + urllib.parse.urlencode(query)

        headers = {"Accept": "application/json"}
        data = None
        if form is not None:
            data = urllib.parse.urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if self.credential.kind == "api_key":
            headers["X-API-Key"] = self.credential.value
        elif self.credential.kind == "bearer":
            headers["Authorization"] = f"Bearer {self.credential.value}"

        route = f"{method} {path}"
        note(self.logger, "red", f"enviando {route}", [
            ("destino", self.backend.name),
            ("autenticación", self.credential.description),
            ("cuerpo", format_bytes(len(data)) if data else "vacío"),
        ])
        if data:
            note(self.logger, "red", "cuerpo enviado",
                 [("json", _truncate(data.decode(errors="replace")))], LogLevel.TRACE)

        attempt = 0
        while True:
            started = time.monotonic()
            request = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    payload = response.read()
                    elapsed = time.monotonic() - started
                    success(self.logger, "red", f"{route} → {response.status}", [
                        ("duración", format_duration(elapsed)),
                        ("respuesta", format_bytes(len(payload))),
                    ], LogLevel.DEBUG)
                    if payload:
                        note(self.logger, "red", "cuerpo recibido",
                             [("json", _truncate(payload.decode(errors="replace")))],
                             LogLevel.TRACE)
                    return json.loads(payload) if payload else {}
            except urllib.error.HTTPError as http_error:
                raw = http_error.read()
                error = _map_error(http_error.code, raw, http_error.headers)
                if error.retryable and attempt < self.max_retries:
                    attempt += 1
                    warn(self.logger, "red",
                         f"{route} → {http_error.code}, reintento {attempt} de {self.max_retries}",
                         [("motivo", str(error))])
                    time.sleep(self.retry_base_delay * (2 ** (attempt - 1)))
                    continue
                failure(self.logger, "red", f"{route} → {http_error.code}", [
                    ("duración", format_duration(time.monotonic() - started)),
                    ("causa", str(error)),
                    ("reintentable", "sí" if error.retryable else "no"),
                ])
                raise error from None
            except Exception as other:
                if attempt < self.max_retries:
                    attempt += 1
                    warn(self.logger, "red",
                         f"fallo de red en {route}, reintento {attempt} de {self.max_retries}",
                         [("motivo", str(other))])
                    time.sleep(self.retry_base_delay * (2 ** (attempt - 1)))
                    continue
                failure(self.logger, "red", f"no se pudo conectar con {route}", [
                    ("destino", self.backend.base_url), ("causa", str(other))])
                raise err.TransportError(other) from None

    # --- Ejecutar ---------------------------------------------------------------

    def run(self, circuit: QuantumCircuit, shots: int = 1024,
            service: str | None = None, options: RunOptions | None = None) -> RunResult:
        """Ejecuta el circuito en el servicio y devuelve los conteos."""
        options = options or RunOptions(shots=shots, service=service)
        prepared = self._prepare(circuit, options)
        path = self._execution_path()
        single, multi = prepared.gate_counts

        note(self.logger, "ejecución",
             f"enviando circuito a {options.service or 'el servicio por omisión'}", [
                 ("cúbits", str(prepared.qubit_count)),
                 ("compuertas", f"{len(prepared.placed_gates)} ({single} de 1 cúbit, {multi} de varios)"),
                 ("profundidad", str(prepared.depth)),
                 ("disparos", str(options.shots)),
                 ("base", options.basis),
                 ("ruta", path),
             ], LogLevel.INFO)

        started = time.monotonic()
        try:
            payload = self._request("POST", path, body=simulation_body(prepared, options))
        except err.HarmoniQError as error:
            failure(self.logger, "ejecución", "no se pudo ejecutar el circuito",
                    [("causa", str(error)), ("sugerencia", err.hint_for(error))])
            raise

        result = RunResult(
            counts=Counts(payload.get("counts") or {}),
            status=payload.get("status") or "unknown",
            job_id=str(payload["jobId"]) if payload.get("jobId") is not None else None,
            measurement_basis=payload.get("measurementBasis"),
            timestamp=payload.get("timestamp"),
            system_info=payload.get("systemInfo") or {},
            hardware_stats=payload.get("hardwareStats") or {},
            elapsed=time.monotonic() - started,
        )
        top = " · ".join(f"{o} {int(p * 100)}%" for o, _, p in result.counts.ranked[:3])
        success(self.logger, "ejecución", "circuito ejecutado", [
            ("estado", result.status),
            ("duración", format_duration(result.elapsed)),
            ("resultados", top or "ninguno"),
            ("trabajo", result.job_id or "sin id"),
        ])
        if not result.counts.total:
            warn(self.logger, "ejecución", "el servidor no devolvió conteos",
                 [("posible causa", "el circuito no trae mediciones o el servicio las descartó")])
        return result

    def estimate(self, circuit: QuantumCircuit, shots: int = 1024,
                 service: str | None = None) -> CreditQuote:
        """Estima el costo sin ejecutar ni cobrar. Requiere API key."""
        payload = self._request("POST", "/api-keys/calculate-credits", body={
            "servicio": service, "shots": shots, "numQubits": circuit.qubit_count})
        quote = CreditQuote(raw=payload if isinstance(payload, dict) else {})
        success(self.logger, "costo", "estimación obtenida", [
            ("cúbits", str(circuit.qubit_count)),
            ("disparos", str(shots)),
            ("servicio", service or "por omisión"),
            ("créditos", str(quote.credits) if quote.credits is not None
             else "no reportado por el servidor"),
        ])
        return quote

    # --- Credencial ---------------------------------------------------------------

    def validate_credential(self) -> None:
        """Comprueba que la credencial sirve, sin gastar créditos."""
        try:
            if self.credential.kind == "none":
                raise err.MissingCredential()
            if self.credential.kind == "api_key":
                self._request("POST", "/api-keys/calculate-credits",
                              body={"servicio": None, "shots": 1, "numQubits": 1})
                success(self.logger, "credencial", "API key válida", [
                    ("backend", self.backend.name),
                    ("clave", self.credential.redacted),
                    ("costo de validar", "ninguno"),
                ])
            else:
                user = self.account_me()
                success(self.logger, "credencial", "sesión válida", [
                    ("usuario", user.get("first_name") or user.get("email", "")),
                    ("correo", user.get("email", "")),
                ])
        except err.HarmoniQError as error:
            failure(self.logger, "credencial", "la credencial no sirve",
                    [("causa", str(error)), ("sugerencia", err.hint_for(error))])
            raise

    def is_credential_valid(self) -> bool:
        """Como `validate_credential`, pero devuelve un booleano en lugar de lanzar."""
        try:
            self.validate_credential()
            return True
        except err.HarmoniQError:
            return False

    # --- Plataforma -----------------------------------------------------------------

    def account_me(self) -> dict:
        """Datos de la cuenta dueña de la credencial."""
        return self._request("GET", "/auth/me")

    def credits_balance(self) -> dict:
        """Créditos disponibles en la cuenta."""
        return self._request("GET", "/payments/credit-balance")

    def workspaces_list(self) -> list:
        """Los espacios de trabajo que la credencial puede ver."""
        payload = self._request("GET", "/workspaces/")
        if isinstance(payload, list):
            return payload
        for key in ("items", "results", "data", "workspaces"):
            if isinstance(payload.get(key), list):
                return payload[key]
        return []

    def workspace_usage(self, workspace_id: str) -> dict:
        """Consumo acumulado de un espacio de trabajo."""
        return self._request("GET", f"/workspaces/{workspace_id}/usage")

    def api_keys_list(self) -> list:
        """Las API keys de la cuenta, sin su valor secreto."""
        payload = self._request("GET", "/api-keys")
        return payload if isinstance(payload, list) else payload.get("items", [])

    def api_keys_create(self, name: str, description: str | None = None,
                        workspace_id: str | None = None) -> dict:
        """Crea una API key nueva. Su valor solo se puede leer en esta respuesta."""
        return self._request("POST", "/api-keys", body={
            "name": name, "description": description, "workspace_id": workspace_id})

    def circuits_save(self, circuit: QuantumCircuit, name: str,
                      description: str | None = None, is_private: bool = True) -> dict:
        """Guarda el circuito en la plataforma y devuelve su registro."""
        return self._request("POST", "/backends/circuits",
                             body=circuit_create_body(circuit, name, description, is_private))

    def circuits_get(self, circuit_id: str) -> dict:
        """Trae un circuito guardado tal como lo almacenó la plataforma."""
        return self._request("GET", f"/backends/circuits/{circuit_id}")

    def circuits_load(self, circuit_id: str) -> QuantumCircuit:
        """Cierra el viaje redondo: lo del compositor vuelve a Python."""
        return circuit_from_stored(self.circuits_get(circuit_id))

    def jobs_submit(self, circuit_id: str, simulator: str,
                    options: RunOptions | None = None) -> dict:
        """Encola un circuito ya guardado y devuelve el trabajo creado."""
        options = options or RunOptions()
        return self._request("POST", "/backends/job", body={
            "circuit_id": circuit_id, "simulator_name": simulator,
            "shots": options.shots, "priority": options.priority,
            "basis": options.basis, "simulation_method": options.method,
            "seed": options.seed})

    # --- Interno ---------------------------------------------------------------------

    def _prepare(self, circuit: QuantumCircuit, options: RunOptions) -> QuantumCircuit:
        try:
            circuit.validate()
        except err.CircuitError as error:
            failure(self.logger, "circuito", "el circuito no pasó la validación local",
                    [("causa", str(error)), ("nota", "no se gastó ninguna llamada ni crédito")])
            raise
        if options.auto_measure and not circuit.has_measurements:
            note(self.logger, "circuito",
                 "el circuito no medía nada; se miden todos los cúbits",
                 [("cúbits", str(circuit.qubit_count))], LogLevel.INFO)
            import copy
            circuit = copy.deepcopy(circuit)
            circuit.measure_all()
        return circuit

    def _execution_path(self) -> str:
        if self.credential.kind == "api_key":
            return "/api-keys/backends"
        if self.credential.kind == "bearer":
            return "/backends/simulate"
        raise err.MissingCredential()


def _truncate(text: str, limit: int = 600) -> str:
    return text if len(text) <= limit else text[:limit] + f"… ({len(text)} caracteres)"


def _detail_from(raw: bytes) -> str | None:
    try:
        payload = json.loads(raw)
    except Exception:
        text = raw.decode(errors="replace").strip()
        return text or None
    detail = payload.get("detail") if isinstance(payload, dict) else None
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list):
        return "; ".join(str(d.get("msg", d)) if isinstance(d, dict) else str(d) for d in detail)
    return json.dumps(payload) if payload else None


def _map_error(status: int, raw: bytes, headers) -> err.HarmoniQError:
    detail = _detail_from(raw)
    if status == 400:
        if detail and "insufficient" in detail.lower():
            return err.InsufficientCredits(detail)
        return err.InvalidRequest(detail)
    if status == 401:
        return err.InvalidAPIKey()
    if status == 403:
        return err.Forbidden(detail)
    if status == 404:
        return err.NotFound(detail)
    if status == 422:
        return err.InvalidRequest(detail)
    if status == 429:
        retry_after = headers.get("Retry-After") if headers else None
        return err.RateLimited(float(retry_after) if retry_after else None)
    if 500 <= status < 600:
        return err.ServerError(status, detail)
    return err.UnexpectedStatus(status, detail)
