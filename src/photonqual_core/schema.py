"""Immutable, typed evidence ontology for photonic qualification and change review.

Designed around traceable lineage from design/PDK revision through wafer/lot,
package/process configuration, stress run, setup/calibration, censored
measurements, physical failure analysis, and requirement clauses (e.g. JEDEC
JESD264, OIF CPO/ELSFP, Telcordia GR-468, or customer-specific acceptance specs).

IMPORTANT: This schema records structure and provenance. It does not assert
compliance with any normative standard or issue a qualification certificate.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


SUPPORTED_METRICS: dict[str, tuple[str, ...]] = {
    "insertion_loss": ("dB",),
    "return_loss": ("dB",),
    "optical_power": ("dBm", "mW"),
    "laser_bias_current": ("mA",),
    "dark_current": ("nA", "uA"),
    "wavelength_shift": ("nm", "pm"),
    "heater_power": ("mW",),
    "ber_pre_fec": ("ratio",),
    "wire_bond_pull_force": ("gf", "cN"),
    "die_shear_force": ("gf", "kgf", "N"),
}

ALLOWED_STAGES = ("pre", "interim", "post")
ALLOWED_CENSORING = ("exact", "right_censored", "left_censored", "interval")


@dataclass(frozen=True)
class Configuration:
    """Named product, material, or process configuration under comparison."""

    config_id: str
    role: str  # "baseline" or "changed"
    adhesive: str
    cure_recipe: str
    package_drawing: str
    pdk_revision: str = ""
    design_revision: str = ""
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.config_id.strip():
            raise ValueError("config_id cannot be empty")
        if self.role not in ("baseline", "changed"):
            raise ValueError("Configuration role must be 'baseline' or 'changed'")


@dataclass(frozen=True)
class Sample:
    """Physical test unit with explicit wafer/lot and rework lineage."""

    sample_id: str
    parent_assembly_id: str
    lot_id: str
    config_id: str
    wafer_id: str = ""
    die_id: str = ""
    history: str = ""
    reworked: bool = False


@dataclass(frozen=True)
class StressRun:
    """Environmental or operational stress cell metadata."""

    stress_run_id: str
    config_id: str
    protocol_revision: str
    stress_type: str  # e.g., "damp_heat_85_85", "temp_cycle", "htol", "optical_aging"
    checkpoint_unit: str  # e.g., "hours", "cycles"
    temperature_c: float | None = None
    humidity_rh: float | None = None
    optical_power_dbm: float | None = None


@dataclass(frozen=True)
class CalibrationRecord:
    """Instrument calibration record with traceability and expiration metadata."""

    calibration_id: str
    setup_id: str
    instrument_model: str
    calibrated_at: str  # ISO-8601 UTC timestamp
    expires_at: str  # ISO-8601 UTC timestamp
    uncertainty_db: float | None = None
    traceability_ref: str = ""


@dataclass(frozen=True)
class FailureAnalysisRecord:
    """Physical failure analysis (SEM, TEM, CSAM, cross-section, optical microscopy)."""

    fa_id: str
    sample_id: str
    method: str  # e.g., "SEM", "TEM", "CSAM", "cross_section", "EDX"
    observed_mechanism: str
    artifact_sha256: str = ""
    reviewer: str = ""
    notes: str = ""


@dataclass(frozen=True)
class RequirementClause:
    """Traceable qualification requirement clause (standard or customer spec)."""

    clause_id: str
    standard_ref: str  # e.g., "JESD264-change-traceability", "CUSTOMER-SPEC-REV2"
    title: str
    description: str
    metric: str = "insertion_loss"
    max_delta_abs: float | None = None
    min_value: float | None = None
    min_independent_lots: int = 3
    min_samples_per_config: int = 11
    require_calibration: bool = True
    require_matched_setup: bool = True


@dataclass(frozen=True)
class Case:
    """Top-level qualification or process-change review case."""

    case_id: str
    revision_id: str
    product_family: str
    intended_decision: str
    configurations: tuple[Configuration, ...]
    samples: tuple[Sample, ...]
    stress_runs: tuple[StressRun, ...]
    setup_ids: tuple[str, ...]
    calibration_records: tuple[CalibrationRecord, ...] = ()
    failure_analyses: tuple[FailureAnalysisRecord, ...] = ()
    requirements: tuple[RequirementClause, ...] = ()
    synthetic: bool = True
    standard_basis: str = "Custom / JESD264-aligned schema (not a normative certification)"

    def __post_init__(self) -> None:
        for records, key in (
            (self.configurations, "config_id"),
            (self.samples, "sample_id"),
            (self.stress_runs, "stress_run_id"),
            (self.calibration_records, "calibration_id"),
            (self.failure_analyses, "fa_id"),
            (self.requirements, "clause_id"),
        ):
            ids = [getattr(record, key) for record in records]
            if any(not str(value).strip() for value in ids) or len(ids) != len(set(ids)):
                raise ValueError(f"Empty or duplicate {key}")

        configs = {c.config_id for c in self.configurations}
        if any(s.config_id not in configs for s in self.samples):
            raise ValueError("Unknown sample configuration")
        if any(r.config_id not in configs for r in self.stress_runs):
            raise ValueError("Unknown stress-run configuration")

        sample_ids = {s.sample_id for s in self.samples}
        if any(fa.sample_id not in sample_ids for fa in self.failure_analyses):
            raise ValueError("FailureAnalysisRecord references unknown sample_id")

        roles = {c.role for c in self.configurations}
        if "baseline" not in roles:
            raise ValueError("Case must define at least one 'baseline' configuration")

    @property
    def calibration_ids(self) -> tuple[str, ...]:
        return tuple(c.calibration_id for c in self.calibration_records)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Case":
        return cls(
            case_id=data["case_id"],
            revision_id=str(data["revision_id"]),
            product_family=data["product_family"],
            intended_decision=data["intended_decision"],
            configurations=tuple(Configuration(**c) for c in data["configurations"]),
            samples=tuple(Sample(**s) for s in data["samples"]),
            stress_runs=tuple(StressRun(**r) for r in data["stress_runs"]),
            setup_ids=tuple(data["setup_ids"]),
            calibration_records=tuple(
                CalibrationRecord(**c) for c in data.get("calibration_records", [])
            ),
            failure_analyses=tuple(
                FailureAnalysisRecord(**f) for f in data.get("failure_analyses", [])
            ),
            requirements=tuple(
                RequirementClause(**q) for q in data.get("requirements", [])
            ),
            synthetic=bool(data.get("synthetic", True)),
            standard_basis=data.get(
                "standard_basis",
                "Custom / JESD264-aligned schema (not a normative certification)",
            ),
        )

    @classmethod
    def from_json_file(cls, path: str | Path) -> "Case":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(raw)


@dataclass(frozen=True)
class Measurement:
    """Single validated measurement row with immutable source-file provenance."""

    measurement_id: str
    sample_id: str
    channel_id: str
    lot_id: str
    config_id: str
    stress_run_id: str
    stage: str
    checkpoint: float
    metric: str
    value: float
    unit: str
    measured_at: datetime
    setup_id: str
    calibration_id: str
    source_file_id: str
    source_row: int
    revision_id: str
    censoring: str = "exact"
    exclusion_reason: str = ""


@dataclass(frozen=True)
class AuditFinding:
    """Explicit gap, confounder, or statistical guardrail surfaced during audit."""

    code: str
    severity: str  # "blocker", "warning", "info"
    clause_id: str
    summary: str
    detail: str
    evidence_ids: tuple[str, ...] = field(default_factory=tuple)
    recommended_action: str = ""
