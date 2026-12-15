"""Autodiagnóstico: revisa la librería contra un backend real."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from . import errors as err
from .circuit import QuantumCircuit
from .logging import failure, success
from .simulator import LocalSimulator, label


@dataclass
class Check:
    """El resultado de una revisión del diagnóstico."""

    name: str
    passed: bool
    detail: str
    duration: float = 0.0
    critical: bool = False
    skipped: bool = False

    @property
    def symbol(self) -> str:
        """El signo con que aparece en el reporte: ✓, ✗ o –."""
        return "–" if self.skipped else ("✓" if self.passed else "✗")


@dataclass
class Diagnostics:
    """El informe completo: backend, credencial y todas las revisiones."""

    backend: str
    credential: str
    checks: list[Check] = field(default_factory=list)

    @property
    def all_passed(self) -> bool:
        """Cierto si ninguna revisión falló; las omitidas no cuentan."""
        return all(c.passed or c.skipped for c in self.checks)

    @property
    def failures(self) -> list[Check]:
        """Las revisiones que fallaron, sin contar las omitidas."""
        return [c for c in self.checks if not c.passed and not c.skipped]

    @property
    def critical_failures(self) -> list[Check]:
        """Las fallas que invalidan usar la librería contra ese backend."""
        return [c for c in self.failures if c.critical]

    @property
    def report(self) -> str:
        """El informe completo, ya formateado para imprimirlo."""
        from . import __version__
        lines = [f"┌─ Diagnóstico de HarmoniQ {__version__}",
                 f"│  backend      {self.backend}",
                 f"│  credencial   {self.credential}", "├─"]
        width = max((len(c.name) for c in self.checks), default=0)
        for check in self.checks:
            time_text = "" if check.skipped else f"  ({check.duration * 1000:.0f} ms)"
            lines.append(f"│  {check.symbol} {check.name.ljust(width)}  {check.detail}{time_text}")
        lines.append("├─")
        if self.all_passed:
            lines.append("│  Todo en orden: la librería habla bien con el backend")
        else:
            lines.append(f"│  {len(self.failures)} revisión(es) fallaron, "
                         f"{len(self.critical_failures)} crítica(s)")
            for check in self.failures:
                lines.append(f"│  → {check.name}: {check.detail}")
        lines.append("└─")
        return "\n".join(lines)


def expected_outcome(circuit: QuantumCircuit) -> str | None:
    """Estado base más probable según el simulador local, sin muestrear."""
    try:
        state = LocalSimulator().statevector(circuit)
    except Exception:
        return None
    probabilities = state.probabilities
    if len(probabilities) == 0:
        return None
    return label(int(probabilities.argmax()), circuit.qubit_count)


def diagnose(client, service: str | None = None,
             run_live_circuit: bool = True) -> Diagnostics:
    """Revisa de punta a punta que la librería funcione contra el backend.

    La revisión de orden de bits es la que más importa: un desacuerdo ahí
    invierte en silencio todos los resultados asimétricos.

    `run_live_circuit` ejecuta un circuito de 2 cúbits y 8 disparos, que
    consume una cantidad pequeña de créditos.
    """
    checks: list[Check] = []

    def measure(name: str, critical: bool, work):
        started = time.monotonic()
        try:
            detail = work()
            checks.append(Check(name, True, detail, time.monotonic() - started, critical))
        except Exception as error:
            checks.append(Check(name, False, str(error), time.monotonic() - started, critical))

    def skip(name: str, reason: str):
        checks.append(Check(name, True, reason, 0.0, False, skipped=True))

    is_api_key = client.credential.kind == "api_key"

    def check_configuration():
        if client.credential.kind == "none":
            raise err.MissingCredential()
        return f"{client.backend.name} · {client.backend.base_url}"

    measure("Configuración", True, check_configuration)
    measure("Credencial", True, lambda: (client.validate_credential(),
                                         "API key aceptada" if is_api_key else "sesión iniciada")[1])

    if is_api_key:
        def check_estimate():
            quote = client.estimate(QuantumCircuit.bell(), shots=128, service=service)
            return (f"≈ {quote.credits} créditos por 128 disparos" if quote.credits is not None
                    else "el servidor respondió sin un campo de créditos reconocible")
        measure("Estimación de costo", False, check_estimate)
        skip("Saldo", "el endpoint de saldo requiere sesión")
    else:
        skip("Estimación de costo", "solo disponible con API key")
        measure("Saldo", False,
                lambda: f"{client.credits_balance().get('balance')} créditos")

    if run_live_circuit:
        probe = QuantumCircuit(2, name="diagnóstico").x(0).measure_all()
        observed: list[str] = []

        def check_execution():
            result = client.run(probe, shots=8, service=service)
            dominant = result.counts.most_likely
            if dominant is None:
                raise err.InvalidRequest("el servidor no devolvió conteos")
            observed.append(dominant)
            return f"{result.counts.total} disparos · resultado {dominant}"

        measure("Ejecución real", True, check_execution)

        if observed:
            local = expected_outcome(probe) or "10"
            matches = observed[0] == local
            checks.append(Check(
                "Orden de bits", matches,
                (f"coincide con el simulador local (cúbit 0 a la izquierda: {local})"
                 if matches else
                 f"DESACUERDO: local da {local} y el servidor da {observed[0]}; "
                 "los resultados asimétricos salen invertidos"),
                0.0, True))
        else:
            skip("Orden de bits", "no se pudo ejecutar el circuito de prueba")
    else:
        skip("Ejecución real", "desactivada por el llamador")
        skip("Orden de bits", "requiere ejecutar un circuito")

    diagnostics = Diagnostics(str(client.backend), client.credential.redacted, checks)
    if diagnostics.all_passed:
        success(client.logger, "diagnóstico", "todas las revisiones pasaron",
                [("backend", client.backend.name)])
    else:
        failure(client.logger, "diagnóstico",
                f"{len(diagnostics.failures)} revisión(es) fallaron",
                [(c.name, c.detail) for c in diagnostics.failures])
    return diagnostics
