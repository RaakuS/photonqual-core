"""Strict, atomic CSV ingestion with SHA-256 provenance and zero silent coercion.

Extends the original photonproof-prototype import contract to support multiple
photonic metrics, explicit censoring status, and optional exclusion tracking while
preserving full backward compatibility with the 14-column fixed template.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .schema import (
    ALLOWED_CENSORING,
    ALLOWED_STAGES,
    SUPPORTED_METRICS,
    Case,
    Measurement,
)

CORE_COLUMNS = (
    "measurement_id",
    "sample_id",
    "channel_id",
    "lot_id",
    "config_id",
    "stress_run_id",
    "stage",
    "checkpoint",
    "metric",
    "value",
    "unit",
    "measured_at",
    "setup_id",
    "calibration_id",
)

EXTENDED_COLUMNS = CORE_COLUMNS + ("censoring", "exclusion_reason")


@dataclass(frozen=True)
class RowError:
    source_row: int
    reason: str


@dataclass(frozen=True)
class ImportPreview:
    source_file_id: str
    original_bytes: bytes
    measurements: tuple[Measurement, ...]
    errors: tuple[RowError, ...]

    @property
    def accepted(self) -> bool:
        return bool(self.measurements) and not self.errors

    def validated_batch(self) -> tuple[Measurement, ...]:
        if not self.accepted:
            raise ValueError("Batch rejected; fix every error before importing")
        return self.measurements


def validate_import(raw_bytes: bytes, case: Case) -> ImportPreview:
    """Atomically validate a measurement CSV against a registered Case.

    Any structural, lineage, unit, or numeric error marks the entire batch as
    rejected (`accepted == False`) so partial corrupt records cannot silently
    enter reliability inference.
    """
    source_id = hashlib.sha256(raw_bytes).hexdigest()
    measurements: list[Measurement] = []
    errors: list[RowError] = []

    def _result() -> ImportPreview:
        return ImportPreview(source_id, raw_bytes, tuple(measurements), tuple(errors))

    try:
        content = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        errors.append(RowError(1, "Expected UTF-8 encoded CSV"))
        return _result()

    reader = csv.DictReader(io.StringIO(content, newline=""), strict=True)
    samples = {s.sample_id: s for s in case.samples}
    runs = {r.stress_run_id: r for r in case.stress_runs}
    valid_cals = set(case.calibration_ids)
    seen_ids: set[str] = set()

    try:
        header = tuple(reader.fieldnames or ())
        if header not in (CORE_COLUMNS, EXTENDED_COLUMNS):
            errors.append(
                RowError(
                    1,
                    "Header must exactly match either the 14-column core template "
                    "or 16-column extended template (with censoring, exclusion_reason)",
                )
            )
            return _result()

        is_extended = header == EXTENDED_COLUMNS

        while True:
            row_number = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                break
            try:
                if None in row or any(v is None for v in row.values()):
                    raise ValueError("Incorrect number of columns")

                cleaned = {k: v.strip() for k, v in row.items()}
                optional_fields = {"calibration_id", "censoring", "exclusion_reason"}
                if any(not v for k, v in cleaned.items() if k not in optional_fields):
                    raise ValueError("Required field is empty")

                mid = cleaned["measurement_id"]
                if mid in seen_ids:
                    raise ValueError(f"Duplicate measurement_id '{mid}'; entire batch rejected")
                seen_ids.add(mid)

                sample = samples.get(cleaned["sample_id"])
                if sample is None:
                    raise ValueError(f"Unknown sample_id '{cleaned['sample_id']}'")
                if (cleaned["lot_id"], cleaned["config_id"]) != (sample.lot_id, sample.config_id):
                    raise ValueError("Sample lot_id/config_id does not match registered case lineage")

                run = runs.get(cleaned["stress_run_id"])
                if run is None or run.config_id != sample.config_id:
                    raise ValueError("Unknown or configuration-mismatched stress_run_id")

                if cleaned["setup_id"] not in case.setup_ids:
                    raise ValueError(f"Unknown setup_id '{cleaned['setup_id']}'")

                cal_id = cleaned["calibration_id"]
                if cal_id and cal_id not in valid_cals:
                    raise ValueError(f"Unknown calibration_id '{cal_id}'")

                stage = cleaned["stage"]
                if stage not in ALLOWED_STAGES:
                    raise ValueError(f"Stage must be one of {ALLOWED_STAGES}")

                metric = cleaned["metric"]
                unit = cleaned["unit"]
                allowed_units = SUPPORTED_METRICS.get(metric)
                if allowed_units is None:
                    raise ValueError(f"Unsupported metric '{metric}'")
                if unit not in allowed_units:
                    raise ValueError(
                        f"Unit '{unit}' is invalid for metric '{metric}' (expected {allowed_units})"
                    )

                value = float(cleaned["value"])
                checkpoint = float(cleaned["checkpoint"])
                if not math.isfinite(value) or not math.isfinite(checkpoint) or checkpoint < 0:
                    raise ValueError("Numeric values must be finite and checkpoint >= 0")

                timestamp = datetime.fromisoformat(cleaned["measured_at"].replace("Z", "+00:00"))
                if timestamp.tzinfo is None:
                    raise ValueError("measured_at timestamp must include an explicit timezone")

                censoring = (cleaned.get("censoring") or "exact") if is_extended else "exact"
                if censoring not in ALLOWED_CENSORING:
                    raise ValueError(f"censoring must be one of {ALLOWED_CENSORING}")
                exclusion_reason = cleaned.get("exclusion_reason", "") if is_extended else ""

                measurements.append(
                    Measurement(
                        measurement_id=mid,
                        sample_id=cleaned["sample_id"],
                        channel_id=cleaned["channel_id"],
                        lot_id=cleaned["lot_id"],
                        config_id=cleaned["config_id"],
                        stress_run_id=cleaned["stress_run_id"],
                        stage=stage,
                        checkpoint=checkpoint,
                        metric=metric,
                        value=value,
                        unit=unit,
                        measured_at=timestamp,
                        setup_id=cleaned["setup_id"],
                        calibration_id=cal_id,
                        source_file_id=source_id,
                        source_row=row_number,
                        revision_id=case.revision_id,
                        censoring=censoring,
                        exclusion_reason=exclusion_reason,
                    )
                )
            except (ValueError, OverflowError) as exc:
                errors.append(RowError(row_number, str(exc)))
    except csv.Error as exc:
        errors.append(RowError(reader.line_num, f"Malformed CSV: {exc}"))

    if not measurements and not errors:
        errors.append(RowError(2, "CSV contains no observations"))

    return _result()


def validate_csv_file(csv_path: str | Path, case: Case) -> ImportPreview:
    """Convenience wrapper to read raw file bytes and preserve exact SHA-256 hash."""
    return validate_import(Path(csv_path).read_bytes(), case)
