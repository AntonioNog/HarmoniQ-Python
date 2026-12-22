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
    """Se pidió un circuito con cero cúbits."""

    def __init__(self) -> None:
        super().__init__("El circuito no tiene cúbits")


class WrongTargetCount(CircuitError):
    """La compuerta recibió un número de objetivos distinto del que admite."""

    def __init__(self, kind, expected: int, got: int) -> None:
        super().__init__(
            f"La compuerta {kind.value} espera {expected} objetivo(s) y recibió {got}"
        )


class WrongAngleCount(CircuitError):
    """La compuerta recibió un número de ángulos distinto del que admite."""

    def __init__(self, kind, expected: int, got: int) -> None:
        super().__init__(
            f"La compuerta {kind.value} espera {expected} ángulo(s) y recibió {got}"
        )


class RepeatedQubit(CircuitError):
    """La compuerta repite un cúbit entre objetivos y controles."""

    def __init__(self, kind) -> None:
        super().__init__(
            f"La compuerta {kind.value} repite un cúbit entre objetivos y controles"
        )


class UnsupportedInQASM(CircuitError):
    """La compuerta no tiene equivalente en OpenQASM 2.0; en HQC sí."""

    def __init__(self, kind) -> None:
        super().__init__(
            f"La compuerta {kind.value} no tiene equivalente en OpenQASM 2.0; "
            "usa HQC, el formato nativo, que no pierde nada"
        )


class UnsupportedInSimulator(CircuitError):
    """El simulador local todavía no implementa esa compuerta."""

    def __init__(self, kind) -> None:
        super().__init__(
            f"El simulador local todavía no implementa la compuerta {kind.value}"
        )


class TooManyQubits(CircuitError):
    """El circuito excede los cúbits que admite el simulador local."""

    def __init__(self, count: int, maximum: int) -> None:
        self.count, self.maximum = count, maximum
        super().__init__(
            f"El simulador local admite hasta {maximum} cúbits y el circuito tiene {count}"
        )


class MissingCircuitData(CircuitError):
    """La respuesta del servidor no trae las compuertas del circuito."""

    def __init__(self) -> None:
        super().__init__(
            "La respuesta no trae las compuertas del circuito; "
            "revisa que el endpoint las devuelva"
        )


# --- Red y credenciales ------------------------------------------------------

class MissingCredential(HarmoniQError):
    """No se dio credencial: falta configure, connect o sign_in."""

    def __init__(self) -> None:
        super().__init__(
            "Falta credencial: usa harmoniq.configure(api_key=...), la variable "
            "HARMONIQ_API_KEY, harmoniq.connect(api_key=...) o harmoniq.sign_in(...)"
        )


class InvalidAPIKey(HarmoniQError):
    """El servidor rechazó la API key: inactiva, mal copiada o revocada."""

    status_code = 401

    def __init__(self) -> None:
        super().__init__("La API key fue rechazada. Revisa que esté activa y bien copiada")


class Forbidden(HarmoniQError):
    """La credencial es válida pero no cubre esta operación."""

    status_code = 403

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or "La credencial no tiene permiso para esta operación")


class InsufficientCredits(HarmoniQError):
    """No hay saldo para ejecutar lo que se pidió."""

    status_code = 400

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or "Saldo insuficiente para ejecutar la simulación")


class NotFound(HarmoniQError):
    """El recurso no existe: identificador o URL base equivocados."""

    status_code = 404

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or "El recurso no existe")


class InvalidRequest(HarmoniQError):
    """El servidor rechazó el cuerpo de la petición."""

    status_code = 400

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or "El servidor rechazó la petición")


class RateLimited(HarmoniQError):
    """Se alcanzó el límite de peticiones; trae el tiempo de espera si el servidor lo indicó."""

    status_code = 429
    retryable = True

    def __init__(self, retry_after: float | None = None) -> None:
        self.retry_after = retry_after
        if retry_after:
            super().__init__(f"Límite de peticiones alcanzado. Reintenta en {int(retry_after)} s")
        else:
            super().__init__("Límite de peticiones alcanzado")


class ServerError(HarmoniQError):
    """Fallo del lado del servidor, de los que vale la pena reintentar."""

    retryable = True

    def __init__(self, status: int, detail: str | None = None) -> None:
        self.status_code = status
        super().__init__(detail and f"Error del servidor ({status}): {detail}"
                         or f"Error del servidor ({status})")


class UnexpectedStatus(HarmoniQError):
    """El servidor respondió con un estado que la librería no esperaba."""

    def __init__(self, status: int, detail: str | None = None) -> None:
        self.status_code = status
        super().__init__(detail and f"HTTP {status}: {detail}" or f"HTTP {status}")


class TransportError(HarmoniQError):
    """No se pudo llegar al servidor; envuelve el error de red original."""

    retryable = True

    def __init__(self, underlying: Exception) -> None:
        self.underlying = underlying
        super().__init__(f"Error de red: {underlying}")


class DecodingError(HarmoniQError):
    """Llegó respuesta pero no se pudo interpretar: cambió de forma."""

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
