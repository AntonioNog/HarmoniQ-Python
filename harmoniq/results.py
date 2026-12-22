"""Opciones y resultado de una ejecución."""
from __future__ import annotations

from dataclasses import dataclass, field

from .counts import Counts
from .noise import NoiseModel

#: Servicios conocidos. El campo es texto libre: uno nuevo funciona sin
#: actualizar la librería.
CURIOSITY = "Curiosity"
DISCOVERY = "Discovery"
OPPORTUNITY = "Opportunity"

#: Computadoras de PlanQ, para `execute.circuit(..., computer=HOPPER)`.
HOPPER = "Hopper"
HERMANN = "Hermann"
HARRIET = "Harriet"


@dataclass
class RunOptions:
    """Parámetros de una ejecución. Los valores por omisión sirven casi siempre."""

    shots: int = 1024
    service: str | None = None
    basis: str = "Z"
    method: str = "auto"
    priority: str = "normal"
    seed: int | None = None
    temperature: float | None = None
    magnetic_field_stability: float | None = None
    laser_intensity_noise: float | None = None
    workspace_id: str | None = None
    #: Modelo de ruido del simulador local. El backend remoto lo ignora.
    noise: NoiseModel | None = None
    #: Si el circuito no mide nada, mide todos los cúbits antes de ejecutar.
    auto_measure: bool = True

    def resolved_noise(self) -> NoiseModel:
        """Modelo explícito, o el derivado de los parámetros físicos."""
        if self.noise is not None:
            return self.noise
        physical = (self.temperature is not None
                    or self.magnetic_field_stability is not None
                    or self.laser_intensity_noise is not None)
        if not physical:
            return NoiseModel.ideal()
        return NoiseModel.trapped_ion(
            temperature=self.temperature or 0.0,
            magnetic_field_stability=(self.magnetic_field_stability
                                      if self.magnetic_field_stability is not None else 1.0),
            laser_intensity_noise=self.laser_intensity_noise or 0.0,
        )


@dataclass
class RunResult:
    """Resultado de una ejecución."""

    counts: Counts
    status: str = "unknown"
    job_id: str | None = None
    measurement_basis: str | None = None
    timestamp: str | None = None
    system_info: dict = field(default_factory=dict)
    hardware_stats: dict = field(default_factory=dict)
    elapsed: float = 0.0

    @property
    def probabilities(self) -> dict[str, float]:
        """Frecuencia relativa de cada resultado medido."""
        return self.counts.probabilities

    @property
    def most_likely(self) -> str | None:
        """El resultado más frecuente de la ejecución."""
        return self.counts.most_likely

    def __str__(self) -> str:
        lines = [f"Estado: {self.status}"]
        if self.job_id:
            lines.append(f"Job: {self.job_id}")
        lines.append(self.counts.histogram())
        return "\n".join(lines)


@dataclass
class CreditQuote:
    """Costo estimado, sin cobrar."""

    raw: dict
    credits: float | None = None

    def __post_init__(self) -> None:
        if self.credits is None and isinstance(self.raw, dict):
            for key in ("credits", "cost", "estimated_credits", "total_credits"):
                value = self.raw.get(key)
                if isinstance(value, (int, float)):
                    self.credits = float(value)
                    break

    def __str__(self) -> str:
        return f"≈ {self.credits} créditos" if self.credits is not None else "costo no reportado"
