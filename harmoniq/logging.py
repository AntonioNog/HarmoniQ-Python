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
    level: LogLevel
    category: str
    message: str
    outcome: str = "neutral"
    details: list[tuple[str, str]] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.now)


class LogHandler:
    """Destino de los mensajes. Implementa el tuyo para tu sistema."""

    def log(self, event: LogEvent) -> None:  # pragma: no cover - interfaz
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
        pass


class MemoryLogger(LogHandler):
    """Guarda los sucesos para revisarlos o adjuntarlos a un reporte."""

    def __init__(self, level: LogLevel = LogLevel.TRACE) -> None:
        self.level = level
        self.events: list[LogEvent] = []

    def log(self, event: LogEvent) -> None:
        if self.level == LogLevel.SILENT or event.level > self.level:
            return
        self.events.append(event)

    def clear(self) -> None:
        self.events.clear()


# --- Atajos -------------------------------------------------------------------

def success(logger, category, message, details=None, level=LogLevel.INFO):
    logger.log(LogEvent(level, category, message, "success", details or []))


def failure(logger, category, message, details=None):
    logger.log(LogEvent(LogLevel.ERROR, category, message, "failure", details or []))


def warn(logger, category, message, details=None):
    logger.log(LogEvent(LogLevel.WARNING, category, message, "warning", details or []))


def note(logger, category, message, details=None, level=LogLevel.DEBUG):
    logger.log(LogEvent(level, category, message, "neutral", details or []))


def format_bytes(count: int) -> str:
    if count < 1024:
        return f"{count} B"
    kilobytes = count / 1024
    if kilobytes < 1024:
        return f"{kilobytes:.1f} KB"
    return f"{kilobytes / 1024:.1f} MB"


def format_duration(seconds: float) -> str:
    return f"{seconds * 1000:.0f} ms" if seconds < 1 else f"{seconds:.2f} s"
