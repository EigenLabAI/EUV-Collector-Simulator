"""Front-end tests with Streamlit's AppTest (runs the script headlessly)."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


@pytest.fixture
def at():
    a = AppTest.from_file(APP, default_timeout=300)
    a.run()
    assert not a.exception, a.exception
    return a


def _metric(at, label):
    for m in at.metric:
        if m.label == label:
            return m.value
    raise AssertionError(f"metric {label!r} not found; have {[m.label for m in at.metric]}")


def _pct(s):
    return float(str(s).split()[0])


def test_default_page(at):
    assert not at.error
    assert len(at.tabs) >= 6
    # overview headline numbers come from the stored study
    assert 72 < _pct(_metric(at, "Ideal Mo/Si peak R")) < 74
    assert 69 < _pct(_metric(at, "Realistic stack R")) < 71.5
    # multilayer designer defaults: realistic stack at 13.5 nm, normal incidence
    assert 6.85 < _pct(_metric(at, "Optimal period d")) < 6.97
    assert 69 < _pct(_metric(at, "Peak R at design λ, θ")) < 71.5
    assert abs(float(_metric(at, "Energy closure R+T+A−1"))) < 1e-8


def test_ideal_stack_and_angle(at):
    at.radio(key="ml_preset").set_value("ideal").run()
    assert not at.exception
    r0 = _pct(_metric(at, "Peak R at design λ, θ"))
    d0 = _pct(_metric(at, "Optimal period d"))
    assert 72.5 < r0 < 73.5
    at.slider(key="ml_angle").set_value(20.0).run()
    d20 = _pct(_metric(at, "Optimal period d"))
    assert d20 > d0 * 1.04  # Bragg: d grows like 1/cos(theta)
    at.slider(key="ml_n").set_value(10).run()
    assert _pct(_metric(at, "Peak R at design λ, θ")) < r0 - 10  # too few periods


def test_angle_map_toggle(at):
    at.toggle(key="am_graded").set_value(True).run()
    assert not at.exception
    cap = [c.value for c in at.caption if "θ = 30°" in c.value]
    assert cap and "graded" in cap[0]


def test_trace_and_downloads(at):
    at.select_slider(key="tr_nbeta").set_value(20)
    at.select_slider(key="tr_nphi").set_value(24)
    at.button(key="tr_run").click().run()
    assert not at.exception
    ce = _pct(_metric(at, "In-band CE (2π)"))
    assert 40 < ce < 52
    assert abs(float(_metric(at, "Budget closure").split()[0])) < 1e-9
    # uniform coating collapses the efficiency
    at.checkbox(key="tr_graded").set_value(False)
    at.button(key="tr_run").click().run()
    assert _pct(_metric(at, "In-band CE (2π)")) < 15
    assert len(at.get("download_button")) >= 2


def test_stale_settings_warning(at):
    at.select_slider(key="tr_nbeta").set_value(20)
    at.select_slider(key="tr_nphi").set_value(24)
    at.button(key="tr_run").click().run()
    at.slider(key="tr_bout").set_value(60.0).run()
    assert any("Settings changed" in w.value for w in at.warning)


def test_validation_and_data_tabs(at):
    assert any(m.label == "Checks passed" for m in at.metric)  # stored results shown
    at.selectbox(key="data_pick").set_value("rim_sweep.csv").run()
    assert not at.exception
    assert any("beta_out_deg" in d.value.columns for d in at.dataframe)
