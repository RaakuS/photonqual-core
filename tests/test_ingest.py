"""Tests for strict atomic CSV ingestion and provenance hashing."""

from pathlib import Path

import pytest

from photonqual_core.ingest import validate_csv_file, validate_import
from photonqual_core.schema import Case

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_valid_example_import_accepted_with_sha256():
    case = Case.from_json_file(EXAMPLES / "cure_change_case.json")
    preview = validate_csv_file(EXAMPLES / "cure_change_valid.csv", case)
    assert preview.accepted is True
    assert len(preview.source_file_id) == 64
    assert len(preview.validated_batch()) == 8
    assert preview.errors == ()
    # M006 intentionally omits calibration_id so the audit layer flags it
    m006 = next(m for m in preview.measurements if m.measurement_id == "M006")
    assert m006.calibration_id == ""


def test_invalid_example_rejects_entire_batch_atomically():
    case = Case.from_json_file(EXAMPLES / "cure_change_case.json")
    preview = validate_csv_file(EXAMPLES / "cure_change_invalid.csv", case)
    assert preview.accepted is False
    assert len(preview.errors) == 2
    reasons = " ".join(e.reason for e in preview.errors)
    assert "finite" in reasons.lower()
    assert "unknown sample_id" in reasons.lower()
    with pytest.raises(ValueError, match="Batch rejected"):
        preview.validated_batch()


def test_duplicate_measurement_id_rejected():
    case = Case.from_json_file(EXAMPLES / "cure_change_case.json")
    raw = (
        "measurement_id,sample_id,channel_id,lot_id,config_id,stress_run_id,"
        "stage,checkpoint,metric,value,unit,measured_at,setup_id,calibration_id\n"
        "M1,A01,CH1,LOT-A1,CFG-A,RUN-A,pre,0,insertion_loss,1.1,dB,2026-10-01T00:00:00Z,SETUP-1,CAL-1\n"
        "M1,A01,CH1,LOT-A1,CFG-A,RUN-A,post,500,insertion_loss,1.2,dB,2026-10-23T00:00:00Z,SETUP-1,CAL-1\n"
    ).encode("utf-8")
    preview = validate_import(raw, case)
    assert preview.accepted is False
    assert any("Duplicate measurement_id" in e.reason for e in preview.errors)


def test_extended_template_with_censoring_and_multi_metric():
    case = Case.from_json_file(EXAMPLES / "cure_change_case.json")
    raw = (
        "measurement_id,sample_id,channel_id,lot_id,config_id,stress_run_id,"
        "stage,checkpoint,metric,value,unit,measured_at,setup_id,calibration_id,censoring,exclusion_reason\n"
        "M1,A01,CH1,LOT-A1,CFG-A,RUN-A,pre,0,laser_bias_current,41.2,mA,2026-10-01T00:00:00Z,SETUP-1,CAL-1,exact,\n"
        "M2,A01,CH1,LOT-A1,CFG-A,RUN-A,post,500,laser_bias_current,42.0,mA,2026-10-23T00:00:00Z,SETUP-1,CAL-1,right_censored,\n"
    ).encode("utf-8")
    preview = validate_import(raw, case)
    assert preview.accepted is True
    assert preview.measurements[1].censoring == "right_censored"


def test_unit_mismatch_rejected():
    case = Case.from_json_file(EXAMPLES / "cure_change_case.json")
    raw = (
        "measurement_id,sample_id,channel_id,lot_id,config_id,stress_run_id,"
        "stage,checkpoint,metric,value,unit,measured_at,setup_id,calibration_id\n"
        "M1,A01,CH1,LOT-A1,CFG-A,RUN-A,pre,0,insertion_loss,1.1,mA,2026-10-01T00:00:00Z,SETUP-1,CAL-1\n"
    ).encode("utf-8")
    preview = validate_import(raw, case)
    assert preview.accepted is False
    assert any("Unit 'mA' is invalid" in e.reason for e in preview.errors)
