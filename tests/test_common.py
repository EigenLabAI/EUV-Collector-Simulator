"""Shared core: units, frames, contracts, provenance, numerics."""

import json

import numpy as np
import pytest

from euv_collector.common import (
    Meta,
    PupilSamples,
    Run,
    SpectralSource,
    Transform,
    load_h5,
    observed_order,
    photon_energy,
    rel_l2,
    rotation,
    save_h5,
    to_si,
)
from euv_collector.common.units import ev


def test_units_convert_and_check_dimensions():
    assert to_si("13.5 nm", "length") == pytest.approx(13.5e-9)
    assert to_si("2 kW", "power") == pytest.approx(2000.0)
    assert to_si("30 deg", "angle") == pytest.approx(np.pi / 6)
    assert to_si(5.0, "length") == 5.0
    np.testing.assert_allclose(to_si(["1 nm", "2 nm"], "length"), [1e-9, 2e-9])
    with pytest.raises(ValueError):
        to_si("3 J", "length")
    with pytest.raises(ValueError):
        to_si("1 m", "speed")


def test_euv_photon_energy():
    assert ev(photon_energy(13.5e-9)) == pytest.approx(91.84, abs=0.01)


def test_transforms_compose_and_invert():
    T1 = Transform("source", "machine", rotation([0, 0, 1], 0.3), np.array([1.0, 2, 3]))
    T2 = Transform("machine", "viewer", rotation([1, 0, 0], -0.7), np.array([0.0, 1, 0]))
    p = np.random.default_rng(0).normal(size=(5, 3))
    np.testing.assert_allclose((T2 @ T1).points(p), T2.points(T1.points(p)), atol=1e-14)
    np.testing.assert_allclose(T1.inverse().points(T1.points(p)), p, atol=1e-14)
    np.testing.assert_allclose(Transform.from_matrix("a", "b", T1.matrix).t, T1.t)
    with pytest.raises(ValueError):
        T1 @ T2  # frames do not chain
    with pytest.raises(ValueError):
        Transform("a", "b", np.diag([1.0, 1, -1]), np.zeros(3))  # improper


def test_contract_validation():
    wl = np.linspace(13e-9, 14e-9, 5)
    s = SpectralSource(wl, np.ones(5), lambda t: 1 / (4 * np.pi), Meta("source"))
    s.validate()
    assert s.band_power() == pytest.approx(1e-9)
    with pytest.raises(ValueError):
        SpectralSource(wl[::-1], np.ones(5), None, Meta("source")).validate()
    with pytest.raises(ValueError):
        Meta("source", fidelity="perfect").validate()
    p = PupilSamples(
        np.zeros((2, 3)),
        np.array([[0, 0, 1.0], [1.0, 0, 0]]),
        np.ones((2, 1)),
        np.array([13.5e-9]),
        np.zeros((2, 1)),
        Meta("if"),
    )
    p.validate()
    assert p.total_power == 2.0
    p.direction[0] = [0, 0, 2.0]
    with pytest.raises(ValueError):
        p.validate()


def test_provenance_manifest_and_h5(tmp_path):
    with Run(tmp_path / "r", "test", {"a": 1}, seed=3) as R:
        R.metrics = {"x": np.float64(2.5)}
        save_h5(tmp_path / "r" / "a.h5", {"v": (np.arange(3.0), "m", "i")}, {"meta": {"k": 1}})
    m = json.loads((tmp_path / "r" / "manifest.json").read_text())
    assert m["engine"] == "test" and m["seed"] == 3 and m["metrics"]["x"] == 2.5
    assert len(m["config_hash"]) == 16 and m["elapsed_s"] >= 0
    np.testing.assert_array_equal(load_h5(tmp_path / "r" / "a.h5")["v"], [0, 1, 2])


def test_numerics():
    assert rel_l2([1, 2], [1, 2]) == 0
    assert observed_order(4e-3, 1e-3) == pytest.approx(2.0)
