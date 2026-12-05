"""Collector studies behind every number and figure in the README.

Writes ``results/collector/*.csv``, ``results/collector/summary.json`` and
``docs/images/collector_*.png``. Run: ``python experiments/collector_studies.py``
(about 2 minutes on an Apple M1).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from euv_collector import plotting as pl
from euv_collector.collector import (
    Coating,
    CollectorDesign,
    FigureError,
    gaussian_source,
    if_angular_profile,
    if_spot,
    trace,
)
from euv_collector.common.provenance import versions
from euv_collector.materials import attenuation_length, delta_beta, material
from euv_collector.multilayer import (
    bandwidth,
    bragg_period,
    ideal_mosi,
    optimize_gamma,
    optimize_period,
    realistic_mosi,
    reflectance,
)
from euv_collector.validation import run_validation

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "collector"
IMG = ROOT / "docs" / "images"
WL0 = 13.5e-9


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    IMG.mkdir(parents=True, exist_ok=True)
    S: dict = {"versions": versions()}

    # 1. optical constants
    rows = []
    for m in ("Mo", "Si", "Ru", "MoSi2", "B4C"):
        d, b = delta_beta(material(m), WL0)
        rows.append(
            {
                "material": m,
                "delta": d,
                "beta": b,
                "attenuation_length_nm": attenuation_length(material(m), WL0) * 1e9,
            }
        )
    pd.DataFrame(rows).to_csv(OUT / "optical_constants.csv", index=False)
    S["optical_constants"] = rows

    # 2. ideal vs realistic multilayer at normal incidence
    wl = np.linspace(12.5e-9, 14.5e-9, 801)
    designs = {
        "ideal Mo/Si (sharp, no cap)": ideal_mosi(),
        "+ 0.3 nm roughness": ideal_mosi(roughness=0.3e-9),
        "+ MoSi2 interlayers": ideal_mosi(
            roughness=0.3e-9, interlayer="MoSi2", il_bottom_on_top=1.0e-9, il_top_on_bottom=0.5e-9
        ),
        "+ 2 nm Ru cap (realistic)": realistic_mosi(),
    }
    curves, spec = {}, []
    for lab, d in designs.items():
        per, Rmax = optimize_period(d, WL0)
        st = d.with_(period=per).stack()
        R = reflectance(st, wl, 0.0)
        curves[lab] = R
        bw = bandwidth(st, wl)
        spec.append(
            {
                "design": lab,
                "period_nm": per * 1e9,
                "R_13p5": Rmax,
                "R_peak": bw["R_peak"],
                "fwhm_nm": bw["fwhm"] * 1e9,
                "inband_mean_R": float(np.mean(R[(wl >= WL0 * 0.99) & (wl <= WL0 * 1.01)])),
            }
        )
    pd.DataFrame(spec).to_csv(OUT / "multilayer_designs.csv", index=False)
    S["multilayer_designs"] = spec
    pl.save(
        pl.spectra(curves, wl, "Mo/Si multilayer, normal incidence (period optimised at 13.5 nm)"),
        IMG / "collector_spectra.png",
    )

    # 3. Bragg law, number of periods and gamma
    d0 = ideal_mosi()
    S["bragg"] = {
        "bragg_period_nm": bragg_period(WL0, 0.0, d0) * 1e9,
        "optimum_period_nm": optimize_period(d0, WL0)[0] * 1e9,
    }
    nrows = []
    for N in (5, 10, 20, 30, 40, 50, 60, 80):
        nrows.append(
            {
                "n_periods": N,
                "R_ideal": optimize_period(d0.with_(n_periods=N), WL0)[1],
                "R_realistic": optimize_period(realistic_mosi(n_periods=N), WL0)[1],
            }
        )
    pd.DataFrame(nrows).to_csv(OUT / "periods.csv", index=False)
    S["periods"] = nrows
    g, dg, Rg = optimize_gamma(d0, WL0)
    S["gamma_optimum"] = {"gamma": g, "period_nm": dg * 1e9, "R": Rg}
    grows = [
        {"gamma": gg, "R": optimize_period(d0.with_(gamma=gg), WL0)[1]}
        for gg in np.linspace(0.25, 0.55, 13)
    ]
    pd.DataFrame(grows).to_csv(OUT / "gamma.csv", index=False)
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6), constrained_layout=True)
    ax[0].plot(
        [r["n_periods"] for r in nrows],
        [r["R_ideal"] * 100 for r in nrows],
        "o-",
        color=pl.SERIES[0],
        lw=2,
        label="ideal",
    )
    ax[0].plot(
        [r["n_periods"] for r in nrows],
        [r["R_realistic"] * 100 for r in nrows],
        "o-",
        color=pl.SERIES[1],
        lw=2,
        label="realistic",
    )
    ax[0].set_xlabel("number of periods N")
    ax[0].set_ylabel("peak reflectance [%]")
    ax[0].legend()
    ax[0].set_title("Saturation with N (absorption limits the depth)")
    ax[1].plot(
        [r["gamma"] for r in grows], [r["R"] * 100 for r in grows], "o-", color=pl.SERIES[0], lw=2
    )
    ax[1].axvline(g, color=pl.SERIES[1], ls="--", lw=1.2, label=f"optimum Γ = {g:.3f}")
    ax[1].set_xlabel("Γ = Mo thickness / period")
    ax[1].set_ylabel("peak reflectance [%]")
    ax[1].legend()
    ax[1].set_title("Absorber fraction (ideal Mo/Si, N = 40)")
    pl.save(fig, IMG / "collector_periods_gamma.png")

    # 4. angle-wavelength map of a uniform coating, with the ridge
    th = np.radians(np.linspace(0, 32, 65))
    wl2 = np.linspace(12.5e-9, 15.5e-9, 241)
    st0 = realistic_mosi(period=optimize_period(realistic_mosi(), WL0)[0]).stack()
    Rm = np.array([reflectance(st0, wl2, t) for t in th])
    ridge = (th, wl2[np.argmax(Rm, axis=1)])
    pl.save(
        pl.angle_map(
            Rm,
            wl2,
            th,
            ridge,
            "Uniform coating: the peak shifts as λ ∝ cos θ, so the rim goes dark",
        ),
        IMG / "collector_angle_map.png",
    )

    # 5. collector: uniform vs graded
    src = gaussian_source()
    res = {}
    for name, graded in (("uniform coating", False), ("graded coating", True)):
        res[name] = trace(CollectorDesign(coating=Coating(graded=graded)), src, 60, 72)
    S["collector"] = {
        n: {**r.efficiency, **{f"budget_{k}": v for k, v in r.budget.items()}}
        for n, r in res.items()
    }
    S["collector_design"] = res["graded coating"].design
    pl.save(pl.budget(res), IMG / "collector_budget.png")
    pl.save(
        pl.if_profile({n: if_angular_profile(r) for n, r in res.items()}),
        IMG / "collector_if_profile.png",
    )
    g_res = res["graded coating"]
    des = CollectorDesign()
    pl.save(pl.cross_section(g_res, des), IMG / "collector_cross_section.png")
    pl.save(pl.mirror_3d(g_res, des), IMG / "collector_mirror_3d.png")
    pl.save(pl.grading(g_res), IMG / "collector_grading.png")

    # 6. geometry sweep: rim angle
    rim = []
    for bo in (45, 55, 65, 75, 82):
        r = trace(CollectorDesign(beta_out=np.radians(bo)), gaussian_source(), 40, 48)
        rim.append(
            {
                "beta_out_deg": bo,
                "geometric_2pi": r.efficiency["geometric_2pi"],
                "inband_mean_R": r.efficiency["inband_mean_reflectance"],
                "inband_ce_2pi": r.efficiency["inband_ce_2pi"],
                "if_na": r.design["if_na"],
                "outer_diameter_m": r.design["outer_diameter_m"],
            }
        )
    pd.DataFrame(rim).to_csv(OUT / "rim_sweep.csv", index=False)
    S["rim_sweep"] = rim

    # 7. figure error -> IF spot and wavefront
    fe = []
    for amp in (0, 10e-9, 30e-9, 100e-9, 300e-9, 1000e-9):
        r = trace(CollectorDesign(figure=FigureError(astig=amp)), gaussian_source(), 48, 72)
        sp = if_spot(r)
        w = r.pupil.power.sum(1)
        Wrms = float(np.sqrt(np.sum(w * r.rays["W"] ** 2) / w.sum()))
        fe.append(
            {
                "astig_nm": amp * 1e9,
                "if_rms_spot_um": sp["rms_radius_m"] * 1e6,
                "wavefront_rms_nm": Wrms * 1e9,
                "inband_delivered_W": r.efficiency["inband_delivered_W"],
            }
        )
    pd.DataFrame(fe).to_csv(OUT / "figure_error.csv", index=False)
    S["figure_error"] = fe
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    x = [f["astig_nm"] for f in fe[1:]]
    ax.loglog(x, [f["if_rms_spot_um"] for f in fe[1:]], "o-", color=pl.SERIES[0], lw=2)
    ax.set_xlabel("figure error amplitude (astigmatism) [nm]")
    ax.set_ylabel("RMS spot radius at IF [µm]")
    ax.set_title("Figure error blurs the intermediate focus linearly")
    pl.save(fig, IMG / "collector_figure_error.png")

    # 8. validation table
    val = run_validation()
    pd.DataFrame(val).to_csv(OUT / "validation.csv", index=False)
    S["validation"] = {"passed": sum(v["pass"] for v in val), "total": len(val)}

    (OUT / "summary.json").write_text(json.dumps(S, indent=1, default=float))
    print(json.dumps({k: S[k] for k in ("bragg", "gamma_optimum", "validation")}, indent=1))
    for s_ in spec:
        print(s_)
    for n, v in S["collector"].items():
        print(
            n,
            {
                k: round(v[k], 4)
                for k in (
                    "geometric_2pi",
                    "inband_mean_reflectance",
                    "inband_ce_2pi",
                    "inband_delivered_W",
                )
            },
        )
    print(rim)
    print(fe)


if __name__ == "__main__":
    main()
