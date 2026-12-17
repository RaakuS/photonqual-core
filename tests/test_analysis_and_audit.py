"""Tests for paired delta calculation, pseudoreplication guards, and packet output."""

from pathlib import Path

from photonqual_core.audit import audit_change_case, render_markdown_packet
from photonqual_core.ingest import validate_csv_file
from photonqual_core.schema import Case

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_cure_change_audit_surfaces_all_seeded_gaps():
    case = Case.from_json_file(EXAMPLES / "cure_change_case.json")
    preview = validate_csv_file(EXAMPLES / "cure_change_valid.csv", case)
    report = audit_change_case(case, preview.validated_batch(), preview.source_file_id)

    assert report.status == "INSUFFICIENT_EVIDENCE"
    assert len(report.paired_deltas) == 4

    finding_codes = {f.code for f in report.findings}
    assert "SETUP_CONFOUNDER" in finding_codes
    assert "MISSING_CALIBRATION" in finding_codes
    assert "INSUFFICIENT_INDEPENDENT_LOTS" in finding_codes
    assert "INSUFFICIENT_SAMPLE_SIZE" in finding_codes
    assert "DELTA_THRESHOLD_EXCEEDED" in finding_codes  # B02/CH1 drifted +0.57 dB > 0.50 dB

    # Verify independent lot counts guard against confusing 2 samples in LOT-B1 for 2 lots
    cov_b = next(c for c in report.coverage if c.config_id == "CFG-B")
    assert cov_b.distinct_samples == 2
    assert cov_b.distinct_lots == 1
    assert cov_b.setup_switch_count == 1
    assert cov_b.missing_calibration_count == 1


def test_markdown_packet_is_deterministic_and_non_certifying():
    case = Case.from_json_file(EXAMPLES / "cure_change_case.json")
    preview = validate_csv_file(EXAMPLES / "cure_change_valid.csv", case)
    report1 = audit_change_case(case, preview.validated_batch(), preview.source_file_id)
    report2 = audit_change_case(case, preview.validated_batch(), preview.source_file_id)

    assert report1.packet_sha256 == report2.packet_sha256
    md = render_markdown_packet(case, report1)
    assert "SYNTHETIC — WORKFLOW DEMONSTRATION" in md
    assert "INSUFFICIENT_EVIDENCE" in md
    assert "Engineering Sign-Off Record" in md
    assert report1.source_file_sha256 in md
    assert report1.packet_sha256 in md


def test_xu2026_submount_audit_catches_single_batch_pseudoreplication():
    case = Case.from_json_file(EXAMPLES / "xu2026_submount_case.json")
    preview = validate_csv_file(EXAMPLES / "xu2026_submount_reconstructed.csv", case)
    assert preview.accepted is True
    assert len(preview.measurements) == 34  # 4 baseline + 30 monitored bonds

    report = audit_change_case(case, preview.validated_batch(), preview.source_file_id)
    assert report.status == "INSUFFICIENT_EVIDENCE"

    cov_mon = next(c for c in report.coverage if c.config_id == "CFG-MONITORED")
    assert cov_mon.observation_count == 30
    assert cov_mon.distinct_channels == 30
    assert cov_mon.distinct_lots == 1  # 30 bonds != 3 independent lots

    # Monitored route passes >= 4.3 gf threshold, baseline fails it, BOTH fail 3-lot rule
    min_failures = [f for f in report.findings if f.code == "MIN_VALUE_THRESHOLD_FAILED"]
    assert len(min_failures) == 1
    assert "CFG-BASELINE" in min_failures[0].summary
    lot_failures = [f for f in report.findings if f.code == "INSUFFICIENT_INDEPENDENT_LOTS"]
    assert len(lot_failures) == 2
    assert not any(f.code == "UNPAIRED_CHANNEL" for f in report.findings)

