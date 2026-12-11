"""Reproduce la operación diaria con ventanas expansivas y calibración retrospectiva."""

import csv
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil
from pathlib import Path
from statistics import fmean

from .model import HISTORY_DAYS, Ridge, features


DAY = timedelta(days=1)
CALIBRATION_START = date(2012, 1, 1)
TEST_START = date(2012, 4, 1)
REFIT_DAYS = 28
ERROR_WINDOW = 90
NOMINAL_COVERAGE = 0.80
MAX_CAPACITY = 100_000
SOURCE = {
    "name": "Bike Sharing · UCI Machine Learning Repository",
    "url": "https://doi.org/10.24432/C5W894",
}


@dataclass(frozen=True)
class Observation:
    day: date
    count: int


def read_observations(path: Path) -> list[Observation]:
    records = []
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not {"dteday", "cnt"}.issubset(reader.fieldnames or []):
            raise ValueError("El CSV debe contener las columnas dteday y cnt.")
        for row in reader:
            try:
                record = Observation(date.fromisoformat(row["dteday"]), int(row["cnt"]))
                if record.count < 0:
                    raise ValueError
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Fecha o viajes inválidos en la fila {reader.line_num}.") from exc
            records.append(record)
    return records


@dataclass(frozen=True)
class Prediction:
    day: date
    point: int
    lower: int
    upper: int
    baseline: int
    actual: int | None
    trained_through: date
    calibration_count: int


def summarize(predictions: list[Prediction]) -> dict:
    observed = [p for p in predictions if p.actual is not None]
    if not observed:
        raise ValueError("La evaluación necesita al menos un día observado.")
    errors = [abs(p.actual - p.point) for p in observed]
    baseline_errors = [abs(p.actual - p.baseline) for p in observed]
    volume = sum(p.actual for p in observed)
    return {
        "count": len(observed),
        "mae": fmean(errors),
        "baseline_mae": fmean(baseline_errors),
        "wape": sum(errors) / volume if volume else None,
        "baseline_wape": sum(baseline_errors) / volume if volume else None,
        "coverage": fmean(p.lower <= p.actual <= p.upper for p in observed),
        "mean_width": fmean(p.upper - p.lower for p in observed),
    }


def interval_radius(errors: deque[int]) -> int:
    rank = min(len(errors), ceil((len(errors) + 1) * NOMINAL_COVERAGE))
    return sorted(errors)[rank - 1]


class Replay:
    def __init__(self, records: list[Observation]):
        if not records or records[0].day + HISTORY_DAYS * DAY >= CALIBRATION_START:
            raise ValueError("La serie debe incluir entrenamiento anterior a enero de 2012.")
        if any(b.day != a.day + DAY for a, b in zip(records, records[1:])):
            raise ValueError("Se necesita una serie diaria ordenada, sin huecos ni duplicados.")
        if records[-1].day < TEST_START:
            raise ValueError("La serie debe cubrir el comienzo de la prueba en abril de 2012.")
        self.first = records[0].day
        self.last = records[-1].day
        self.counts = tuple(record.count for record in records)
        self.predictions = self._run()
        self.evaluation = self._evaluate()

    def _run(self) -> dict[date, Prediction]:
        start = (CALIBRATION_START - self.first).days
        rows = [
            features(self.first + i * DAY, self.counts, i)
            for i in range(HISTORY_DAYS, start)
        ]
        targets = list(self.counts[HISTORY_DAYS:start])
        errors: deque[int] = deque(maxlen=ERROR_WINDOW)
        predictions = {}
        for i in range(start, len(self.counts) + 1):
            target_day = self.first + i * DAY
            if (i - start) % REFIT_DAYS == 0:
                model = Ridge.fit(rows, targets)
                trained_through = target_day - DAY
            row = features(target_day, self.counts, i)
            point = model.predict(row)
            actual = self.counts[i] if i < len(self.counts) else None
            if target_day >= TEST_START:
                radius = interval_radius(errors)
                predictions[target_day] = Prediction(
                    target_day, point, max(0, point - radius), point + radius,
                    self.counts[i - 7], actual, trained_through, len(errors),
                )
            # La observación del día recién entra en el siguiente ciclo.
            if actual is not None:
                errors.append(abs(actual - point))
                rows.append(row)
                targets.append(actual)
        return predictions

    def _evaluate(self) -> dict:
        observed = [p for p in self.predictions.values() if p.actual is not None]
        months = defaultdict(list)
        for p in observed:
            months[p.day.isoformat()[:7]].append(p)
        return {
            "split": {
                "train_start": self.first.isoformat(),
                "calibration_start": CALIBRATION_START.isoformat(),
                "test_start": TEST_START.isoformat(),
                "test_end": self.last.isoformat(),
            },
            "model": "Regresión ridge con rezagos",
            "baseline": "Mismo día de la semana anterior",
            "nominal_coverage": NOMINAL_COVERAGE,
            "metrics": summarize(observed),
            "monthly": [{"month": month, **summarize(group)} for month, group in months.items()],
            "bounds": {
                "first_cutoff": (TEST_START - DAY).isoformat(),
                "last_cutoff": self.last.isoformat(),
                "default_cutoff": self.last.isoformat(),
            },
            "source": SOURCE,
        }

    def forecast(self, cutoff: date, capacity: int | None = None) -> dict:
        if not TEST_START - DAY <= cutoff <= self.last:
            raise ValueError("La fecha de corte está fuera del período disponible.")
        if capacity is not None and not 0 <= capacity <= MAX_CAPACITY:
            raise ValueError(f"La capacidad debe estar entre 0 y {MAX_CAPACITY} viajes.")
        p = self.predictions[cutoff + DAY]
        capacity = p.point if capacity is None else capacity
        index = (cutoff - self.first).days
        return {
            "cutoff": cutoff.isoformat(),
            "date": p.day.isoformat(),
            "point": p.point,
            "lower": p.lower,
            "upper": p.upper,
            "baseline": p.baseline,
            "actual": p.actual,
            "trained_through": p.trained_through.isoformat(),
            "calibration_count": p.calibration_count,
            "history": [
                {"date": (self.first + i * DAY).isoformat(), "actual": self.counts[i]}
                for i in range(max(0, index - 20), index + 1)
            ],
            "decision": {
                "capacity": capacity,
                "gap_to_point": capacity - p.point,
                "shortage": max(0, p.actual - capacity) if p.actual is not None else None,
                "unused": max(0, capacity - p.actual) if p.actual is not None else None,
            },
        }
