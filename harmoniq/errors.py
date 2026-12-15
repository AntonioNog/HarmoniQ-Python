"""Errores de la librería: cada uno dice qué pasó y qué hacer."""
from __future__ import annotations


class HarmoniQError(Exception):
    """Raíz de todos los errores de la librería."""

    #: Si vale la pena reintentar la misma operación.
    retryable = False
    #: Código HTTP cuando el error viene del servidor.
    status_code: int | None = None


# --- Circuito, sin red -------------------------------------------------------

class CircuitError(HarmoniQError):
    """El circuito no es válido; no se gastó ninguna llamada ni crédito."""


class EmptyCircuit(CircuitError):
    def __init__(self) -> None:
        super().__init__("El circuito no tiene cúbits")


class WrongTargetCount(CircuitError):
    def __init__(self, kind, expected: int, got: int) -> None:
        super().__init__(
            f"La compuerta {kind.value} espera {expected} objetivo(s) y recibió {got}"
        )


class WrongAngleCount(CircuitError):
    def __init__(self, kind, expected: int, got: int) -> None:
        super().__init__(
            f"La compuerta {kind.value} espera {expected} ángulo(s) y recibió {got}"
        )


class RepeatedQubit(CircuitError):
    def __init__(self, kind) -> None:
        super().__init__(
            f"La compuerta {kind.value} repite un cúbit entre objetivos y controles"
        )


class UnsupportedInQASM(CircuitError):
    def __init__(self, kind) -> None:
        super().__init__(
            f"La compuerta {kind.value} no tiene equivalente en OpenQASM 2.0; "
            "usa HQC, el formato nativo, que no pierde nada"
        )


class UnsupportedInSimulator(CircuitError):
    def __init__(self, kind) -> None:
        super().__init__(
            f"El simulador local todavía no implementa la compuerta {kind.value}"
        )


class TooManyQubits(CircuitError):
    def __init__(self, count: int, maximum: int) -> None:
        self.count, self.maximum = count, maximum
        super().__init__(
            f"El simulador local admite hasta {maximum} cúbits y el circuito tiene {count}"
        )


class MissingCircuitData(CircuitError):
    def __init__(self) -> None:
        super().__init__(
            "La respuesta no trae las compuertas del circuito; "
            "revisa que el endpoint las devuelva"
        )


# --- Red y credenciales ------------------------------------------------------

class MissingCredential(HarmoniQError):
    def __init__(self) -> None:
        super().__init__(
            "Falta credencial: usa harmoniq.connect(api_key=...) o harmoniq.sign_in(...)"
        )


class InvalidAPIKey(HarmoniQError):
    status_code = 401

    def __init__(self) -> None:
        super().__init__("La API key fue rechazada. Revisa que esté activa y bien copiada")


class Forbidden(HarmoniQError):
    status_code = 403

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or "La credencial no tiene permiso para esta operación")


class InsufficientCredits(HarmoniQError):
    status_code = 400

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or "Saldo insuficiente para ejecutar la simulación")


class NotFound(HarmoniQError):
    status_code = 404

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or "El recurso no existe")


class InvalidRequest(HarmoniQError):
    status_code = 400

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or "El servidor rechazó la petición")


class RateLimited(HarmoniQError):
    status_code = 429
    retryable = True

    def __init__(self, retry_after: float | None = None) -> None:
        self.retry_after = retry_after
        if retry_after:
            super().__init__(f"Límite de peticiones alcanzado. Reintenta en {int(retry_after)} s")
        else:
            super().__init__("Límite de peticiones alcanzado")


class ServerError(HarmoniQError):
    retryable = True

    def __init__(self, status: int, detail: str | None = None) -> None:
        self.status_code = status
        super().__init__(detail and f"Error del servidor ({status}): {detail}"
                         or f"Error del servidor ({status})")


class UnexpectedStatus(HarmoniQError):
    def __init__(self, status: int, detail: str | None = None) -> None:
        self.status_code = status
        super().__init__(detail and f"HTTP {status}: {detail}" or f"HTTP {status}")


class TransportError(HarmoniQError):
    retryable = True

    def __init__(self, underlying: Exception) -> None:
        self.underlying = underlying
        super().__init__(f"Error de red: {underlying}")


class DecodingError(HarmoniQError):
    def __init__(self, detail: str) -> None:
        super().__init__(f"No se pudo leer la respuesta: {detail}")


HINTS: dict[type, str] = {
    InvalidAPIKey: "revisa que la key esté activa y completa (empieza con qk_live_ o qk_test_)",
    InsufficientCredits: "recarga créditos o reduce los disparos y los cúbits",
    Forbidden: "la credencial no cubre esta operación; revisa el espacio de trabajo",
    NotFound: "revisa el identificador y la URL base",
    InvalidRequest: "el servidor rechazó el cuerpo; revisa cúbits, disparos y servicio",
    RateLimited: "espera y reintenta; sube max_retries si es frecuente",
    ServerError: "fallo del servidor, reintentable",
    TransportError: "revisa la conexión y la URL base",
    DecodingError: "la respuesta cambió de forma; avisa al equipo de backend",
    MissingCredential: "usa harmoniq.connect(api_key=...) o harmoniq.sign_in(...)",
}


def hint_for(error: Exception) -> str:
    """Qué hacer ante este error, en una línea."""
    for kind, text in HINTS.items():
        if isinstance(error, kind):
            return text
    if isinstance(error, CircuitError):
        return "corrige el circuito antes de enviarlo"
    return "revisa el detalle del error"
