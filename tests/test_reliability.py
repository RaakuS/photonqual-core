"""Tests for guardrailed Arrhenius, zero-failure FIT, and censored Weibull models."""

import math

import pytest

from photonqual_core.reliability import (
    arrhenius_acceleration,
    fit_weibull_censored,
    zero_failure_fit_bound,
)


def test_arrhenius_guardrail_flags_unverified_single_cell():
    res = arrhenius_acceleration(ea_ev=0.7, t_use_c=40.0, t_stress_c=85.0)
    assert res.acceleration_factor == pytest.approx(25.99, rel=1e-2)
    codes = " ".join(res.warnings)
    assert "UNVERIFIED_MECHANISM" in codes
    assert "SINGLE_TEMPERATURE_CELL" in codes
    assert "ASSUMED_EA" in codes


def test_zero_failure_fit_blocks_unverified_transfer_and_low_lots():
    res = zero_failure_fit_bound(
        n_devices=20,
        hours_per_device=1000.0,
        confidence=0.60,
        acceleration_factor=25.0,
        n_lots=1,
        mechanism_verified=False,
    )
    # Exact chi2(df=2, 0.6) = -2*ln(0.4) -> lam = -ln(0.4) / 500,000
    expected_fit = (-math.log(0.4) / (20 * 1000.0 * 25.0)) * 1e9
    assert res.upper_fit_bound == pytest.approx(expected_fit, rel=1e-6)
    assert res.transfer_allowed is False
    warnings = " ".join(res.warnings)
    assert "INSUFFICIENT_LOT_DIVERSITY" in warnings
    assert "BLOCKED_ACCELERATED_TRANSFER" in warnings


def test_weibull_censored_fit_recovers_reasonable_parameters():
    failures = [420.0, 510.0, 580.0, 650.0, 710.0, 800.0]
    censored = [850.0, 850.0, 850.0, 850.0]
    res = fit_weibull_censored(failures, censored)
    assert res.beta > 1.5
    assert res.eta > 650.0
    assert 0 < res.b10 < res.eta
    assert res.n_failures == 6
    assert res.n_censored == 4
