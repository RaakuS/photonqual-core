"""Deterministic change-review analysis, pairing, and confounding detection.

Separates true paired within-(sample, channel) degradation from measurement
confounders (station/setup switches, missing or expired calibration, lot
pseudoreplication, and unrecorded exclusions).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from statistics import mean, median
from typing import Iterable

from .schema import AuditFinding, Case, Measurement


@dataclass(frozen=True)
class PairedDelta:
    """Within-unit paired pre-to-post shift for a single (sample, channel, metric)."""

    config_id: str
    lot_id: str
    sample_id: str
    channel_id: str
    metric: str
    unit: str
    pre_measurement_id: str
    post_measurement_id: str
    pre_checkpoint: float
    post_checkpoint: float
    pre_value: float
    post_value: float
    delta: float
    pre_setup_id: str
    post_setup_id: str
    pre_calibration_id: str
    post_calibration_id: str
    setup_changed: bool
    calibration_missing: bool
    calibration_expired: bool


@dataclass(frozen=True)
class ConfigCoverage:
    """Distinct lineage counts per configuration (guards against pseudoreplication)."""

    config_id: str
    role: str
    observation_count: int
    distinct_samples: int
    distinct_channels: int
    distinct_lots: int
    distinct_wafers: int
    paired_channel_count: int
    missing_calibration_count: int
    setup_switch_count: int
    mean_delta: float | None
    median_delta: float | None
    max_abs_delta: float | None


def _parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


DESTRUCTIVE_METRICS = frozenset({"wire_bond_pull_force", "die_shear_force"})


def compute_paired_deltas(
    measurements: Iterable[Measurement],
    case: Case,
) -> tuple[tuple[PairedDelta, ...], tuple[AuditFinding, ...]]:
    """Pair pre and final post measurements per (sample_id, channel_id, metric).

    Flags unpaired observations, setup switches between pre and post, missing
    calibration references, and measurements taken outside calibration validity.
    Destructive mechanical metrics (wire pull, die shear) are evaluated at their
    terminal pull stage rather than requiring non-destructive pre/post pairs.
    """
    cals = {c.calibration_id: c for c in case.calibration_records}
    grouped: dict[tuple[str, str, str], list[Measurement]] = defaultdict(list)
    active_measurements = [m for m in measurements if not m.exclusion_reason]

    for m in active_measurements:
        grouped[(m.sample_id, m.channel_id, m.metric)].append(m)

    deltas: list[PairedDelta] = []
    findings: list[AuditFinding] = []

    for (sample_id, channel_id, metric), rows in sorted(grouped.items()):
        if metric in DESTRUCTIVE_METRICS:
            for r in rows:
                if not r.calibration_id:
                    findings.append(
                        AuditFinding(
                            code="MISSING_CALIBRATION",
                            severity="blocker",
                            clause_id="METROLOGY-CAL",
                            summary=f"Missing calibration_id on destructive test {sample_id}/{channel_id} ({r.measurement_id})",
                            detail="Uncalibrated pull/shear measurements cannot support mechanical acceptance.",
                            evidence_ids=(r.measurement_id,),
                            recommended_action="Attach pull-tester calibration certificate.",
                        )
                    )
            continue

        pre_rows = sorted(
            [r for r in rows if r.stage == "pre"], key=lambda x: (x.checkpoint, x.measured_at)
        )
        post_rows = sorted(
            [r for r in rows if r.stage == "post"], key=lambda x: (x.checkpoint, x.measured_at)
        )

        if not pre_rows or not post_rows:
            findings.append(
                AuditFinding(
                    code="UNPAIRED_CHANNEL",
                    severity="warning",
                    clause_id="LINEAGE-PAIRING",
                    summary=f"Unpaired {metric} series for {sample_id}/{channel_id}",
                    detail=(
                        f"Found {len(pre_rows)} pre and {len(post_rows)} post rows; "
                        "cannot compute within-channel delta without both endpoints."
                    ),
                    evidence_ids=tuple(r.measurement_id for r in rows),
                    recommended_action="Import the missing pre-stress or post-stress measurement record.",
                )
            )
            continue

        pre = pre_rows[0]
        post = post_rows[-1]
        if pre.unit != post.unit:
            findings.append(
                AuditFinding(
                    code="UNIT_MISMATCH_PAIR",
                    severity="blocker",
                    clause_id="LINEAGE-UNITS",
                    summary=f"Unit mismatch between pre ({pre.unit}) and post ({post.unit}) on {sample_id}/{channel_id}",
                    detail="Paired delta blocked because endpoints do not share a common physical unit.",
                    evidence_ids=(pre.measurement_id, post.measurement_id),
                    recommended_action="Normalize units before re-running change comparison.",
                )
            )
            continue

        setup_changed = pre.setup_id != post.setup_id
        cal_missing = (not pre.calibration_id) or (not post.calibration_id)
        cal_expired = False

        for m in (pre, post):
            if m.calibration_id and m.calibration_id in cals:
                cal = cals[m.calibration_id]
                if m.measured_at > _parse_iso(cal.expires_at) or m.measured_at < _parse_iso(
                    cal.calibrated_at
                ):
                    cal_expired = True
                    findings.append(
                        AuditFinding(
                            code="CALIBRATION_OUT_OF_WINDOW",
                            severity="blocker",
                            clause_id="METROLOGY-CAL",
                            summary=f"Measurement {m.measurement_id} falls outside calibration window of {cal.calibration_id}",
                            detail=(
                                f"Measured at {m.measured_at.isoformat()}, calibration valid "
                                f"{cal.calibrated_at} to {cal.expires_at}."
                            ),
                            evidence_ids=(m.measurement_id,),
                            recommended_action="Attach valid calibration certificate or re-measure with calibrated station.",
                        )
                    )

        deltas.append(
            PairedDelta(
                config_id=pre.config_id,
                lot_id=pre.lot_id,
                sample_id=sample_id,
                channel_id=channel_id,
                metric=metric,
                unit=pre.unit,
                pre_measurement_id=pre.measurement_id,
                post_measurement_id=post.measurement_id,
                pre_checkpoint=pre.checkpoint,
                post_checkpoint=post.checkpoint,
                pre_value=pre.value,
                post_value=post.value,
                delta=round(post.value - pre.value, 6),
                pre_setup_id=pre.setup_id,
                post_setup_id=post.setup_id,
                pre_calibration_id=pre.calibration_id,
                post_calibration_id=post.calibration_id,
                setup_changed=setup_changed,
                calibration_missing=cal_missing,
                calibration_expired=cal_expired,
            )
        )

        if setup_changed:
            findings.append(
                AuditFinding(
                    code="SETUP_CONFOUNDER",
                    severity="blocker",
                    clause_id="METROLOGY-SETUP",
                    summary=f"Station switched ({pre.setup_id} -> {post.setup_id}) on {sample_id}/{channel_id}",
                    detail=(
                        f"Observed delta ({post.value - pre.value:+.3f} {pre.unit}) is confounded "
                        "with a measurement station change; station offset cannot be separated from physical drift."
                    ),
                    evidence_ids=(pre.measurement_id, post.measurement_id),
                    recommended_action=(
                        "Run a golden-reference cross-station correlation check between "
                        f"{pre.setup_id} and {post.setup_id} or re-measure on {pre.setup_id}."
                    ),
                )
            )

        if cal_missing:
            missing_ids = tuple(m.measurement_id for m in (pre, post) if not m.calibration_id)
            findings.append(
                AuditFinding(
                    code="MISSING_CALIBRATION",
                    severity="blocker",
                    clause_id="METROLOGY-CAL",
                    summary=f"Missing calibration_id on {sample_id}/{channel_id} ({', '.join(missing_ids)})",
                    detail="Uncalibrated optical measurements cannot substantiate sub-dB change equivalence.",
                    evidence_ids=missing_ids,
                    recommended_action="Link instrument calibration certificate or repeat measurement on calibrated station.",
                )
            )

    return tuple(deltas), tuple(findings)


def summarize_coverage(
    measurements: Iterable[Measurement],
    deltas: Iterable[PairedDelta],
    case: Case,
) -> tuple[ConfigCoverage, ...]:
    """Compute distinct sample, channel, wafer, and lot counts per configuration."""
    sample_map = {s.sample_id: s for s in case.samples}
    m_by_cfg: dict[str, list[Measurement]] = defaultdict(list)
    d_by_cfg: dict[str, list[PairedDelta]] = defaultdict(list)

    for m in measurements:
        if not m.exclusion_reason:
            m_by_cfg[m.config_id].append(m)
    for d in deltas:
        d_by_cfg[d.config_id].append(d)

    summaries: list[ConfigCoverage] = []
    for cfg in case.configurations:
        rows = m_by_cfg.get(cfg.config_id, [])
        cfg_deltas = d_by_cfg.get(cfg.config_id, [])
        distinct_samples = {r.sample_id for r in rows}
        distinct_channels = {(r.sample_id, r.channel_id) for r in rows}
        distinct_lots = {r.lot_id for r in rows}
        distinct_wafers = {
            sample_map[sid].wafer_id for sid in distinct_samples if sample_map[sid].wafer_id
        }
        delta_vals = [d.delta for d in cfg_deltas]

        summaries.append(
            ConfigCoverage(
                config_id=cfg.config_id,
                role=cfg.role,
                observation_count=len(rows),
                distinct_samples=len(distinct_samples),
                distinct_channels=len(distinct_channels),
                distinct_lots=len(distinct_lots),
                distinct_wafers=len(distinct_wafers),
                paired_channel_count=len(cfg_deltas),
                missing_calibration_count=sum(1 for r in rows if not r.calibration_id),
                setup_switch_count=sum(1 for d in cfg_deltas if d.setup_changed),
                mean_delta=round(mean(delta_vals), 6) if delta_vals else None,
                median_delta=round(median(delta_vals), 6) if delta_vals else None,
                max_abs_delta=round(max(abs(v) for v in delta_vals), 6) if delta_vals else None,
            )
        )

    return tuple(summaries)
