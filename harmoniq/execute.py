"""Ejecución directa, como la escribe el compositor de PlanQ.

    import harmoniq

    harmoniq.configure(api_key="qk_live_…")

    circuit = harmoniq.Circuit(qubits=2, bits=2)
    circuit.h(0)
    circuit.cx(0, 1)

    result = harmoniq.execute.circuit(circuit, shots=1024, computer="Hopper")
    print(result.counts)

Sin `configure`, la API key se toma de la variable de entorno HARMONIQ_API_KEY.
"""
from __future__ import annotations

import os

from .circuit import QuantumCircuit
from .client import PLANQ, Backend, Credential, HarmoniQClient
from .errors import MissingCredential
from .logging import ConsoleLogger, LogLevel
from .results import RunOptions, RunResult

ENV_API_KEY = "HARMONIQ_API_KEY"

_client: HarmoniQClient | None = None


def configure(api_key: str, backend: Backend = PLANQ,
              log_level: LogLevel = LogLevel.INFO) -> HarmoniQClient:
    """Deja lista la credencial que usa `execute`. No llama a la red."""
    global _client
    key = (api_key or "").strip()
    if not key:
        raise MissingCredential()
    _client = HarmoniQClient(Credential("api_key", key), backend,
                             ConsoleLogger(level=log_level))
    return _client


def _default_client() -> HarmoniQClient:
    if _client is not None:
        return _client
    return configure(os.environ.get(ENV_API_KEY, ""))


def circuit(circuit: QuantumCircuit, shots: int = 1024,
            computer: str | None = None, *,
            client: HarmoniQClient | None = None, **options) -> RunResult:
    """Ejecuta el circuito en una computadora de PlanQ y devuelve los conteos.

    Acepta además cualquier campo de `RunOptions`: `seed`, `temperature`,
    `noise`, `workspace_id`…
    """
    run_options = RunOptions(shots=shots, service=computer, **options)
    return (client or _default_client()).run(circuit, options=run_options)
