# Contributing to `photonqual-core`

Thank you for helping build a transparent, vendor-neutral reliability and qualification evidence layer for integrated photonics!

## Non-Negotiable Engineering Principles

1. **Zero Proprietary Data:** Never commit confidential customer, foundry, OSAT, or employer test data, PDKs, or normative standards text under copyright. All bundled test fixtures must be clearly marked synthetic or derived strictly from openly licensed public papers with full attribution.
2. **Deterministic Physics & Statistics First:** Numerical calculations must be pure, deterministic, and unit-tested. Never let an LLM or heuristic silently invent activation energies, hide censored points, or suppress missing calibration records.
3. **Explicit Uncertainty & No Auto-Certification:** Audit outputs must clearly state what is *unknown* or *confounded*. Never add an automated "PASS / CERTIFIED" verdict.

## High-Impact Areas for Contributors

- **Instrument & ATE Adapters (`adapters.py`):** Parsers for `QCoDeS` SQLite/CSV exports, `SiEPIClab` (`PyOptomip`) spectral sweeps, Keysight PathWave optical sweeps, Aehr FOX-XP wafer burn-in summaries, and `OCP CMIS 5.3` VDM dumps.
- **Public-Paper Evidence Benchmarks:** Reproducible case manifests encoding published 2025–2026 fiber-attach, laser-aging, or PIC thermal-reliability papers (preserving exact sample/lot limitations).
- **Physics-Guided Reliability Guardrails (`reliability.py`):** Peck (temperature-humidity), Coffin-Manson (thermal cycling), and competing-risks degradation-path models with explicit mechanism-shift checks.

## Development Workflow

```bash
pip install -e ".[dev]"
pytest -q
```

If you are a silicon photonics packaging, reliability, test, or EDA practitioner interested in shaping the roadmap or collaborating more deeply, open a GitHub Discussion or reach out directly.
