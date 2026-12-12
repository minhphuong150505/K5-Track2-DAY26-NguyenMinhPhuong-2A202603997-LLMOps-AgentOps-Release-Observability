"""Tests cho Bonus B2: PSI drift detection."""

import math

import pytest

from lab.drift import drift_level, psi


def test_psi_identical_distributions_is_zero():
    d = {"giao_tre": 0.3, "hang_hong": 0.2, "sai_dia_chi": 0.2, "hoan_tien": 0.2, "khac": 0.1}
    assert psi(d, d) == pytest.approx(0.0, abs=1e-12)


def test_psi_symmetric_and_non_negative():
    e = {"a": 0.5, "b": 0.3, "c": 0.2}
    a = {"a": 0.2, "b": 0.5, "c": 0.3}
    val_ea = psi(e, a)
    val_ae = psi(a, e)
    assert val_ea > 0
    assert val_ea == pytest.approx(val_ae, rel=1e-12)


def test_psi_handles_missing_keys_with_eps():
    e = {"a": 0.6, "b": 0.4}
    a = {"a": 0.5, "c": 0.5}
    eps = 1e-4
    expected_val = (
        (0.5 - 0.6) * math.log(0.5 / 0.6)
        + (eps - 0.4) * math.log(eps / 0.4)
        + (0.5 - eps) * math.log(0.5 / eps)
    )
    assert psi(e, a, eps=eps) == pytest.approx(expected_val, rel=1e-12)


def test_psi_empty_dicts_is_zero():
    assert psi({}, {}) == 0.0


def test_drift_level_thresholds():
    assert drift_level(0.05) == "stable"
    assert drift_level(0.15) == "watch"
    assert drift_level(0.25) == "drift"
