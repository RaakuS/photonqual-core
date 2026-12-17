# `photonqual-core` and `photonproof-mcp`

Offline, zero-dependency Apache-2.0 Python library, CLI, Streamlit reviewer, and Model Context Protocol (MCP) server for post-packaging silicon-photonics qualification lineage and process-change auditing.

> **Evidence boundary:** All bundled fixtures in `examples/` are strictly **synthetic workflow demonstrations** or **reconstructed public-literature structures** (Xu et al., *Electronics* 2026). This project provides deterministic engineering decision support only. It never issues automated qualification certificates, regulatory approvals, or unsupported hardware lifetime guarantees.

---

## Why I Built This

Before tapeout, open-source silicon photonics has strong Python tooling (`gdsfactory`, `kfactory`, `SiEPIC`, `femwell`, `sax`, `tidy3d`, `fdtdx`) and digital ASICs now expose deterministic design engines to AI agents via `OpenROAD-MCP`.

After tapeout, once an optical engine or co-packaged optics assembly enters environmental stress testing, engineers still stitch together raw CSVs, calibration PDFs, and failure analysis in spreadsheets. When a supplier changes a fiber-attach epoxy cure recipe, second-sources an external laser, or transfers assembly between sites under JEDEC JESD264 (published October 2026), four silent mistakes repeatedly derail reviews:

1. **Unnoticed metrology confounders:** Pre-stress runs on Setup 1 (calibrated), post-stress runs on Setup 2 (uncalibrated), and a fixture offset gets mistaken for physical adhesive drift.
2. **Single-lot pseudoreplication:** Thirty passing bonds or channels from one fabrication batch get treated as multi-lot qualification proof.
3. **Unverified activation energies:** Assumed textbook Arrhenius constants get plugged into single-temperature stress tests without physical failure analysis confirming mechanism invariance.
4. **LLM hallucinations on raw test logs:** Pasting messy lab CSVs directly into a general LLM invites invented numbers and unsafe pass/fail claims.

`photonqual-core` keeps deterministic reliability math and SHA-256 data provenance strictly in charge, while `photonproof-mcp` exposes those exact calculators to Claude Desktop, Cursor, or local agents so AI helps inspect evidence and draft review packets without guessing physics.

---

## Preview Sample Audit Packets (Zero Install)

- [Synthetic Optical Fiber-Attach Cure-Change Review Packet](examples/sample_outputs/cure_change_review_packet.md) (catches station switch `SETUP-1 -> SETUP-2`, missing calibration, drift > 0.50 dB, and single-lot changed batch)
- [Xu et al. (2026) Photonic Submount Au-Bond Structure Audit](examples/sample_outputs/xu2026_submount_review_packet.md) (passes 30/30 monitored bonds >= 4.3 gf while catching `INSUFFICIENT_INDEPENDENT_LOTS` from a single fabrication batch, reconstructing the batch structure reported in DOI `10.3390/electronics15194507`)

---

## 60-Second Local Quickstart (100% Air-Gapped)

Requires Python 3.11+. Zero required third-party runtime dependencies for the core engine and MCP server.

```bash
git clone https://github.com/RaakuS/photonqual-core.git
cd photonqual-core
pip install -e ".[dev]"

# 1. Run all 16 unit and live MCP stdio integration tests
pytest -v

# 2. Validate raw CSV atomically against a typed Case manifest
photonqual validate \
  --case examples/cure_change_case.json \
  --csv examples/cure_change_valid.csv

# 3. Generate a deterministic SHA-256 Markdown engineering review packet
photonqual audit \
  --case examples/cure_change_case.json \
  --csv examples/cure_change_valid.csv \
  --format markdown

# 4. Optional: launch the interactive local reviewer UI
pip install -e ".[ui]"
streamlit run app_streamlit.py
```

---

## Connecting `photonproof-mcp` (Claude Desktop / Cursor / Local Agents)

Add this local stdio MCP server configuration (all files remain on your machine):

```json
{
  "mcpServers": {
    "photonproof-mcp": {
      "command": "photonproof-mcp",
      "args": []
    }
  }
}
```

### Six Deterministic MCP Tools Exposed

| Tool | What It Computes & Guards |
|---|---|
| `validate_measurement_csv` | Atomic schema, unit, timezone, and lineage validation with SHA-256 file hash. Rejects entire batch on any error. |
| `audit_change_case` | Full baseline-vs-changed audit: paired within-(sample, channel) deltas, mechanical thresholds, lot independence, setup switches, and calibration gaps. |
| `generate_change_review_packet` | Deterministic Markdown packet with source and output SHA-256 digests plus a mandatory human engineering sign-off block. |
| `evaluate_arrhenius_guardrail` | Arrhenius acceleration factor with explicit flags for unverified mechanisms, single-temperature cells, and AF > 200x. |
| `evaluate_zero_failure_fit_guardrail` | Exact closed-form chi-squared upper FIT bound blocking unsupported accelerated field-life transfer or single-lot pooling. |
| `fit_censored_weibull` | Right-censored 2-parameter Weibull MLE + B10 life with small-sample and infant-mortality regime flags. |

---

## Ecosystem Adapters Included

- **`gdsfactory` / PDK die manifests** (`samples_from_gdsfactory_manifest`): Maps wafer/die/lot JSON metadata into typed `Sample` lineage records.
- **`PyMeasure` CSV sweeps** (`normalize_pymeasure_csv`): Strips `#` instrument metadata headers into strict atomic measurement rows.
- **`OCP CMIS` optical telemetry** (`normalize_cmis_telemetry_csv`): Normalizes transceiver `tx_bias_ma`, `tx_power_dbm`, `rx_power_dbm`, `heater_mw`, and `pre_fec_ber` while flagging firmware self-reported calibration status.

---

## Repository Layout

```text
photonqual-core/
├── src/photonqual_core/
│   ├── schema.py       # Immutable JESD264-aligned lineage & requirement ontology
│   ├── ingest.py       # Strict atomic CSV validator with SHA-256 provenance
│   ├── adapters.py     # gdsfactory, PyMeasure, and OCP CMIS normalizers
│   ├── analysis.py     # Paired optical deltas, destructive pull checks, confounder flags
│   ├── reliability.py  # Guardrailed Arrhenius, zero-failure FIT, right-censored Weibull
│   ├── audit.py        # Clause-gap engine + deterministic Markdown/JSON packet renderer
│   └── cli.py          # `photonqual` CLI
├── src/photonproof_mcp/
│   └── server.py       # Zero-dependency JSON-RPC 2.0 MCP stdio server
├── app_streamlit.py    # Interactive air-gapped local UI
├── examples/           # Synthetic cure-change, Xu (2026) structure, CMIS, PyMeasure, gdsfactory fixtures
├── tests/              # Unit + end-to-end MCP stdio integration tests (16 tests)
├── scripts/            # Release snapshot & SHA-256 manifest builder
└── CITATION.cff        # Citation metadata for Zenodo DOI archiving
```

---

## Contributing & Feedback

If you work on silicon photonics packaging, optical-engine NPI, OSAT qualification, or open photonic EDA and want to test this against your own export format (Keysight, Advantest, Aehr, QCoDeS, SiEPIClab), open an issue or PR. See [CONTRIBUTING.md](CONTRIBUTING.md).
