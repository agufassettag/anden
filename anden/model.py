"""Modelo ridge para series diarias. Las variables sólo leen observaciones previas."""

from dataclasses import dataclass
from datetime import date
from math import cos, fsum, pi, sin, sqrt
from statistics import fmean
from typing import Sequence


HISTORY_DAYS = 28
RIDGE_PENALTY = 12.0


def features(target: date, counts: Sequence[int], position: int) -> tuple[float, ...]:
    if position < HISTORY_DAYS or position > len(counts):
        raise ValueError("Se necesitan al menos 28 observaciones anteriores.")
    weekday = target.weekday()
    annual_phase = 2 * pi * (target.timetuple().tm_yday - 1) / 365.25
    weekly_phase = 2 * pi * weekday / 7
    return (
        counts[position - 1],
        counts[position - 7],
        fmean(counts[position - 7 : position]),
        fmean(counts[position - 28 : position]),
        fmean(counts[position - offset] for offset in (7, 14, 21, 28)),
        float(weekday >= 5),
        sin(weekly_phase),
        cos(weekly_phase),
        sin(annual_phase),
        cos(annual_phase),
    )


def solve_positive_definite(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Factorización de Cholesky. La penalización hace al sistema definido positivo."""
    size = len(rhs)
    lower = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for j in range(i + 1):
            value = matrix[i][j] - fsum(lower[i][k] * lower[j][k] for k in range(j))
            lower[i][j] = sqrt(value) if i == j else value / lower[j][j]
    intermediate = [0.0] * size
    for i in range(size):
        product = fsum(lower[i][k] * intermediate[k] for k in range(i))
        intermediate[i] = (rhs[i] - product) / lower[i][i]
    weights = [0.0] * size
    for i in reversed(range(size)):
        product = fsum(lower[k][i] * weights[k] for k in range(i + 1, size))
        weights[i] = (intermediate[i] - product) / lower[i][i]
    return weights


@dataclass(frozen=True)
class Ridge:
    means: tuple[float, ...]
    scales: tuple[float, ...]
    weights: tuple[float, ...]
    intercept: float

    @classmethod
    def fit(cls, rows: Sequence[Sequence[float]], targets: Sequence[int]) -> "Ridge":
        if not rows or len(rows) != len(targets):
            raise ValueError("Las variables y los objetivos deben estar alineados.")
        columns = tuple(zip(*rows, strict=True))
        means = tuple(fmean(column) for column in columns)
        scales = tuple(
            sqrt(fmean((value - mean) ** 2 for value in column)) or 1.0
            for column, mean in zip(columns, means)
        )
        standardized = [
            tuple((value - mean) / scale for value in column)
            for column, mean, scale in zip(columns, means, scales)
        ]
        gram = [
            [fsum(a * b for a, b in zip(left, right)) for right in standardized]
            for left in standardized
        ]
        for i in range(len(gram)):
            gram[i][i] += RIDGE_PENALTY
        intercept = fmean(targets)
        rhs = [fsum(x * (y - intercept) for x, y in zip(column, targets))
               for column in standardized]
        return cls(means, scales, tuple(solve_positive_definite(gram, rhs)), intercept)

    def predict(self, row: Sequence[float]) -> int:
        value = self.intercept + fsum(
            weight * (x - mean) / scale
            for weight, x, mean, scale in zip(self.weights, row, self.means, self.scales, strict=True)
        )
        return max(0, round(value))
