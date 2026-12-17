"""Interactive local Streamlit reviewer for photonqual-core v0.2.0.

Run locally (100% air-gapped):
    streamlit run app_streamlit.py
"""

from __future__ import annotations

import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import streamlit as st  # noqa: E402

from photonqual_core.audit import audit_change_case, render_markdown_packet  # noqa: E402
from photonqual_core.ingest import CORE_COLUMNS, validate_import  # noqa: E402
from photonqual_core.reliability import (  # noqa: E402
    arrhenius_acceleration,
    fit_weibull_censored,
    zero_failure_fit_bound,
)
from photonqual_core.schema import Case  # noqa: E402

EXAMPLES = ROOT / "examples"

st.set_page_config(page_title="photonqual-core | Qualification Evidence Auditor", layout="wide")
st.title("photonqual-core — Photonic Qualification & Change-Evidence Auditor")
st.caption(
    "Open-core JESD264-aligned lineage, confounder checks, and guardrailed reliability math. "
    "Runs 100% locally — decision support only, never an automated qualification certificate."
)

tab_audit, tab_rel = st.tabs(["1. Change-Evidence Audit", "2. Guardrailed Reliability Calculators"])

with tab_audit:
    preset = st.selectbox(
        "Select demonstration benchmark",
        [
            "Optical Fiber-Attach Cure Change (Synthetic Demo — Valid CSV)",
            "Optical Fiber-Attach Cure Change (Synthetic Demo — Rejected CSV)",
            "Xu et al. (2026) Photonic Submount Au-Bond Structure (30 Bonds / 1 Batch Audit)",
        ],
    )

    if preset.startswith("Xu et al."):
        case = Case.from_json_file(EXAMPLES / "xu2026_submount_case.json")
        default_csv = (EXAMPLES / "xu2026_submount_reconstructed.csv").read_bytes()
    else:
        case = Case.from_json_file(EXAMPLES / "cure_change_case.json")
        fname = "cure_change_valid.csv" if "Valid" in preset else "cure_change_invalid.csv"
        default_csv = (EXAMPLES / fname).read_bytes()

    if case.synthetic:
        st.warning(
            "SYNTHETIC / RECONSTRUCTED WORKFLOW DEMONSTRATION — "
            "Not proprietary customer evidence or a normative compliance certificate."
        )

    st.markdown(f"**Case:** `{case.case_id}` (Rev {case.revision_id}) — *{case.product_family}*")
    st.markdown(f"**Decision:** {case.intended_decision}")

    with st.expander("Case Lineage Manifest (Configurations, Samples, Calibrations, Clauses)"):
        st.write("Configurations", [asdict(c) for c in case.configurations])
        st.write("Requirement Clauses", [asdict(q) for q in case.requirements])

    upload = st.file_uploader("Optionally upload your own CSV matching the fixed template", type=["csv"])
    raw_bytes = upload.getvalue() if upload is not None else default_csv

    st.download_button(
        "Download fixed 14-column CSV template",
        ",".join(CORE_COLUMNS) + "\n",
        file_name="photonqual_template.csv",
        mime="text/csv",
    )

    preview = validate_import(raw_bytes, case)
    st.code(f"Source CSV SHA-256: {preview.source_file_id}")

    if not preview.accepted:
        st.error("BATCH REJECTED ATOMICALLY — zero observations admitted into analysis.")
        st.dataframe([asdict(e) for e in preview.errors], hide_index=True, use_container_width=True)
    else:
        report = audit_change_case(case, preview.validated_batch(), preview.source_file_id)
        if report.status == "INSUFFICIENT_EVIDENCE":
            st.error(f"Audit Status: {report.status} — {len(report.findings)} finding(s) require resolution.")
        elif report.status == "CONDITIONAL_REVIEW_REQUIRED":
            st.warning(f"Audit Status: {report.status}")
        else:
            st.success(f"Audit Status: {report.status} (human sign-off still required)")

        st.subheader("Configuration & Independent Lot Coverage")
        st.dataframe([asdict(c) for c in report.coverage], hide_index=True, use_container_width=True)

        if report.paired_deltas:
            st.subheader("Paired Within-(Sample, Channel) Deltas")
            st.dataframe([asdict(d) for d in report.paired_deltas], hide_index=True, use_container_width=True)

        st.subheader("Audit Findings & Evidence Gaps")
        st.dataframe([asdict(f) for f in report.findings], hide_index=True, use_container_width=True)

        md_packet = render_markdown_packet(case, report)
        st.download_button(
            "Download Auditable Markdown Review Packet (.md)",
            md_packet,
            file_name=f"{case.case_id}_rev{case.revision_id}_packet.md",
            mime="text/markdown",
        )
        with st.expander("Preview Markdown Review Packet"):
            st.markdown(md_packet)

with tab_rel:
    st.subheader("Arrhenius Acceleration & Zero-Failure FIT Guardrails")
    col1, col2 = st.columns(2)
    with col1:
        ea = st.number_input("Activation energy Ea (eV)", min_value=0.05, max_value=2.0, value=0.70, step=0.05)
        t_use = st.number_input("Use temperature (°C)", value=40.0, step=5.0)
        t_stress = st.number_input("Stress temperature (°C)", value=85.0, step=5.0)
        n_temps = st.number_input("Distinct stress temperature cells tested", min_value=1, max_value=10, value=1)
        mech_ok = st.checkbox("Failure mechanism invariance confirmed by physical FA", value=False)
        arr = arrhenius_acceleration(
            ea, t_use, t_stress, mechanism_verified=mech_ok, n_stress_temperatures=int(n_temps)
        )
        st.metric("Acceleration Factor (AF)", f"{arr.acceleration_factor:.2f}x")
        for w in arr.warnings:
            st.warning(w)

    with col2:
        n_dev = st.number_input("Distinct devices tested", min_value=1, value=20)
        hrs = st.number_input("Stress hours per device", min_value=1.0, value=1000.0, step=100.0)
        n_lots = st.number_input("Independent production lots", min_value=1, value=1)
        conf = st.slider("Confidence level", min_value=0.50, max_value=0.95, value=0.60, step=0.05)
        fit_res = zero_failure_fit_bound(
            int(n_dev),
            float(hrs),
            confidence=float(conf),
            acceleration_factor=arr.acceleration_factor,
            n_lots=int(n_lots),
            mechanism_verified=mech_ok,
        )
        st.metric("Chi-Squared Upper FIT Bound", f"{fit_res.upper_fit_bound:.1f} FIT")
        st.write(f"Field-life transfer allowed: **{fit_res.transfer_allowed}**")
        for w in fit_res.warnings:
            st.warning(w)

    st.divider()
    st.subheader("Right-Censored 2-Parameter Weibull MLE")
    f_str = st.text_input("Exact failure times (comma-separated)", "420, 510, 580, 650, 710, 800")
    c_str = st.text_input("Right-censored survivor times (optional)", "850, 850, 850, 850")
    try:
        f_vals = [float(x.strip()) for x in f_str.split(",") if x.strip()]
        c_vals = [float(x.strip()) for x in c_str.split(",") if x.strip()]
        w_res = fit_weibull_censored(f_vals, c_vals)
        c1, c2, c3 = st.columns(3)
        c1.metric("Shape (beta)", f"{w_res.beta:.3f}")
        c2.metric("Scale (eta)", f"{w_res.eta:.1f}")
        c3.metric("B10 Life", f"{w_res.b10:.1f}")
        for w in w_res.warnings:
            st.warning(w)
    except ValueError as exc:
        st.error(str(exc))
