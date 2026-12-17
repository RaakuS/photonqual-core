"""Guardrailed numerical reliability kernel for integrated photonics.

Every analytical routine returns BOTH numerical values AND explicit validity
warnings. Unverified activation energies, single-lot pooling, or zero-failure
bounds without mechanism transfer are flagged visibly rather than hidden.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

K_BOLTZMANN_EV = 8.617333262e-5  # eV / K


@dataclass(frozen=True)
class ArrheniusResult:
    ea_ev: float
    t_use_c: float
    t_stress_c: float
    acceleration_factor: float
    ea_source: str
    mechanism_verified: bool
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class ZeroFailureFitResult:
    n_devices: int
    n_lots: int
    hours_per_device: float
    confidence: float
    acceleration_factor: float
    equivalent_device_hours: float
    upper_fit_bound: float
    transfer_allowed: bool
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class WeibullResult:
    beta: float
    eta: float
    b10: float
    n_failures: int
    n_censored: int
    method: str
    warnings: tuple[str, ...]


def arrhenius_acceleration(
    ea_ev: float,
    t_use_c: float,
    t_stress_c: float,
    *,
    ea_source: str = "unverified_assumption",
    mechanism_verified: bool = False,
    n_stress_temperatures: int = 1,
) -> ArrheniusResult:
    """Compute Arrhenius acceleration factor with physical-validity guardrails."""
    if ea_ev <= 0:
        raise ValueError("Activation energy ea_ev must be positive")
    if t_stress_c <= t_use_c:
        raise ValueError("t_stress_c must exceed t_use_c for forward acceleration")

    t_use_k = t_use_c + 273.15
    t_stress_k = t_stress_c + 273.15
    af = math.exp((ea_ev / K_BOLTZMANN_EV) * (1.0 / t_use_k - 1.0 / t_stress_k))

    warnings: list[str] = []
    if not mechanism_verified:
        warnings.append(
            "UNVERIFIED_MECHANISM: Failure mechanism invariance between stress and use "
            "conditions has not been confirmed by physical failure analysis (FA)."
        )
    if n_stress_temperatures < 2:
        warnings.append(
            "SINGLE_TEMPERATURE_CELL: Activation energy cannot be estimated from a single "
            "stress temperature; treat Ea as an external assumption, not measured evidence."
        )
    if ea_source in ("", "unverified_assumption", "default"):
        warnings.append(
            "ASSUMED_EA: Activation energy lacks traceable citation or multi-cell fit."
        )
    if af > 200.0:
        warnings.append(
            f"EXTREME_EXTRAPOLATION: Acceleration factor ({af:.1f}x) exceeds 200x; "
            "risk of activating secondary adhesive, thermal-mechanical, or laser failure modes."
        )

    return ArrheniusResult(
        ea_ev=ea_ev,
        t_use_c=t_use_c,
        t_stress_c=t_stress_c,
        acceleration_factor=af,
        ea_source=ea_source,
        mechanism_verified=mechanism_verified,
        warnings=tuple(warnings),
    )


def zero_failure_fit_bound(
    n_devices: int,
    hours_per_device: float,
    *,
    confidence: float = 0.60,
    acceleration_factor: float = 1.0,
    n_lots: int = 1,
    mechanism_verified: bool = False,
) -> ZeroFailureFitResult:
    """Chi-squared upper FIT bound (failures per 1e9 device-hours) for zero failures.

    Uses exact closed-form chi2(df=2) inverse CDF: -2 * ln(1 - confidence),
    eliminating external dependency risk while staying mathematically exact.
    """
    if n_devices <= 0 or hours_per_device <= 0:
        raise ValueError("n_devices and hours_per_device must be positive")
    if not (0.0 < confidence < 1.0):
        raise ValueError("confidence must lie strictly in (0, 1)")
    if acceleration_factor <= 0:
        raise ValueError("acceleration_factor must be positive")
    if n_lots <= 0:
        raise ValueError("n_lots must be positive")

    # For df = 2, chi2.ppf(c, 2) == -2 * ln(1 - c)
    chi2_val = -2.0 * math.log(1.0 - confidence)
    equiv_hours = n_devices * hours_per_device * acceleration_factor
    lam_upper = chi2_val / (2.0 * equiv_hours)
    fit_upper = lam_upper * 1e9

    warnings: list[str] = []
    if n_lots < 3:
        warnings.append(
            f"INSUFFICIENT_LOT_DIVERSITY: Only {n_lots} independent lot(s) represented; "
            "lot-to-lot variation is not captured in this FIT bound."
        )
    if acceleration_factor > 1.0 and not mechanism_verified:
        warnings.append(
            "BLOCKED_ACCELERATED_TRANSFER: Acceleration factor > 1.0 applied without "
            "verified mechanism transfer. Do not quote this FIT bound as field lifetime."
        )
    warnings.append(
        "ZERO_FAILURE_CAVEAT: Zero observed failures proves only a statistical upper bound "
        "under exponential/constant-hazard assumptions—not zero wear-out risk."
    )

    transfer_allowed = (acceleration_factor == 1.0 or mechanism_verified) and n_lots >= 3

    return ZeroFailureFitResult(
        n_devices=n_devices,
        n_lots=n_lots,
        hours_per_device=hours_per_device,
        confidence=confidence,
        acceleration_factor=acceleration_factor,
        equivalent_device_hours=equiv_hours,
        upper_fit_bound=fit_upper,
        transfer_allowed=transfer_allowed,
        warnings=tuple(warnings),
    )


def fit_weibull_censored(
    failure_times: Sequence[float],
    censored_times: Sequence[float] = (),
) -> WeibullResult:
    """2-parameter Weibull MLE with optional right-censored observations.

    Uses SciPy Nelder-Mead when available, falling back to pure-Python coordinate
    search if SciPy is not installed in an air-gapped environment.
    """
    failures = [float(t) for t in failure_times]
    censored = [float(t) for t in censored_times]
    if len(failures) < 2:
        raise ValueError("At least 2 exact failure times are required to fit a 2-parameter Weibull")
    if any(t <= 0 or not math.isfinite(t) for t in failures + censored):
        raise ValueError("All failure and censored times must be finite and strictly positive")

    def neg_loglike(log_beta: float, log_eta: float) -> float:
        beta = math.exp(log_beta)
        eta = math.exp(log_eta)
        ll = 0.0
        for t in failures:
            ratio = t / eta
            ll += math.log(beta / eta) + (beta - 1.0) * math.log(ratio) - (ratio**beta)
        for c in censored:
            ll -= (c / eta) ** beta
        return -ll

    sorted_f = sorted(failures)
    med_f = sorted_f[len(sorted_f) // 2]
    x0 = (math.log(1.5), math.log(med_f * 1.2))

    method = "scipy-nelder-mead"
    try:
        from scipy import optimize  # type: ignore

        res = optimize.minimize(
            lambda p: neg_loglike(float(p[0]), float(p[1])),
            x0,
            method="Nelder-Mead",
        )
        beta = math.exp(float(res.x[0]))
        eta = math.exp(float(res.x[1]))
    except ImportError:
        method = "stdlib-pattern-search"
        lb, le = x0
        step_b, step_e = 0.25, 0.25
        best = neg_loglike(lb, le)
        for _ in range(120):
            improved = False
            for db, de in ((step_b, 0), (-step_b, 0), (0, step_e), (0, -step_e)):
                cand = neg_loglike(lb + db, le + de)
                if cand < best:
                    best = cand
                    lb += db
                    le += de
                    improved = True
            if not improved:
                step_b *= 0.5
                step_e *= 0.5
                if max(step_b, step_e) < 1e-6:
                    break
        beta, eta = math.exp(lb), math.exp(le)

    b10 = eta * ((-math.log(0.9)) ** (1.0 / beta))
    warnings: list[str] = []
    if len(failures) < 5:
        warnings.append(
            f"SMALL_FAILURE_SAMPLE: Only {len(failures)} exact failures; shape parameter "
            f"beta={beta:.2f} has wide confidence bounds."
        )
    if beta < 1.0:
        warnings.append(
            f"INFANT_MORTALITY_REGIME: beta={beta:.2f} < 1 suggests decreasing hazard / "
            "manufacturing defects rather than wear-out."
        )

    return WeibullResult(
        beta=round(beta, 6),
        eta=round(eta, 6),
        b10=round(b10, 6),
        n_failures=len(failures),
        n_censored=len(censored),
        method=method,
        warnings=tuple(warnings),
    )
