"""Conteos de medición y su análisis."""
from __future__ import annotations

import math
from collections.abc import Mapping


class Counts(Mapping):
    """Conteos de medición con el análisis ya incluido.

    Las claves son las cadenas de bits tal como las devuelve el motor; el
    índice 0 es el carácter de más a la izquierda.
    """

    def __init__(self, values: Mapping[str, int] | None = None) -> None:
        self._values = dict(values or {})

    # --- Mapping ------------------------------------------------------------

    def __getitem__(self, outcome: str) -> int:
        return self._values.get(outcome, 0)

    def __iter__(self):
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def __eq__(self, other) -> bool:
        if isinstance(other, Counts):
            return self._values == other._values
        return self._values == other

    # --- Básicos -------------------------------------------------------------

    @property
    def values_dict(self) -> dict[str, int]:
        """Los conteos como diccionario corriente."""
        return dict(self._values)

    @property
    def total(self) -> int:
        """Disparos contados en total."""
        return sum(self._values.values())

    @property
    def outcomes(self) -> list[str]:
        """Las cadenas de bits que sí aparecieron."""
        return list(self._values)

    @property
    def width(self) -> int:
        """Cuántos bits trae cada resultado."""
        return max((len(k) for k in self._values), default=0)

    @property
    def probabilities(self) -> dict[str, float]:
        """Frecuencia relativa de cada resultado."""
        total = self.total
        if total == 0:
            return {}
        return {k: v / total for k, v in self._values.items()}

    def probability(self, outcome: str) -> float:
        """Frecuencia relativa de un resultado; 0 si no salió nunca."""
        total = self.total
        return self[outcome] / total if total else 0.0

    @property
    def most_likely(self) -> str | None:
        """El resultado más frecuente; None si no hubo ninguno."""
        if not self._values:
            return None
        return max(sorted(self._values), key=lambda k: self._values[k])

    @property
    def ranked(self) -> list[tuple[str, int, float]]:
        """Resultados ordenados de mayor a menor frecuencia."""
        total = max(self.total, 1)
        ordered = sorted(self._values.items(), key=lambda kv: (-kv[1], kv[0]))
        return [(k, v, v / total) for k, v in ordered]

    # --- Análisis --------------------------------------------------------------

    def bit(self, index: int, outcome: str) -> int | None:
        """El valor (0 o 1) de una posición dentro de un resultado; None si no aplica."""
        if not 0 <= index < len(outcome):
            return None
        char = outcome[index]
        return 1 if char == "1" else (0 if char == "0" else None)

    def marginal(self, keeping: list[int]) -> "Counts":
        """Conteos reducidos a un subconjunto de posiciones de bit."""
        reduced: dict[str, int] = {}
        for outcome, count in self._values.items():
            if any(not 0 <= i < len(outcome) for i in keeping):
                continue
            key = "".join(outcome[i] for i in keeping)
            reduced[key] = reduced.get(key, 0) + count
        return Counts(reduced)

    def expectation_z(self, bit: int) -> float:
        """Valor esperado de Z: +1 para |0>, -1 para |1>."""
        total = self.total
        if total == 0:
            return 0.0
        acc = 0.0
        for outcome, count in self._values.items():
            value = self.bit(bit, outcome)
            if value is None:
                continue
            acc += count * (1 if value == 0 else -1)
        return acc / total

    @property
    def parity(self) -> float:
        """+1 si el número de unos es par, -1 si es impar."""
        total = self.total
        if total == 0:
            return 0.0
        acc = 0.0
        for outcome, count in self._values.items():
            acc += count * (1 if outcome.count("1") % 2 == 0 else -1)
        return acc / total

    @property
    def entropy(self) -> float:
        """Entropía de Shannon, en bits."""
        return -sum(p * math.log2(p) for p in self.probabilities.values() if p > 0)

    # --- Presentación -----------------------------------------------------------

    def histogram(self, width: int = 32) -> str:
        """Histograma de barras en texto, de mayor a menor frecuencia."""
        if not self._values:
            return "(sin resultados)"
        rows = self.ranked
        label_width = max(len(r[0]) for r in rows)
        peak = rows[0][2] or 1
        lines = []
        for outcome, count, probability in rows:
            filled = int((probability / peak) * width) if peak else 0
            bar = "█" * max(filled, 1 if count else 0)
            lines.append(f"{outcome.ljust(label_width)} │{bar} {probability * 100:5.1f}% ({count})")
        return "\n".join(lines)

    def __str__(self) -> str:
        return self.histogram()

    def __repr__(self) -> str:
        return f"Counts({self._values!r})"
