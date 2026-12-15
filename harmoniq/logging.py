"""Registro: saber qué pasa, con errores accionables."""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum


class LogLevel(IntEnum):
    """Cada nivel incluye los anteriores."""

    SILENT = 0
    ERROR = 1
    WARNING = 2
    INFO = 3
    DEBUG = 4
    TRACE = 5


SYMBOLS = {"success": "✓", "failure": "✗", "warning": "!", "neutral": "·"}


@dataclass
class LogEvent:
    """Un suceso del registro: nivel, categoría, mensaje y detalles alineados."""

    level: LogLevel
    category: str
    message: str
    outcome: str = "neutral"
    details: list[tuple[str, str]] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.now)


class LogHandler:
    """Destino de los mensajes. Implementa el tuyo para tu sistema."""

    def log(self, event: LogEvent) -> None:  # pragma: no cover - interfaz
        """Recibe un suceso. Este es el método que implementa tu destino."""
        raise NotImplementedError


class ConsoleLogger(LogHandler):
    """Imprime en consola, alineado y legible."""

    def __init__(self, level: LogLevel = LogLevel.INFO, prefix: str = "HarmoniQ",
                 shows_timestamp: bool = True, stream=None) -> None:
        self.level = level
        self.prefix = prefix
        self.shows_timestamp = shows_timestamp
        self.stream = stream or sys.stdout

    def log(self, event: LogEvent) -> None:
        """Imprime el suceso si su nivel entra en el configurado."""
        if self.level == LogLevel.SILENT or event.level > self.level:
            return
        head = self.prefix
        if self.shows_timestamp:
            head += " " + event.timestamp.strftime("%H:%M:%S.%f")[:-3]
        category = event.category.ljust(11)
        print(f"{head} {SYMBOLS[event.outcome]} {category} {event.message}", file=self.stream)
        if not event.details:
            return
        width = max(len(k) for k, _ in event.details)
        for key, value in event.details:
            print(f"    {key.ljust(width)}  {value}", file=self.stream)


class SilentLogger(LogHandler):
    """No imprime nada."""

    def log(self, event: LogEvent) -> None:
        """Descarta el suceso."""
        pass


class MemoryLogger(LogHandler):
    """Guarda los sucesos para revisarlos o adjuntarlos a un reporte."""

    def __init__(self, level: LogLevel = LogLevel.TRACE) -> None:
        self.level = level
        self.events: list[LogEvent] = []

    def log(self, event: LogEvent) -> None:
        """Guarda el suceso en `events` si su nivel entra en el configurado."""
        if self.level == LogLevel.SILENT or event.level > self.level:
            return
        self.events.append(event)

    def clear(self) -> None:
        """Vacía los sucesos guardados."""
        self.events.clear()


# --- Atajos -------------------------------------------------------------------

def success(logger, category, message, details=None, level=LogLevel.INFO):
    """Registra algo que salió bien."""
    logger.log(LogEvent(level, category, message, "success", details or []))


def failure(logger, category, message, details=None):
    """Registra un fallo, siempre en nivel ERROR."""
    logger.log(LogEvent(LogLevel.ERROR, category, message, "failure", details or []))


def warn(logger, category, message, details=None):
    """Registra una advertencia: no detuvo nada, pero conviene mirarla."""
    logger.log(LogEvent(LogLevel.WARNING, category, message, "warning", details or []))


def note(logger, category, message, details=None, level=LogLevel.DEBUG):
    """Registra una nota neutra de seguimiento."""
    logger.log(LogEvent(level, category, message, "neutral", details or []))


def format_bytes(count: int) -> str:
    """Un tamaño en bytes como texto legible: B, KB o MB."""
    if count < 1024:
        return f"{count} B"
    kilobytes = count / 1024
    if kilobytes < 1024:
        return f"{kilobytes:.1f} KB"
    return f"{kilobytes / 1024:.1f} MB"


def format_duration(seconds: float) -> str:
    """Una duración en segundos como texto legible: ms o s."""
    return f"{seconds * 1000:.0f} ms" if seconds < 1 else f"{seconds:.2f} s"
