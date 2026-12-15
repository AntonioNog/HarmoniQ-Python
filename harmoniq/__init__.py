"""HarmoniQ: programación cuántica en Python.

Construye circuitos, simúlalos en tu máquina y ejecútalos en un backend.

    import harmoniq as hq

    q = hq.connect(api_key="qk_live_…")
    run = q.run(hq.QuantumCircuit.bell(), shots=1024)
    print(run.counts)

HarmoniQ es independiente del proveedor: el lenguaje de circuitos no necesita
red ni credenciales. Para ejecutar en remoto se elige un `Backend`; el que
viene listo es PlanQ.
"""
from __future__ import annotations

__version__ = "1.0.0"

from .circuit import QuantumCircuit
from .client import (DEFAULT_BASE_URL, PLANQ, Backend, Credential,
                     HarmoniQClient, circuit_create_body, circuit_from_stored,
                     simulation_body)
from .counts import Counts
from .diagnostics import Check, Diagnostics, diagnose, expected_outcome
from .errors import (CircuitError, Forbidden, HarmoniQError, InsufficientCredits,
                     InvalidAPIKey, InvalidRequest, MissingCircuitData,
                     MissingCredential, NotFound, RateLimited, ServerError,
                     TooManyQubits, TransportError, hint_for)
from .gates import Gate, GateKind, PlacedGate, QubitMeasurement
from .logging import (ConsoleLogger, LogEvent, LogHandler, LogLevel,
                      MemoryLogger, SilentLogger)
from .noise import NoiseModel, TrappedIonCalibration
from .hqc import (HqcDocument, HqcError, format_angle, from_hqc, from_hqc_json,
                  parse_angle, to_hqc, to_hqc_json)
from .qasm import to_openqasm
from .results import (CURIOSITY, DISCOVERY, OPPORTUNITY, CreditQuote,
                      RunOptions, RunResult)
from .simulator import DensityMatrix, LocalSimulator, Statevector

__all__ = [
    "QuantumCircuit", "Counts", "GateKind", "Gate", "PlacedGate", "QubitMeasurement",
    "LocalSimulator", "Statevector", "DensityMatrix", "NoiseModel", "TrappedIonCalibration",
    "HarmoniQClient", "Backend", "Credential", "PLANQ", "DEFAULT_BASE_URL",
    "RunOptions", "RunResult", "CreditQuote", "CURIOSITY", "DISCOVERY", "OPPORTUNITY",
    "Diagnostics", "Check", "diagnose", "expected_outcome",
    "LogLevel", "ConsoleLogger", "SilentLogger", "MemoryLogger", "LogHandler", "LogEvent",
    "to_hqc", "from_hqc", "to_hqc_json", "from_hqc_json", "HqcDocument", "HqcError",
    "format_angle", "parse_angle",
    "to_openqasm", "HarmoniQError", "CircuitError", "InvalidAPIKey", "InsufficientCredits",
    "Forbidden", "NotFound", "InvalidRequest", "RateLimited", "ServerError",
    "TransportError", "MissingCredential", "MissingCircuitData", "TooManyQubits", "hint_for",
    "connect", "sign_in", "client", "local", "__version__",
]


def connect(api_key: str, backend: Backend = PLANQ,
            log_level: LogLevel = LogLevel.INFO, validate: bool = True) -> HarmoniQClient:
    """Conecta con una API key y la valida contra el backend.

    La validación no consume créditos: si la clave es mala, falla aquí y no a
    mitad de un experimento.
    """
    key = (api_key or "").strip()
    logger = ConsoleLogger(level=log_level)
    if not key:
        from .logging import failure as _failure
        _failure(logger, "credencial", "la API key viene vacía",
                 [("sugerencia", "pega la clave completa, empieza con qk_live_ o qk_test_")])
        raise InvalidAPIKey()
    instance = HarmoniQClient(Credential("api_key", key), backend, logger)
    if validate:
        instance.validate_credential()
    return instance


def sign_in(email: str, password: str, backend: Backend = PLANQ,
            log_level: LogLevel = LogLevel.INFO) -> HarmoniQClient:
    """Inicia sesión y devuelve el cliente listo."""
    logger = ConsoleLogger(level=log_level)
    anonymous = HarmoniQClient(Credential(), backend, logger)
    token = anonymous._request("POST", "/auth/login",
                               form={"username": email, "password": password})
    return HarmoniQClient(Credential("bearer", token["access_token"]), backend, logger)


def client(credential: Credential, backend: Backend = PLANQ,
           log_level: LogLevel = LogLevel.INFO) -> HarmoniQClient:
    """Cliente con una credencial ya construida."""
    return HarmoniQClient(credential, backend, ConsoleLogger(level=log_level))


def local(seed: int | None = None) -> LocalSimulator:
    """Simulador en el dispositivo: sin red, sin credenciales y sin costo."""
    return LocalSimulator(seed=seed)


HarmoniQClient.diagnose = diagnose

from .class_groups import (gauss_reduction, class_group_multiply,
                           ReversiblePermutationEngine, resources,
                           import_reversible, export_reversible, gate_stream)
__all__ += ["gauss_reduction","class_group_multiply","ReversiblePermutationEngine",
            "resources","import_reversible","export_reversible","gate_stream"]
