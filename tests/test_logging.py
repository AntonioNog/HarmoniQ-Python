import pytest

import harmoniq as hq
from harmoniq.logging import failure, note, success, warn
from harmoniq.diagnostics import Check, Diagnostics, expected_outcome


def test_memory_logger_respects_level():
    logger = hq.MemoryLogger(level=hq.LogLevel.WARNING)
    failure(logger, "red", "un error")
    warn(logger, "red", "un aviso")
    success(logger, "red", "un éxito")
    note(logger, "red", "detalle")
    assert len(logger.events) == 2
    assert [e.outcome for e in logger.events] == ["failure", "warning"]


def test_silent_level():
    logger = hq.MemoryLogger(level=hq.LogLevel.SILENT)
    failure(logger, "red", "ni este")
    assert logger.events == []


def test_invalid_circuit_is_logged_without_network():
    logger = hq.MemoryLogger()
    client = hq.HarmoniQClient(hq.Credential("api_key", "qk_test_x"), logger=logger)
    circuit = hq.QuantumCircuit(1)
    circuit.apply(hq.Gate(hq.GateKind.RX, (0,)))
    with pytest.raises(hq.CircuitError):
        client.run(circuit, shots=8)
    assert any(e.category == "circuito" and e.outcome == "failure" for e in logger.events)


def test_credentials_are_never_printed():
    credential = hq.Credential("api_key", "qk_live_SECRETO_REAL")
    assert "SECRETO_REAL" not in credential.redacted
    assert credential.redacted.startswith("apiKey(qk_live_")


def test_diagnostics_report_renders_failures():
    diagnostics = Diagnostics("PlanQ", "apiKey(qk_test_…)", [
        Check("Configuración", True, "ok", 0.01, True),
        Check("Orden de bits", False, "DESACUERDO: local da 10 y el servidor da 01", 0, True)])
    assert not diagnostics.all_passed
    assert len(diagnostics.critical_failures) == 1
    assert "DESACUERDO" in diagnostics.report and "✗" in diagnostics.report


def test_diagnostics_report_celebrates_success():
    diagnostics = Diagnostics("PlanQ", "sesión",
                              [Check("Credencial", True, "aceptada", 0.2, True)])
    assert diagnostics.all_passed
    assert "Todo en orden" in diagnostics.report


def test_expected_outcome_is_leftmost_qubit():
    circuit = hq.QuantumCircuit(3).x(0).measure_all()
    assert expected_outcome(circuit) == "100"


def test_diagnose_without_credential():
    client = hq.HarmoniQClient(hq.Credential(), logger=hq.SilentLogger())
    diagnostics = client.diagnose(run_live_circuit=False)
    assert not diagnostics.all_passed
    assert diagnostics.critical_failures


def test_empty_api_key_rejected_without_network():
    with pytest.raises(hq.InvalidAPIKey):
        hq.connect(api_key="   ", log_level=hq.LogLevel.SILENT)
