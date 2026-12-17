"""JESD264-aligned qualification gap audit and reproducible evidence-packet renderer.

Governance rule: This engine NEVER outputs an automated qualification certificate
or unconditional PASS. The strongest possible output is READY_FOR_ENGINEERING_SIGNOFF,
which still explicitly requires human engineering and quality authority sign-off.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Iterable

from .analysis import ConfigCoverage, PairedDelta, compute_paired_deltas, summarize_coverage
from .schema import AuditFinding, Case, Measurement


@dataclass(frozen=True)
class ChangeAuditReport:
    """Complete deterministic audit result for a qualification change review."""

    case_id: str
    revision_id: str
    synthetic: bool
    source_file_sha256: str
    status: str  # "INSUFFICIENT_EVIDENCE" | "CONDITIONAL_REVIEW_REQUIRED" | "READY_FOR_ENGINEERING_SIGNOFF"
    coverage: tuple[ConfigCoverage, ...]
    paired_deltas: tuple[PairedDelta, ...]
    findings: tuple[AuditFinding, ...]
    recommended_next_tests: tuple[str, ...]
    packet_sha256: str


def audit_change_case(
    case: Case,
    measurements: Iterable[Measurement],
    source_file_sha256: str,
) -> ChangeAuditReport:
    """Run all lineage, statistical independence, and clause-gap audits."""
    meas_tuple = tuple(measurements)
    deltas, pair_findings = compute_paired_deltas(meas_tuple, case)
    coverage = summarize_coverage(meas_tuple, deltas, case)
    cov_by_cfg = {c.config_id: c for c in coverage}
    findings: list[AuditFinding] = list(pair_findings)

    # Check rework / hidden exclusions
    excluded = [m for m in meas_tuple if m.exclusion_reason]
    if excluded:
        findings.append(
            AuditFinding(
                code="EXCLUDED_OBSERVATIONS_PRESENT",
                severity="warning",
                clause_id="LINEAGE-EXCLUSIONS",
                summary=f"{len(excluded)} measurement(s) excluded from quantitative summary",
                detail="All excluded measurements must be reviewed by quality authority to prevent survivorship bias.",
                evidence_ids=tuple(m.measurement_id for m in excluded),
                recommended_action="Verify physical justification for every excluded record before sign-off.",
            )
        )

    reworked_samples = [s.sample_id for s in case.samples if s.reworked]
    if reworked_samples:
        findings.append(
            AuditFinding(
                code="REWORKED_SAMPLES_PRESENT",
                severity="warning",
                clause_id="LINEAGE-REWORK",
                summary=f"{len(reworked_samples)} reworked sample(s) included in case",
                detail="Reworked assemblies may exhibit altered adhesive interfaces or fiber stress histories.",
                evidence_ids=tuple(reworked_samples),
                recommended_action="Stratify reworked samples separately from virgin production units.",
            )
        )

    # Evaluate requirement clauses (defaulting to a minimal JESD264-aligned guard if none supplied)
    clauses = case.requirements
    for clause in clauses:
        for cfg in case.configurations:
            cov = cov_by_cfg[cfg.config_id]
            if cov.distinct_lots < clause.min_independent_lots:
                findings.append(
                    AuditFinding(
                        code="INSUFFICIENT_INDEPENDENT_LOTS",
                        severity="blocker",
                        clause_id=clause.clause_id,
                        summary=(
                            f"{cfg.config_id} ({cfg.role}) has {cov.distinct_lots} lot(s); "
                            f"clause {clause.clause_id} requires >= {clause.min_independent_lots}"
                        ),
                        detail=(
                            f"Observed {cov.observation_count} measurements across {cov.distinct_channels} "
                            f"channel(s) and {cov.distinct_samples} sample(s), but only {cov.distinct_lots} "
                            "independent manufacturing lot(s). Multiple channels on one die are NOT independent lots."
                        ),
                        evidence_ids=(cfg.config_id,),
                        recommended_action=(
                            f"Add at least {clause.min_independent_lots - cov.distinct_lots} additional "
                            f"independent production lot(s) for {cfg.config_id}."
                        ),
                    )
                )

            if cov.distinct_samples < clause.min_samples_per_config:
                findings.append(
                    AuditFinding(
                        code="INSUFFICIENT_SAMPLE_SIZE",
                        severity="blocker",
                        clause_id=clause.clause_id,
                        summary=(
                            f"{cfg.config_id} ({cfg.role}) has {cov.distinct_samples} distinct sample(s); "
                            f"clause {clause.clause_id} requires >= {clause.min_samples_per_config}"
                        ),
                        detail="Sample size is below the requirement threshold for statistical equivalence.",
                        evidence_ids=(cfg.config_id,),
                        recommended_action=(
                            f"Increase physical unit count for {cfg.config_id} from "
                            f"{cov.distinct_samples} to >= {clause.min_samples_per_config}."
                        ),
                    )
                )

            if clause.max_delta_abs is not None:
                exceeding = [
                    d
                    for d in deltas
                    if d.config_id == cfg.config_id
                    and d.metric == clause.metric
                    and abs(d.delta) > clause.max_delta_abs
                ]
                if exceeding:
                    findings.append(
                        AuditFinding(
                            code="DELTA_THRESHOLD_EXCEEDED",
                            severity="blocker",
                            clause_id=clause.clause_id,
                            summary=(
                                f"{len(exceeding)} paired channel(s) in {cfg.config_id} exceed "
                                f"|delta| > {clause.max_delta_abs} for {clause.metric}"
                            ),
                            detail=(
                                "Exceeded on: "
                                + ", ".join(f"{d.sample_id}/{d.channel_id} ({d.delta:+.3f} {d.unit})" for d in exceeding)
                            ),
                            evidence_ids=tuple(d.post_measurement_id for d in exceeding),
                            recommended_action=(
                                "Perform physical failure analysis (CSAM/SEM/cross-section) to identify "
                                "root cause before considering process acceptance."
                            ),
                        )
                    )

            if clause.min_value is not None:
                below_min = [
                    m
                    for m in meas_tuple
                    if not m.exclusion_reason
                    and m.config_id == cfg.config_id
                    and m.metric == clause.metric
                    and m.value < clause.min_value
                ]
                if below_min:
                    findings.append(
                        AuditFinding(
                            code="MIN_VALUE_THRESHOLD_FAILED",
                            severity="blocker",
                            clause_id=clause.clause_id,
                            summary=(
                                f"{len(below_min)} observation(s) in {cfg.config_id} fell below "
                                f"{clause.min_value} for {clause.metric}"
                            ),
                            detail=(
                                f"Minimum observed value: {min(m.value for m in below_min):.3f} "
                                f"{below_min[0].unit} (threshold >= {clause.min_value})."
                            ),
                            evidence_ids=tuple(m.measurement_id for m in below_min[:10]),
                            recommended_action=(
                                f"Investigate failure mechanism on {cfg.config_id} units below "
                                f"{clause.min_value} before releasing configuration."
                            ),
                        )
                    )

    # Check if baseline vs changed paired comparison is feasible when delta clauses apply
    needs_paired = any(c.max_delta_abs is not None for c in clauses) or not clauses
    roles_present = {c.role for c in coverage if c.paired_channel_count > 0}
    if needs_paired and "changed" in {c.role for c in case.configurations} and "changed" not in roles_present:
        findings.append(
            AuditFinding(
                code="NO_PAIRED_CHANGED_EVIDENCE",
                severity="blocker",
                clause_id="CHANGE-COMPARISON",
                summary="No paired pre/post measurements exist for the changed configuration",
                detail="Cannot compare baseline and changed configurations without paired changed-config observations.",
                recommended_action="Upload paired pre- and post-stress observations for the changed configuration.",
            )
        )

    # Determine status (NEVER outputs an automatic PASS certificate)
    has_blocker = any(f.severity == "blocker" for f in findings)
    has_warning = any(f.severity == "warning" for f in findings)
    if has_blocker:
        status = "INSUFFICIENT_EVIDENCE"
    elif has_warning:
        status = "CONDITIONAL_REVIEW_REQUIRED"
    else:
        status = "READY_FOR_ENGINEERING_SIGNOFF"

    # Deduplicated ordered list of actionable next tests
    next_tests: list[str] = []
    for f in findings:
        if f.recommended_action and f.recommended_action not in next_tests:
            next_tests.append(f.recommended_action)

    # Deterministic packet digest over canonical payload
    canonical = json.dumps(
        {
            "case_id": case.case_id,
            "revision_id": case.revision_id,
            "source_file_sha256": source_file_sha256,
            "status": status,
            "coverage": [asdict(c) for c in coverage],
            "paired_deltas": [asdict(d) for d in deltas],
            "findings": [asdict(f) for f in findings],
        },
        sort_keys=True,
    ).encode("utf-8")
    packet_sha256 = hashlib.sha256(canonical).hexdigest()

    return ChangeAuditReport(
        case_id=case.case_id,
        revision_id=case.revision_id,
        synthetic=case.synthetic,
        source_file_sha256=source_file_sha256,
        status=status,
        coverage=coverage,
        paired_deltas=deltas,
        findings=tuple(findings),
        recommended_next_tests=tuple(next_tests),
        packet_sha256=packet_sha256,
    )


def render_markdown_packet(case: Case, report: ChangeAuditReport) -> str:
    """Render an auditable, deterministic Markdown engineering review packet."""
    lines: list[str] = []
    lines.append(f"# Qualification Change-Evidence Review Packet: `{case.case_id}` (Rev {case.revision_id})")
    lines.append("")
    if case.synthetic:
        lines.append("> **WARNING: SYNTHETIC — WORKFLOW DEMONSTRATION.** Do not use for production hardware release.")
        lines.append("")
    lines.append(f"- **Product Family:** {case.product_family}")
    lines.append(f"- **Intended Decision:** {case.intended_decision}")
    lines.append(f"- **Standard Basis:** {case.standard_basis}")
    lines.append(f"- **Audit Status:** `{report.status}` *(Decision support only — human engineering sign-off required)*")
    lines.append(f"- **Source CSV SHA-256:** `{report.source_file_sha256}`")
    lines.append(f"- **Packet Digest SHA-256:** `{report.packet_sha256}`")
    lines.append("")

    lines.append("## 1. Configuration & Lineage Coverage (Pseudoreplication Check)")
    lines.append("")
    lines.append("| Config | Role | Obs | Samples | Channels | Independent Lots | Paired | Missing Cal | Setup Switches | Mean Delta | Max |Delta| |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for c in report.coverage:
        mean_str = f"{c.mean_delta:+.4f}" if c.mean_delta is not None else "n/a"
        max_str = f"{c.max_abs_delta:.4f}" if c.max_abs_delta is not None else "n/a"
        lines.append(
            f"| `{c.config_id}` | {c.role} | {c.observation_count} | {c.distinct_samples} | "
            f"{c.distinct_channels} | {c.distinct_lots} | {c.paired_channel_count} | "
            f"{c.missing_calibration_count} | {c.setup_switch_count} | {mean_str} | {max_str} |"
        )
    lines.append("")

    lines.append("## 2. Paired Within-(Sample, Channel) Deltas")
    lines.append("")
    if not report.paired_deltas:
        lines.append("_No valid paired observations available._")
    else:
        lines.append("| Config | Lot | Sample | Channel | Metric | Pre | Post | Delta | Pre->Post Setup | Cal Missing |")
        lines.append("|---|---|---|---|---|---:|---:|---:|---|---|")
        for d in report.paired_deltas:
            setup_str = (
                f"`{d.pre_setup_id}` -> `{d.post_setup_id}` (**SWITCH**)"
                if d.setup_changed
                else f"`{d.pre_setup_id}`"
            )
            cal_str = "**YES**" if d.calibration_missing else "no"
            lines.append(
                f"| `{d.config_id}` | `{d.lot_id}` | `{d.sample_id}` | `{d.channel_id}` | "
                f"{d.metric} ({d.unit}) | {d.pre_value:.3f} | {d.post_value:.3f} | "
                f"{d.delta:+.3f} | {setup_str} | {cal_str} |"
            )
    lines.append("")

    lines.append("## 3. Audit Findings & Evidence Gaps")
    lines.append("")
    if not report.findings:
        lines.append("No blockers or warnings identified under current schema rules. Proceed to human engineering review.")
    else:
        for idx, f in enumerate(report.findings, start=1):
            ev = ", ".join(f"`{e}`" for e in f.evidence_ids) if f.evidence_ids else "none"
            lines.append(f"{idx}. **[{f.severity.upper()}] `{f.code}`** *(Clause: `{f.clause_id}`)* — {f.summary}")
            lines.append(f"   - Detail: {f.detail}")
            lines.append(f"   - Linked Evidence: {ev}")
            if f.recommended_action:
                lines.append(f"   - Recommended Next Step: {f.recommended_action}")
    lines.append("")

    lines.append("## 4. Prioritized Next Actions Before Release Sign-Off")
    lines.append("")
    if not report.recommended_next_tests:
        lines.append("- Record engineering sign-off and archive immutable packet digest.")
    else:
        for action in report.recommended_next_tests:
            lines.append(f"- [ ] {action}")
    lines.append("")

    lines.append("## 5. Engineering Sign-Off Record")
    lines.append("")
    lines.append("- Acceptance Owner: ___________________________")
    lines.append("- Disposition (Approve / Require Additional Testing / Reject): ___________________________")
    lines.append("- Date & Signature: ___________________________")
    lines.append("")
    return "\n".join(lines)
