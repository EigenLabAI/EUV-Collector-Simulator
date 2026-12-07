"""Collector engine: materials, multilayers, geometry, budget, runs, validation, CLI."""

import json

import numpy as np
import pytest

from euv_collector.__main__ import main as collector_main
from euv_collector.collector import (
    Coating,
    CollectorDesign,
    FigureError,
    gaussian_source,
    if_spot,
    trace,
    trapezoid_weights,
)
from euv_collector.geometry import Ellipsoid, directions, reflect, ring_quadrature
from euv_collector.materials import attenuation_length, delta_beta, material
from euv_collector.multilayer import (
    MultilayerDesign,
    bandwidth,
    ideal_mosi,
    matrix_solve,
    optimize_period,
    realistic_mosi,
    reflectance,
)
from euv_collector.run import pupil_from_h5, run

WL = 13.5e-9


# ---------------------------------------------------------------- materials
def test_henke_constants_match_cxro_values():
    d, b = delta_beta(material("Mo"), WL)
    assert d == pytest.approx(0.0762, abs=2e-4) and b == pytest.approx(0.00643, abs=5e-5)
    d, b = delta_beta(material("Si"), WL)
    assert d == pytest.approx(0.0010, abs=2e-4) and b == pytest.approx(0.00183, abs=5e-5)
    assert attenuation_length(material("Si"), WL) > 500e-9  # Si is the transparent spacer


def test_no_extrapolation_and_unknown_density():
    with pytest.raises(ValueError):
        material("Mo").index(1e-12)
    with pytest.raises(ValueError):
        material("Unobtainium")


# --------------------------------------------------------------- multilayer
def test_ideal_and_realistic_peak_reflectance():
    _, R_ideal = optimize_period(ideal_mosi(), WL)
    _, R_real = optimize_period(realistic_mosi(), WL)
    assert 0.72 < R_ideal < 0.74  # sharp-interface Mo/Si theory
    assert 0.68 < R_real < 0.71  # interlayers, roughness and cap cost ~3 points
    assert R_real < R_ideal


def test_peak_saturates_with_periods():
    R = [optimize_period(ideal_mosi(n_periods=n), WL)[1] for n in (10, 40, 80)]
    assert R[0] < R[1] and abs(R[2] - R[1]) < 0.01


def test_bandwidth_and_energy():
    st = ideal_mosi(period=optimize_period(ideal_mosi(), WL)[0]).stack()
    bw = bandwidth(st, np.linspace(12.5e-9, 14.5e-9, 801))
    assert 0.5e-9 < bw["fwhm"] < 0.7e-9 and abs(bw["wl_peak"] - WL) < 0.05e-9
    s = matrix_solve(st, WL, np.radians([0, 20]), "s")
    assert np.all(s["A"] > 0) and np.all(s["R"] + s["T"] < 1)


def test_reflectance_broadcasts():
    st = ideal_mosi().stack()
    R = reflectance(st, np.linspace(13e-9, 14e-9, 7)[None, :], np.radians([0, 10, 20])[:, None])
    assert R.shape == (3, 7)


def test_interlayers_must_fit():
    with pytest.raises(ValueError):
        MultilayerDesign(interlayer="MoSi2", il_bottom_on_top=3e-9, il_top_on_bottom=3e-9).stack()


# ----------------------------------------------------------------- geometry
def test_ellipsoid_focuses_every_ray():
    E = Ellipsoid(1.0, 0.2)
    u, dO, *_ = ring_quadrature(0.1, 1.3, 20, 30)
    p = E.hit(u)
    d = reflect(u, E.normal(p))
    from euv_collector.geometry import line_distance

    assert line_distance(p, d, E.f2).max() < 1e-12
    assert np.abs(E.residual(p)).max() < 1e-12
    assert dO.sum() == pytest.approx(2 * np.pi * (np.cos(0.1) - np.cos(1.3)), abs=1e-13)
    assert np.allclose(np.linalg.norm(directions(np.array([0.3]), np.array([1.0])), axis=1), 1)


def test_trapezoid_weights():
    x = np.array([0.0, 0.5, 2.0])
    f = x**2
    assert np.sum(f * trapezoid_weights(x)) == pytest.approx(np.trapezoid(f, x))


# ---------------------------------------------------------------- collector
@pytest.fixture(scope="module")
def graded():
    return trace(CollectorDesign(coating=Coating(n_table=10)), gaussian_source(n=21), 24, 24)


