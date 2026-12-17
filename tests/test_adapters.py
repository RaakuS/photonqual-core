"""Tests for OCP CMIS, PyMeasure, and gdsfactory manifest adapters."""

from pathlib import Path

from photonqual_core.adapters import (
    normalize_cmis_telemetry_csv,
    normalize_pymeasure_csv,
    samples_from_gdsfactory_manifest,
)

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_cmis_adapter_normalizes_and_flags_calibration():
    raw = (EXAMPLES / "cmis_sample_telemetry.csv").read_text(encoding="utf-8")
    res = normalize_cmis_telemetry_csv(
        raw,
        lot_id="LOT-CMIS-1",
        config_id="CFG-A",
        stress_run_id="RUN-A",
        setup_id="SWITCH-1",
    )
    assert res.row_count == 9  # 3 timestamps x 3 metrics
    assert any("CMIS_UNVERIFIED_CALIBRATION" in w for w in res.warnings)
    assert "laser_bias_current" in res.csv_text
    assert "heater_power" in res.csv_text


def test_pymeasure_adapter_strips_comments_and_maps_rows():
    pym = (
        "# PyMeasure optical sweep export\n"
        "# Instrument: Keysight 8164B\n"
        "channel,insertion_loss_db\n"
        "CH1,1.14\n"
        "CH2,1.21\n"
    )
    res = normalize_pymeasure_csv(
        pym,
        sample_id="A01",
        lot_id="LOT-A1",
        config_id="CFG-A",
        stress_run_id="RUN-A",
        stage="pre",
        checkpoint=0,
        measured_at="2026-10-01T09:00:00Z",
        setup_id="SETUP-1",
        calibration_id="CAL-1",
    )
    assert res.row_count == 2
    assert "PYM-A01-PRE-0001" in res.csv_text
    assert "insertion_loss,1.14,dB" in res.csv_text


def test_gdsfactory_manifest_creates_typed_samples():
    manifest = {
        "lot_id": "LOT-GF-09",
        "wafer_id": "W12",
        "config_id": "CFG-B",
        "pdk": "gf_fotonix_demo",
        "dies": [
            {"sample_id": "S01", "die_id": "X01_Y01", "parent_assembly_id": "ASM-01"},
            {"sample_id": "S02", "die_id": "X01_Y02", "reworked": True},
        ],
    }
    samples = samples_from_gdsfactory_manifest(manifest)
    assert len(samples) == 2
    assert samples[0].wafer_id == "W12"
    assert samples[0].die_id == "X01_Y01"
    assert samples[1].reworked is True
