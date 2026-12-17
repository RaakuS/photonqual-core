"""Ecosystem adapters normalizing external photonic/lab exports into photonqual CSVs.

Bridges existing open-source ecosystems (gdsfactory die/layout metadata,
PyMeasure / QCoDeS lab CSV exports, and OCP CMIS optical telemetry dumps)
directly into the strict atomic photonqual measurement template.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .ingest import CORE_COLUMNS
from .schema import Sample


@dataclass(frozen=True)
class AdapterResult:
    csv_text: str
    row_count: int
    adapter: str
    warnings: tuple[str, ...]


def normalize_cmis_telemetry_csv(
    raw_csv_text: str,
    *,
    lot_id: str,
    config_id: str,
    stress_run_id: str,
    setup_id: str,
    calibration_id: str = "",
    stage: str = "interim",
) -> AdapterResult:
    """Convert OCP/CMIS-shaped telemetry CSV into core photonqual measurement rows.

    Expected input columns: timestamp, module_id (or link), lane (or channel),
    elapsed_hours (or day), and one or more telemetry columns:
    `tx_bias_ma`, `tx_power_dbm`, `rx_power_dbm`, `heater_mw`, `pre_fec_ber`.
    """
    reader = csv.DictReader(io.StringIO(raw_csv_text))
    metric_map = {
        "tx_bias_ma": ("laser_bias_current", "mA"),
        "bias_ma": ("laser_bias_current", "mA"),
        "tx_power_dbm": ("optical_power", "dBm"),
        "rx_power_dbm": ("optical_power", "dBm"),
        "heater_mw": ("heater_power", "mW"),
        "tuning_mw": ("heater_power", "mW"),
        "pre_fec_ber": ("ber_pre_fec", "ratio"),
    }

    out_buf = io.StringIO()
    writer = csv.DictWriter(out_buf, fieldnames=list(CORE_COLUMNS), lineterminator="\n")
    writer.writeheader()

    warnings: list[str] = []
    if not calibration_id:
        warnings.append(
            "CMIS_UNVERIFIED_CALIBRATION: CMIS module diagnostics are self-reported by "
            "module firmware; calibration_id left blank so audit flags traceability."
        )

    counter = 0
    for row in reader:
        sample_id = (row.get("module_id") or row.get("link") or "").strip()
        channel_id = (row.get("lane") or row.get("channel") or "CH1").strip()
        ts = (row.get("timestamp") or row.get("measured_at") or "").strip()
        if "elapsed_hours" in row and row["elapsed_hours"].strip():
            checkpoint = float(row["elapsed_hours"])
        elif "day" in row and row["day"].strip():
            checkpoint = float(row["day"]) * 24.0
        else:
            checkpoint = 0.0

        for col, (metric, unit) in metric_map.items():
            raw_val = (row.get(col) or "").strip()
            if not raw_val:
                continue
            counter += 1
            writer.writerow(
                {
                    "measurement_id": f"CMIS-{counter:05d}",
                    "sample_id": sample_id,
                    "channel_id": f"{channel_id}-{col}" if col.startswith("rx_") else channel_id,
                    "lot_id": lot_id,
                    "config_id": config_id,
                    "stress_run_id": stress_run_id,
                    "stage": stage,
                    "checkpoint": f"{checkpoint:g}",
                    "metric": metric,
                    "value": raw_val,
                    "unit": unit,
                    "measured_at": ts,
                    "setup_id": setup_id,
                    "calibration_id": calibration_id,
                }
            )

    return AdapterResult(
        csv_text=out_buf.getvalue(),
        row_count=counter,
        adapter="ocp_cmis_v1",
        warnings=tuple(warnings),
    )


def normalize_pymeasure_csv(
    raw_csv_text: str,
    *,
    sample_id: str,
    lot_id: str,
    config_id: str,
    stress_run_id: str,
    stage: str,
    checkpoint: float,
    measured_at: str,
    setup_id: str,
    calibration_id: str = "",
    channel_col: str = "channel",
    value_col: str = "insertion_loss_db",
    metric: str = "insertion_loss",
    unit: str = "dB",
) -> AdapterResult:
    """Strip PyMeasure `#` comment header lines and map sweeps into photonqual rows."""
    data_lines = [
        line for line in raw_csv_text.splitlines() if line.strip() and not line.lstrip().startswith("#")
    ]
    reader = csv.DictReader(io.StringIO("\n".join(data_lines)))
    out_buf = io.StringIO()
    writer = csv.DictWriter(out_buf, fieldnames=list(CORE_COLUMNS), lineterminator="\n")
    writer.writeheader()

    count = 0
    for idx, row in enumerate(reader, start=1):
        val = (row.get(value_col) or "").strip()
        if not val:
            continue
        ch = (row.get(channel_col) or f"CH{idx}").strip()
        count += 1
        writer.writerow(
            {
                "measurement_id": f"PYM-{sample_id}-{stage.upper()}-{count:04d}",
                "sample_id": sample_id,
                "channel_id": ch,
                "lot_id": lot_id,
                "config_id": config_id,
                "stress_run_id": stress_run_id,
                "stage": stage,
                "checkpoint": f"{checkpoint:g}",
                "metric": metric,
                "value": val,
                "unit": unit,
                "measured_at": measured_at,
                "setup_id": setup_id,
                "calibration_id": calibration_id,
            }
        )

    warnings = ()
    if count == 0:
        warnings = (f"No rows extracted for column '{value_col}'",)
    return AdapterResult(
        csv_text=out_buf.getvalue(),
        row_count=count,
        adapter="pymeasure_csv_v1",
        warnings=warnings,
    )


def samples_from_gdsfactory_manifest(manifest: dict[str, Any]) -> tuple[Sample, ...]:
    """Convert a gdsfactory / PDK wafer-die manifest JSON into typed Sample records.

    Expected shape:
    {
      "lot_id": "LOT-GF-2026-01",
      "wafer_id": "W04",
      "config_id": "CFG-B",
      "dies": [
        {"sample_id": "B01", "die_id": "X02_Y03", "parent_assembly_id": "ASM-B01", "reworked": false}
      ]
    }
    """
    lot_id = str(manifest["lot_id"])
    wafer_id = str(manifest.get("wafer_id", ""))
    config_id = str(manifest["config_id"])
    pdk_name = str(manifest.get("pdk", ""))
    samples: list[Sample] = []
    for die in manifest.get("dies", []):
        samples.append(
            Sample(
                sample_id=str(die["sample_id"]),
                parent_assembly_id=str(die.get("parent_assembly_id", die["sample_id"])),
                lot_id=str(die.get("lot_id", lot_id)),
                config_id=str(die.get("config_id", config_id)),
                wafer_id=str(die.get("wafer_id", wafer_id)),
                die_id=str(die.get("die_id", "")),
                history=str(die.get("history", f"Imported from gdsfactory manifest ({pdk_name})")),
                reworked=bool(die.get("reworked", False)),
            )
        )
    return tuple(samples)


def load_gdsfactory_manifest_file(path: str | Path) -> tuple[Sample, ...]:
    return samples_from_gdsfactory_manifest(json.loads(Path(path).read_text(encoding="utf-8")))
