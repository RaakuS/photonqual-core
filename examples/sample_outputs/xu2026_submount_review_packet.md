# Qualification Change-Evidence Review Packet: `LIT-XU2026-SUBMOUNT-BOND` (Rev 1)

> **WARNING: SYNTHETIC — WORKFLOW DEMONSTRATION.** Do not use for production hardware release.

- **Product Family:** Ti/AlCu silicon fan-out submount Au-wire bonding for photonic packaging
- **Intended Decision:** Evidence-quality audit reconstructing the 1-batch-per-route structure reported in Xu et al., Electronics 15(19), 4507 (Oct 2026, DOI: 10.3390/electronics15194507). Demonstrates catching single-batch pseudoreplication even when all 30 monitored bonds exceed the 4.3 gf threshold.
- **Standard Basis:** Public-literature structure reconstruction (Xu et al. 2026; NOT raw author dataset; NOT customer qualification)
- **Audit Status:** `INSUFFICIENT_EVIDENCE` *(Decision support only — human engineering sign-off required)*
- **Source CSV SHA-256:** `dd4860d959204da0e1bc9e06e3a8f0d84f2010e98ed18924145c4fa1f3d73e6e`
- **Packet Digest SHA-256:** `e86855e4781e5c4eca75a2d72a19062cf643a301b6bfa1174c3384c13eadecfc`

## 1. Configuration & Lineage Coverage (Pseudoreplication Check)

| Config | Role | Obs | Samples | Channels | Independent Lots | Paired | Missing Cal | Setup Switches | Mean Delta | Max |Delta| |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `CFG-BASELINE` | baseline | 4 | 1 | 4 | 1 | 0 | 0 | 0 | n/a | n/a |
| `CFG-MONITORED` | changed | 30 | 1 | 30 | 1 | 0 | 0 | 0 | n/a | n/a |

## 2. Paired Within-(Sample, Channel) Deltas

_No valid paired observations available._

## 3. Audit Findings & Evidence Gaps

1. **[BLOCKER] `INSUFFICIENT_INDEPENDENT_LOTS`** *(Clause: `REQ-BOND-PULL-4.3GF`)* — CFG-BASELINE (baseline) has 1 lot(s); clause REQ-BOND-PULL-4.3GF requires >= 3
   - Detail: Observed 4 measurements across 4 channel(s) and 1 sample(s), but only 1 independent manufacturing lot(s). Multiple channels on one die are NOT independent lots.
   - Linked Evidence: `CFG-BASELINE`
   - Recommended Next Step: Add at least 2 additional independent production lot(s) for CFG-BASELINE.
2. **[BLOCKER] `INSUFFICIENT_SAMPLE_SIZE`** *(Clause: `REQ-BOND-PULL-4.3GF`)* — CFG-BASELINE (baseline) has 1 distinct sample(s); clause REQ-BOND-PULL-4.3GF requires >= 3
   - Detail: Sample size is below the requirement threshold for statistical equivalence.
   - Linked Evidence: `CFG-BASELINE`
   - Recommended Next Step: Increase physical unit count for CFG-BASELINE from 1 to >= 3.
3. **[BLOCKER] `MIN_VALUE_THRESHOLD_FAILED`** *(Clause: `REQ-BOND-PULL-4.3GF`)* — 4 observation(s) in CFG-BASELINE fell below 4.3 for wire_bond_pull_force
   - Detail: Minimum observed value: 2.900 gf (threshold >= 4.3).
   - Linked Evidence: `XU-B01`, `XU-B02`, `XU-B03`, `XU-B04`
   - Recommended Next Step: Investigate failure mechanism on CFG-BASELINE units below 4.3 before releasing configuration.
4. **[BLOCKER] `INSUFFICIENT_INDEPENDENT_LOTS`** *(Clause: `REQ-BOND-PULL-4.3GF`)* — CFG-MONITORED (changed) has 1 lot(s); clause REQ-BOND-PULL-4.3GF requires >= 3
   - Detail: Observed 30 measurements across 30 channel(s) and 1 sample(s), but only 1 independent manufacturing lot(s). Multiple channels on one die are NOT independent lots.
   - Linked Evidence: `CFG-MONITORED`
   - Recommended Next Step: Add at least 2 additional independent production lot(s) for CFG-MONITORED.
5. **[BLOCKER] `INSUFFICIENT_SAMPLE_SIZE`** *(Clause: `REQ-BOND-PULL-4.3GF`)* — CFG-MONITORED (changed) has 1 distinct sample(s); clause REQ-BOND-PULL-4.3GF requires >= 3
   - Detail: Sample size is below the requirement threshold for statistical equivalence.
   - Linked Evidence: `CFG-MONITORED`
   - Recommended Next Step: Increase physical unit count for CFG-MONITORED from 1 to >= 3.

## 4. Prioritized Next Actions Before Release Sign-Off

- [ ] Add at least 2 additional independent production lot(s) for CFG-BASELINE.
- [ ] Increase physical unit count for CFG-BASELINE from 1 to >= 3.
- [ ] Investigate failure mechanism on CFG-BASELINE units below 4.3 before releasing configuration.
- [ ] Add at least 2 additional independent production lot(s) for CFG-MONITORED.
- [ ] Increase physical unit count for CFG-MONITORED from 1 to >= 3.

## 5. Engineering Sign-Off Record

- Acceptance Owner: ___________________________
- Disposition (Approve / Require Additional Testing / Reject): ___________________________
- Date & Signature: ___________________________