def test_budget_closes_and_graded_beats_uniform(graded):
    b = graded.budget
    parts = (
        b["escaped_forward"]
        + b["central_hole"]
        + b["beyond_rim"]
        + b["coating_loss"]
        + b["delivered_to_if"]
    )
    assert parts == pytest.approx(b["emitted"], rel=1e-12)
    uni = trace(CollectorDesign(coating=Coating(graded=False)), gaussian_source(n=21), 24, 24)
    assert (
        graded.efficiency["inband_mean_reflectance"] > 4 * uni.efficiency["inband_mean_reflectance"]
    )
    assert 0.55 < graded.efficiency["inband_mean_reflectance"] < 0.70
    assert graded.efficiency["geometric_2pi"] == pytest.approx(
        (np.cos(np.radians(8)) - np.cos(np.radians(75))), rel=1e-9
    )


def test_grading_period_grows_with_angle(graded):
    th, per = graded.rays["theta_i"], graded.rays["period"]
    o = np.argsort(th)
    assert np.all(np.diff(per[o]) >= -1e-15)
    assert per.max() / per.min() > 1.1


def test_ideal_collector_has_point_focus_and_figure_error_blurs(graded):
    assert if_spot(graded)["rms_radius_m"] < 1e-12
    blur = [
        if_spot(
            trace(
                CollectorDesign(coating=graded_coating(), figure=FigureError(astig=a)),
                gaussian_source(n=5),
                16,
                24,
            )
        )["rms_radius_m"]
        for a in (1e-8, 2e-8)
    ]
    assert blur[1] / blur[0] == pytest.approx(2.0, rel=0.01)  # linear in small figure error


def graded_coating():
    return Coating(n_table=8)


def test_angular_weight_normalised():
    from euv_collector.collector import angular_weight

    for kind, p in (("isotropic", 0.0), ("cosine", 0.5)):
        w = angular_weight(kind, p)
        th = np.linspace(0, np.pi, 20001)
        assert np.trapezoid(w(th) * 2 * np.pi * np.sin(th), th) == pytest.approx(1, rel=1e-6)


# ----------------------------------------------------------------- run / io
def test_config_run_writes_outputs(tmp_path):
    cfg = {
        "source": {"n": 11},
        "sampling": {"n_beta": 12, "n_phi": 16},
        "coating": {"preset": "ideal", "graded": True},
    }
    out = run(cfg, tmp_path / "r", plots=True)
    files = {p.name for p in (tmp_path / "r").iterdir()}
    assert {
        "manifest.json",
        "collector.h5",
        "budget.csv",
        "cross_section.png",
        "mirror_3d.png",
    } <= files
    m = json.loads((tmp_path / "r" / "manifest.json").read_text())
    assert m["config"]["coating"]["preset"] == "ideal"
    pu = pupil_from_h5(tmp_path / "r" / "collector.h5")
    pu.validate()
    assert pu.total_power == pytest.approx(out["result"].budget["delivered_to_if"], rel=1e-12)


def test_units_in_config():
    from euv_collector.run import build

    _, src, des = build({"geometry": {"L": "120 cm"}, "source": {"total_power": "0.1 kW"}})
    assert des.ellipsoid.L == pytest.approx(1.2)
    assert src.band_power() == pytest.approx(100.0)


# --------------------------------------------------------------- validation
def test_validation_suite_passes():
    from euv_collector.validation import run_validation

    rows = run_validation()
    bad = [r["check"] for r in rows if not r["pass"]]
    assert not bad, bad
    assert len(rows) >= 19


def test_cli(capsys):
    assert collector_main(["reflectivity", "--preset", "ideal"]) == 0
    assert '"R_peak"' in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        collector_main(["nope"])
    assert e.value.code == 2


def test_band_integral_is_independent_of_the_grid():
    """The 2 % band is integrated over the band, not summed over whole node weights."""
    from euv_collector.collector import INBAND, band_weights, trapezoid_weights

    x = np.array([12.5e-9, 13.0e-9, 13.4e-9, 13.5e-9, 13.9e-9, 14.5e-9])
    w = band_weights(x, *INBAND)
    assert w.sum() == pytest.approx(INBAND[1] - INBAND[0], rel=1e-12)  # f = 1
    assert w[0] == 0 and w[-1] == 0
    assert np.allclose(band_weights(x, x[0], x[-1]), trapezoid_weights(x), rtol=0, atol=1e-24)
    assert band_weights(np.array([13.5e-9]), *INBAND)[0] == 1.0
    assert band_weights(np.array([12.0e-9]), *INBAND)[0] == 0.0
    src = gaussian_source()
    eff = trace(CollectorDesign(), src, 8, 8).efficiency
    assert eff["inband_emitted_W"] == pytest.approx(40.38, abs=0.1)  # erf value, not 41.07
