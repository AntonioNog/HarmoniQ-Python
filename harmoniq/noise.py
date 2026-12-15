"""Modelo de ruido del simulador local."""
from __future__ import annotations

from dataclasses import dataclass


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


@dataclass
class TrappedIonCalibration:
    """Coeficientes que traducen parámetros físicos a probabilidades de error.

    Son valores de calibración, no constantes de la naturaleza: se ajustan
    comparando contra el hardware o el motor remoto.
    """

    dephasing_per_unit_instability: float = 0.05
    two_qubit_error_per_millikelvin: float = 0.002
    single_qubit_error_per_unit_laser_noise: float = 0.02
    amplitude_damping_per_gate: float = 0.0
    readout_error: float = 0.0


@dataclass
class NoiseModel:
    """Canales que se aplican por compuerta, a cada cúbit que toca."""

    depolarizing_single: float = 0.0
    depolarizing_two: float = 0.0
    dephasing: float = 0.0
    amplitude_damping: float = 0.0
    readout_error: float = 0.0

    def __post_init__(self) -> None:
        self.depolarizing_single = _clamp(self.depolarizing_single)
        self.depolarizing_two = _clamp(self.depolarizing_two)
        self.dephasing = _clamp(self.dephasing)
        self.amplitude_damping = _clamp(self.amplitude_damping)
        self.readout_error = _clamp(self.readout_error)

    @property
    def is_ideal(self) -> bool:
        """Cierto si no hay ningún canal activo."""
        return not (self.depolarizing_single or self.depolarizing_two
                    or self.dephasing or self.amplitude_damping or self.readout_error)

    @property
    def affects_evolution(self) -> bool:
        """Si cambia el estado, hay que usar matriz de densidad."""
        return bool(self.depolarizing_single or self.depolarizing_two
                    or self.dephasing or self.amplitude_damping)

    @classmethod
    def ideal(cls) -> "NoiseModel":
        """Modelo sin ruido: la evolución queda exacta."""
        return cls()

    @classmethod
    def trapped_ion(cls, temperature: float = 0.0,
                    magnetic_field_stability: float = 1.0,
                    laser_intensity_noise: float = 0.0,
                    calibration: TrappedIonCalibration | None = None) -> "NoiseModel":
        """Modelo derivado de los parámetros físicos de iones atrapados.

        La traducción es la convención de HarmoniQ, ajustable con
        `calibration`. No reproduce número por número el modelo de ningún
        backend remoto.
        """
        cal = calibration or TrappedIonCalibration()
        instability = max(0.0, 1.0 - magnetic_field_stability)
        return cls(
            depolarizing_single=max(0.0, laser_intensity_noise) * cal.single_qubit_error_per_unit_laser_noise,
            depolarizing_two=max(0.0, temperature) * cal.two_qubit_error_per_millikelvin,
            dephasing=instability * cal.dephasing_per_unit_instability,
            amplitude_damping=cal.amplitude_damping_per_gate,
            readout_error=cal.readout_error,
        )

    def __str__(self) -> str:
        if self.is_ideal:
            return "NoiseModel.ideal"
        parts = []
        if self.depolarizing_single:
            parts.append(f"despolarizante 1q {self.depolarizing_single:.4f}")
        if self.depolarizing_two:
            parts.append(f"despolarizante 2q {self.depolarizing_two:.4f}")
        if self.dephasing:
            parts.append(f"desfase {self.dephasing:.4f}")
        if self.amplitude_damping:
            parts.append(f"amortiguamiento {self.amplitude_damping:.4f}")
        if self.readout_error:
            parts.append(f"lectura {self.readout_error:.4f}")
        return " · ".join(parts)
