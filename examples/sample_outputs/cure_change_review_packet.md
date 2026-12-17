# Qualification Change-Evidence Review Packet: `DEMO-CURE-2026-01` (Rev 1)

> **WARNING: SYNTHETIC — WORKFLOW DEMONSTRATION.** Do not use for production hardware release.

- **Product Family:** Synthetic fiber-attach optical engine subassembly
- **Intended Decision:** Determine whether CURE-B adhesive cure recipe can leverage baseline CURE-A qualification evidence or requires additional testing
- **Standard Basis:** JESD264-aligned internal evidence schema (SYNTHETIC WORKFLOW DEMO — not normative certification)
- **Audit Status:** `INSUFFICIENT_EVIDENCE` *(Decision support only — human engineering sign-off required)*
- **Source CSV SHA-256:** `4c04c492ce0d9029556dfc9d53edcc417549ea906548fbefa39ef6733a9dd11e`
- **Packet Digest SHA-256:** `98a42df60e55d825ce8b4ed6d59ef61e262db25bb3daf27272f3d4a4c15ea2ac`

## 1. Configuration & Lineage Coverage (Pseudoreplication Check)

| Config | Role | Obs | Samples | Channels | Independent Lots | Paired | Missing Cal | Setup Switches | Mean Delta | Max |Delta| |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `CFG-A` | baseline | 4 | 2 | 2 | 2 | 2 | 0 | 0 | +0.1150 | 0.1200 |
| `CFG-B` | changed | 4 | 2 | 2 | 1 | 2 | 1 | 1 | +0.3950 | 0.5700 |

## 2. Paired Within-(Sample, Channel) Deltas

| Config | Lot | Sample | Channel | Metric | Pre | Post | Delta | Pre->Post Setup | Cal Missing |
|---|---|---|---|---|---:|---:|---:|---|---|
| `CFG-A` | `LOT-A1` | `A01` | `CH1` | insertion_loss (dB) | 1.100 | 1.220 | +0.120 | `SETUP-1` | no |
| `CFG-A` | `LOT-A2` | `A02` | `CH1` | insertion_loss (dB) | 1.080 | 1.190 | +0.110 | `SETUP-1` | no |
| `CFG-B` | `LOT-B1` | `B01` | `CH1` | insertion_loss (dB) | 1.120 | 1.340 | +0.220 | `SETUP-1` -> `SETUP-2` (**SWITCH**) | **YES** |
| `CFG-B` | `LOT-B1` | `B02` | `CH1` | insertion_loss (dB) | 1.150 | 1.720 | +0.570 | `SETUP-1` | no |

## 3. Audit Findings & Evidence Gaps

1. **[BLOCKER] `SETUP_CONFOUNDER`** *(Clause: `METROLOGY-SETUP`)* — Station switched (SETUP-1 -> SETUP-2) on B01/CH1
   - Detail: Observed delta (+0.220 dB) is confounded with a measurement station change; station offset cannot be separated from physical drift.
   - Linked Evidence: `M005`, `M006`
   - Recommended Next Step: Run a golden-reference cross-station correlation check between SETUP-1 and SETUP-2 or re-measure on SETUP-1.
2. **[BLOCKER] `MISSING_CALIBRATION`** *(Clause: `METROLOGY-CAL`)* — Missing calibration_id on B01/CH1 (M006)
   - Detail: Uncalibrated optical measurements cannot substantiate sub-dB change equivalence.
   - Linked Evidence: `M006`
   - Recommended Next Step: Link instrument calibration certificate or repeat measurement on calibrated station.
3. **[BLOCKER] `INSUFFICIENT_INDEPENDENT_LOTS`** *(Clause: `REQ-IL-DELTA`)* — CFG-A (baseline) has 2 lot(s); clause REQ-IL-DELTA requires >= 3
   - Detail: Observed 4 measurements across 2 channel(s) and 2 sample(s), but only 2 independent manufacturing lot(s). Multiple channels on one die are NOT independent lots.
   - Linked Evidence: `CFG-A`
   - Recommended Next Step: Add at least 1 additional independent production lot(s) for CFG-A.
4. **[BLOCKER] `INSUFFICIENT_SAMPLE_SIZE`** *(Clause: `REQ-IL-DELTA`)* — CFG-A (baseline) has 2 distinct sample(s); clause REQ-IL-DELTA requires >= 11
   - Detail: Sample size is below the requirement threshold for statistical equivalence.
   - Linked Evidence: `CFG-A`
   - Recommended Next Step: Increase physical unit count for CFG-A from 2 to >= 11.
5. **[BLOCKER] `INSUFFICIENT_INDEPENDENT_LOTS`** *(Clause: `REQ-IL-DELTA`)* — CFG-B (changed) has 1 lot(s); clause REQ-IL-DELTA requires >= 3
   - Detail: Observed 4 measurements across 2 channel(s) and 2 sample(s), but only 1 independent manufacturing lot(s). Multiple channels on one die are NOT independent lots.
   - Linked Evidence: `CFG-B`
   - Recommended Next Step: Add at least 2 additional independent production lot(s) for CFG-B.
6. **[BLOCKER] `INSUFFICIENT_SAMPLE_SIZE`** *(Clause: `REQ-IL-DELTA`)* — CFG-B (changed) has 2 distinct sample(s); clause REQ-IL-DELTA requires >= 11
   - Detail: Sample size is below the requirement threshold for statistical equivalence.
   - Linked Evidence: `CFG-B`
   - Recommended Next Step: Increase physical unit count for CFG-B from 2 to >= 11.
7. **[BLOCKER] `DELTA_THRESHOLD_EXCEEDED`** *(Clause: `REQ-IL-DELTA`)* — 1 paired channel(s) in CFG-B exceed |delta| > 0.5 for insertion_loss
   - Detail: Exceeded on: B02/CH1 (+0.570 dB)
   - Linked Evidence: `M008`
   - Recommended Next Step: Perform physical failure analysis (CSAM/SEM/cross-section) to identify root cause before considering process acceptance.

## 4. Prioritized Next Actions Before Release Sign-Off

- [ ] Run a golden-reference cross-station correlation check between SETUP-1 and SETUP-2 or re-measure on SETUP-1.
- [ ] Link instrument calibration certificate or repeat measurement on calibrated station.
- [ ] Add at least 1 additional independent production lot(s) for CFG-A.
- [ ] Increase physical unit count for CFG-A from 2 to >= 11.
- [ ] Add at least 2 additional independent production lot(s) for CFG-B.
- [ ] Increase physical unit count for CFG-B from 2 to >= 11.
- [ ] Perform physical failure analysis (CSAM/SEM/cross-section) to identify root cause before considering process acceptance.

## 5. Engineering Sign-Off Record

- Acceptance Owner: ___________________________
- Disposition (Approve / Require Additional Testing / Reject): ___________________________
- Date & Signature: ___________________________
