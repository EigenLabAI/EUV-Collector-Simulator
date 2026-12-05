"""EUV Collector Simulator: interactive front end (LithoSim engine 02).

Run with ``streamlit run app/streamlit_app.py``.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from euv_collector import plotting as pl
from euv_collector.collector import if_angular_profile, if_spot
from euv_collector.materials import attenuation_length, delta_beta, material
from euv_collector.multilayer import (
    absorption_profile,
    bandwidth,
    ideal_mosi,
    optimize_period,
    realistic_mosi,
    reflectance,
)
from euv_collector.run import build, merged
from euv_collector.run import run as run_collector

ROOT = Path(__file__).resolve().parents[1]
IMAGES = ROOT / "docs" / "images"
RESULTS = ROOT / "results" / "collector"
WL0 = 13.5e-9

st.set_page_config(page_title="EUV Collector Simulator", page_icon="🔆", layout="wide")


# ------------------------------------------------------------------ cached
@st.cache_data(show_spinner=False)
def summary() -> dict:
    p = RESULTS / "summary.json"
    return json.loads(p.read_text()) if p.exists() else {}


def design_from(
    preset: str, n_periods: int, gamma: float, roughness_nm: float, cap_nm: float, interlayers: bool
):
    kw = dict(n_periods=n_periods, gamma=gamma, roughness=roughness_nm * 1e-9)
    if preset == "realistic":
        kw["cap_thickness"] = cap_nm * 1e-9
        kw["cap"] = "Ru" if cap_nm > 0 else None
        if not interlayers:
            kw["interlayer"] = None
        return realistic_mosi(**kw)
    return ideal_mosi(**kw)


@st.cache_data(show_spinner=False, max_entries=32)
def multilayer_study(preset, n_periods, gamma, roughness_nm, cap_nm, interlayers, wl_nm, angle_deg):
    d = design_from(preset, n_periods, gamma, roughness_nm, cap_nm, interlayers)
    wl, th = wl_nm * 1e-9, np.radians(angle_deg)
    per, Rmax = optimize_period(d, wl, th)
    d = d.with_(period=per)
    stack = d.stack()
    grid = np.linspace(12.5e-9, 14.5e-9, 401)
    R_wl = reflectance(stack, grid, th)
    bw = bandwidth(stack, grid, th)
    ang = np.radians(np.linspace(0, 30, 121))
    R_th = np.array([float(reflectance(stack, wl, a)) for a in ang])
    ab = absorption_profile(stack, wl, th)
    names = [L.material.name for L in stack.layers]
    return {
        "period": per,
        "R": Rmax,
        "grid": grid,
        "R_wl": R_wl,
        "bw": bw,
        "ang": ang,
        "R_th": R_th,
        "absorbed": ab["layers"],
        "names": names,
        "ab_R": ab["R"],
        "ab_T": ab["T"],
        "closure": ab["closure"],
        "n_layers": len(stack.layers),
        "thickness": stack.thickness,
    }


@st.cache_data(show_spinner=False, max_entries=8)
def angle_map_data(graded: bool, n_th: int = 41, n_wl: int = 121):
    d = realistic_mosi()
    per0, _ = optimize_period(d, WL0, 0.0)
    th = np.radians(np.linspace(0, 30, n_th))
    wl = np.linspace(12.5e-9, 14.5e-9, n_wl)
    R = np.empty((n_th, n_wl))
    for i, t in enumerate(th):
        per = optimize_period(d, WL0, t)[0] if graded else per0
        R[i] = reflectance(d.with_(period=per).stack(), wl, t)
    ridge = (th, wl[np.argmax(R, axis=1)])
    return R, wl, th, ridge


@st.cache_resource(show_spinner=False, max_entries=8)
def trace_cached(cfg_json: str):
    return run_collector(json.loads(cfg_json), out=None, plots=False)


def fig_bytes(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=140, bbox_inches="tight")
    return buf.getvalue()


def show(fig, key: str | None = None):
    st.pyplot(fig, clear_figure=True)


# ------------------------------------------------------------------ header
st.title("EUV Collector Simulator")
st.caption(
    "Mo/Si multilayer optics from Henke atomic scattering factors, a graded-coating "
    "ellipsoidal collector traced ray by ray, and a power budget that closes to machine "
    "precision. A standalone project, designed to plug into the LithoSim scanner simulator "
    "as its collector component."
)

tabs = st.tabs(
    [
        "Overview",
        "Multilayer designer",
        "Angle map",
        "Collector trace",
        "Validation",
        "Theory",
        "Data",
    ]
)

# ------------------------------------------------------------------ overview
with tabs[0]:
    s = summary()
    if s:
        des = {r["design"]: r for r in s.get("multilayer_designs", [])}
        col = s.get("collector", {})
        c = st.columns(4)
        ideal = next((v for k, v in des.items() if k.startswith("ideal")), None)
        real = next((v for k, v in des.items() if "Ru cap" in k or "realistic" in k), None)
        if ideal:
            c[0].metric(
                "Ideal Mo/Si peak R",
                f"{ideal['R_peak'] * 100:.1f} %",
                help="40 periods, sharp interfaces, normal incidence, 13.5 nm",
            )
        if real:
            c[1].metric(
                "Realistic stack R",
                f"{real['R_peak'] * 100:.1f} %",
                help="MoSi2 interlayers, 0.3 nm roughness, 2 nm Ru cap",
            )
        if col:
            g = col.get("graded coating", {})
            u = col.get("uniform coating", {})
            if g:
                c[2].metric(
                    "Collection efficiency (graded)",
                    f"{g.get('inband_ce_2pi', 0) * 100:.1f} %",
                    delta=f"{(g['inband_ce_2pi'] - u['inband_ce_2pi']) * 100:+.1f} pts vs uniform"
                    if u
                    else None,
                    help="in-band power at the IF / in-band power into 2π sr",
                )
                c[3].metric(
                    "In-band power at IF",
                    f"{g.get('inband_delivered_W', 0):.2f} W",
                    help="per 100 W emitted (all wavelengths, 4π sr)",
                )
    st.markdown(
        "**What it does.** The collector is the first mirror of an EUV scanner: a large "
        "near-normal-incidence ellipsoid that gathers 13.5 nm light from the plasma at "
        "one focus and images it to the intermediate focus (IF). Its Mo/Si coating "
        "reflects only within a narrow band and a narrow range of angles, so the period "
        "must vary across the mirror. This app lets you design that coating, see why "
        "grading matters, trace the collector and check every number against an "
        "independent solver or a closed form."
    )
    imgs = [
        ("collector_mirror_3d.png", "Graded collector, coloured by local period"),
        ("collector_cross_section.png", "Rays from the plasma (F1) to the IF (F2)"),
        ("collector_spectra.png", "Mo/Si reflectance: ideal to realistic"),
        ("collector_budget.png", "Where the emitted power goes"),
    ]
    cols = st.columns(2)
    for i, (f, cap) in enumerate(imgs):
        if (IMAGES / f).exists():
            cols[i % 2].image(str(IMAGES / f), caption=cap, width="stretch")

# ------------------------------------------------------------------ multilayer
with tabs[1]:
    left, right = st.columns([1, 2.4])
    with left:
        preset = st.radio(
            "Stack",
            ["realistic", "ideal"],
            horizontal=True,
            key="ml_preset",
            help="ideal: sharp Mo/Si; realistic: interlayers, roughness, Ru cap",
        )
        n_periods = st.slider("Periods N", 5, 80, 40, key="ml_n")
        gamma = st.slider("Γ (Mo fraction of the period)", 0.20, 0.60, 0.40, 0.01, key="ml_gamma")
        rough = st.slider(
            "Interface roughness σ [nm]",
            0.0,
            1.0,
            0.3 if preset == "realistic" else 0.0,
            0.05,
            key=f"ml_rough_{preset}",
        )
        cap = st.slider("Ru cap [nm]", 0.0, 4.0, 2.0, 0.1, key="ml_cap", disabled=preset == "ideal")
        il = st.checkbox(
            "MoSi₂ interlayers (1.0 / 0.5 nm)", True, key="ml_il", disabled=preset == "ideal"
        )
        wl_nm = st.number_input("Design wavelength [nm]", 12.5, 14.5, 13.5, 0.05, key="ml_wl")
        ang = st.slider("Incidence angle θ [°]", 0.0, 30.0, 0.0, 0.5, key="ml_angle")
    with st.spinner("Optimising the period and solving the stack…"):
        m = multilayer_study(preset, n_periods, gamma, rough, cap, il, wl_nm, ang)
    with right:
        c = st.columns(4)
        c[0].metric("Optimal period d", f"{m['period'] * 1e9:.3f} nm")
        c[1].metric("Peak R at design λ, θ", f"{m['R'] * 100:.2f} %")
        c[2].metric("Bandwidth (FWHM)", f"{m['bw']['fwhm'] * 1e9:.3f} nm")
        c[3].metric(
            "Energy closure R+T+A−1",
            f"{m['closure']:.1e}",
            help="field-integral absorption, s polarisation, smooth interfaces",
        )
        sub = st.tabs(["R(λ)", "R(θ)", "Absorption by depth"])
        with sub[0]:
            show(
                pl.spectra(
                    {f"d = {m['period'] * 1e9:.3f} nm, θ = {ang:g}°": m["R_wl"]},
                    m["grid"],
                    "Reflectance spectrum (unpolarised)",
                )
            )
        with sub[1]:
            import matplotlib.pyplot as plt

            fig, ax = plt.subplots(figsize=(7, 3.6))
            ax.plot(np.degrees(m["ang"]), m["R_th"] * 100, color=pl.SERIES[0], lw=2)
            ax.axvline(ang, color=pl.SERIES[1], lw=1.2, ls="--", label="design angle")
            ax.set_xlabel("incidence angle θ [°]")
            ax.set_ylabel(f"R at {wl_nm:g} nm [%]")
            ax.set_title("Angular acceptance of a fixed-period stack")
            ax.legend(fontsize=8)
            show(fig)
        with sub[2]:
            import matplotlib.pyplot as plt

            fig, ax = plt.subplots(figsize=(7, 3.6))
            a = m["absorbed"] * 100
            colors = [
                pl.SERIES[["Si", "Mo", "MoSi2", "Ru"].index(n)]
                if n in ("Si", "Mo", "MoSi2", "Ru")
                else "#999999"
                for n in m["names"]
            ]
            ax.bar(np.arange(len(a)), a, color=colors, width=1.0, edgecolor="white", linewidth=0.3)
            for nm in dict.fromkeys(m["names"]):
                ax.bar([], [], color=colors[m["names"].index(nm)], label=nm)
            ax.set_xlabel("layer index (0 = top)")
            ax.set_ylabel("absorbed [% of incident]")
            ax.set_title(
                f"Absorption per layer: total {a.sum():.1f} %, R = "
                f"{m['ab_R'] * 100:.1f} % (s-pol, smooth)"
            )
            ax.legend(fontsize=8, ncol=4)
            show(fig)
        st.caption(
            f"{m['n_layers']} layers, total thickness {m['thickness'] * 1e9:.1f} nm. "
            "Optical constants: Henke/CXRO tables via the periodictable package."
        )
    with st.expander("Optical constants at the design wavelength"):
        rows = []
        for name in ("Mo", "Si", "Ru", "MoSi2", "B4C"):
            mat = material(name)
            dl, be = delta_beta(mat, wl_nm * 1e-9)
            rows.append(
                {
                    "material": name,
                    "δ": float(dl),
                    "β": float(be),
                    "attenuation length [nm]": float(attenuation_length(mat, wl_nm * 1e-9)) * 1e9,
                }
            )
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

# ------------------------------------------------------------------ angle map
with tabs[2]:
    st.markdown(
        "Reflectance of the realistic stack against wavelength and incidence angle. With "
        "one period for the whole mirror, the peak walks off 13.5 nm as θ grows (Bragg: "
        "λ ∝ d cos θ). Grading the period with angle keeps the peak on the line."
    )
    graded = st.toggle("Graded period d(θ)", value=False, key="am_graded")
    with st.spinner("Computing R(θ, λ)…"):
        R, wl, th, ridge = angle_map_data(graded)
    show(
        pl.angle_map(
            R, wl, th, ridge, "graded period" if graded else "fixed period (θ = 0 optimum)"
        )
    )
    i135 = int(np.argmin(np.abs(wl - WL0)))
    st.caption(
        f"R at 13.5 nm, θ = 30°: {R[-1, i135] * 100:.1f} % "
        f"({'graded' if graded else 'fixed period'})."
    )

# ------------------------------------------------------------------ trace
with tabs[3]:
    left, right = st.columns([1, 2.4])
    with left:
        st.markdown("**Geometry**")
        L = st.slider("Focal distance F1–F2 [m]", 0.6, 2.0, 1.0, 0.05, key="tr_L")
        v = st.slider("Vertex distance from F1 [m]", 0.10, 0.40, 0.20, 0.01, key="tr_v")
        b_in = st.slider(
            "Inner angle β_in [°]",
            2.0,
            20.0,
            8.0,
            0.5,
            key="tr_bin",
            help="polar angle from the axis; sets the central hole",
        )
        b_out = st.slider("Rim angle β_out [°]", 40.0, 85.0, 75.0, 1.0, key="tr_bout")
        st.markdown("**Coating**")
        tr_preset = st.radio("Stack", ["realistic", "ideal"], horizontal=True, key="tr_preset")
        tr_graded = st.checkbox("Graded period", True, key="tr_graded")
        st.markdown("**Figure error (peak, nm)**")
        astig = st.slider("Astigmatism", 0.0, 50.0, 0.0, 1.0, key="tr_astig")
        coma = st.slider("Coma", 0.0, 50.0, 0.0, 1.0, key="tr_coma")
        st.markdown("**Sampling**")
        n_beta = st.select_slider("Rings", [20, 30, 40, 60, 80], 40, key="tr_nbeta")
        n_phi = st.select_slider("Azimuths", [24, 36, 48, 72], 48, key="tr_nphi")
        go = st.button("Trace collector", type="primary", key="tr_run")
    cfg = {
        "geometry": {
            "L": f"{L} m",
            "vertex": f"{v} m",
            "beta_in": f"{b_in} deg",
            "beta_out": f"{b_out} deg",
        },
        "coating": {"preset": tr_preset, "graded": tr_graded},
        "figure": {k: f"{x} nm" for k, x in (("astig", astig), ("coma", coma)) if x > 0},
        "sampling": {"method": "quadrature", "n_beta": n_beta, "n_phi": n_phi, "seed": 0},
    }
    key = json.dumps(cfg, sort_keys=True)
    if go:
        st.session_state["tr_cfg"] = key
    with right:
        if "tr_cfg" not in st.session_state:
            st.info("Set the geometry and press **Trace collector**.")
        else:
            if st.session_state["tr_cfg"] != key:
                st.warning(
                    "Settings changed since the last trace: press Trace collector to update."
                )
            with st.spinner("Tracing rays and closing the power budget…"):
                out = trace_cached(st.session_state["tr_cfg"])
            res, met = out["result"], out["metrics"]
            _, _, design = build(json.loads(st.session_state["tr_cfg"]))
            dsc = res.design
            c = st.columns(4)
            c[0].metric("In-band CE (2π)", f"{met['inband_ce_2pi'] * 100:.1f} %")
            c[1].metric(
                "In-band at IF", f"{met['inband_delivered_W']:.2f} W", help="per 100 W emitted"
            )
            c[2].metric("IF numerical aperture", f"{dsc['if_na']:.3f}")
            c[3].metric("Budget closure", f"{met['budget_closure_residual_W']:.1e} W")
            c = st.columns(4)
            c[0].metric("Mean in-band R", f"{met['inband_mean_reflectance'] * 100:.1f} %")
            c[1].metric("Collected solid angle", f"{met['geometric_2pi'] * 100:.1f} % of 2π")
            c[2].metric("Outer diameter", f"{dsc['outer_diameter_m']:.3f} m")
            spot = if_spot(res)
            c[3].metric("IF RMS spot", f"{spot['rms_radius_m'] * 1e6:.3f} µm")
            sub = st.tabs(
                ["3D mirror", "Cross-section", "Power budget", "IF profile", "Grading", "Downloads"]
            )
            with sub[0]:
                show(pl.mirror_3d(res, design))
            with sub[1]:
                show(pl.cross_section(res, design))
            with sub[2]:
                show(pl.budget({"this design": res}))
                st.dataframe(
                    pd.DataFrame([{k: v for k, v in res.budget.items()}]).T.rename(
                        columns={0: "W"}
                    ),
                    width="stretch",
                )
            with sub[3]:
                show(pl.if_profile({"this design": if_angular_profile(res)}))
            with sub[4]:
                show(pl.grading(res))
            with sub[5]:
                st.download_button(
                    "Power budget (CSV)",
                    pd.DataFrame([res.budget]).to_csv(index=False),
                    "budget.csv",
                    "text/csv",
                    key="dl_budget",
                )
                st.download_button(
                    "Metrics and config (JSON)",
                    json.dumps(
                        {"config": merged(json.loads(st.session_state["tr_cfg"])), "metrics": met},
                        indent=1,
                        default=float,
                    ),
                    "collector_run.json",
                    "application/json",
                    key="dl_metrics",
                )
                st.code("euv-collector run --config my.yaml --out runs/my_design", language="bash")
                st.caption(
                    "The command-line run also writes collector.h5 (the IF pupil "
                    "with units and axes) and a provenance manifest."
                )

# ------------------------------------------------------------------ validation
with tabs[4]:
    st.markdown(
        "Every solver is checked against a closed form or an independent code. The suite "
        "takes about 15 s."
    )
    if st.button("Run validation suite", key="val_run"):
        from euv_collector.validation import run_validation

        with st.spinner("Running checks…"):
            st.session_state["val_rows"] = run_validation()
    rows = st.session_state.get("val_rows")
    if rows is None and (RESULTS / "validation.csv").exists():
        rows = pd.read_csv(RESULTS / "validation.csv").to_dict("records")
        st.caption("Showing the stored results from results/collector/validation.csv.")
    if rows:
        df = pd.DataFrame(rows)
        n_pass = int(df["pass"].sum())
        st.metric("Checks passed", f"{n_pass} / {len(df)}")
        df["result"] = np.where(df["pass"], "✅ pass", "❌ fail")
        st.dataframe(
            df[["result", "check", "value", "kind", "limit"]], hide_index=True, width="stretch"
        )

# ------------------------------------------------------------------ theory
with tabs[5]:
    st.markdown("**Optical constants.** Henke atomic scattering factors give the complex index")
    st.latex(
        r"n = 1 - \delta + i\beta,\qquad \delta + i\beta = \frac{r_e \lambda^2}{2\pi}"
        r"\sum_j n_j \left(f_1^{(j)} + i f_2^{(j)}\right)"
    )
    st.markdown(
        "**Thin-film stack.** Each layer contributes a characteristic matrix "
        r"(time convention $e^{-i\omega t}$), with $\delta_j = k_{z,j} d_j$ and "
        "admittance $Y_j$ ($k_{z,j}$ for s, $k_{z,j}/n_j^2$ for p):"
    )
    st.latex(
        r"M_j = \begin{pmatrix} \cos\delta_j & -\tfrac{i}{Y_j}\sin\delta_j \\ "
        r"-i Y_j \sin\delta_j & \cos\delta_j \end{pmatrix},\qquad "
        r"r = \frac{Y_0 m_{11} + Y_0 Y_s m_{12} - m_{21} - Y_s m_{22}}"
        r"{Y_0 m_{11} + Y_0 Y_s m_{12} + m_{21} + Y_s m_{22}}"
    )
    st.markdown("**Parratt recursion with Névot–Croce roughness** (independent second solver):")
    st.latex(
        r"R_j = \frac{r_{j,j+1} + R_{j+1} e^{2 i k_{z,j+1} d_{j+1}}}"
        r"{1 + r_{j,j+1} R_{j+1} e^{2 i k_{z,j+1} d_{j+1}}},\qquad "
        r"r_{j,j+1} \to r_{j,j+1}\, e^{-2 k_{z,j} k_{z,j+1} \sigma^2}"
    )
    st.markdown(
        "**Bragg condition with refraction**, which sets the period for each incidence angle:"
    )
    st.latex(r"m\lambda = 2 d \cos\theta \sqrt{1 - \frac{2\bar\delta}{\cos^2\theta}}")
    st.markdown(
        "**Ellipsoidal collector.** Foci F1 (plasma) and F2 (IF) a distance $L$ apart; "
        "a ray hitting the surface is reflected specularly about the inward normal:"
    )
    st.latex(
        r"\frac{x^2 + y^2}{b^2} + \frac{(z - c)^2}{a^2} = 1,\quad c = \tfrac{L}{2},"
        r"\quad \mathbf{d}' = \mathbf{d} - 2(\mathbf{d}\cdot\mathbf{n})\mathbf{n}"
    )
    st.markdown(
        r"**Power budget.** With spectral power $S(\lambda)$ and angular weight "
        r"$w(\Omega)$, power delivered to the IF is"
    )
    st.latex(
        r"P_{\mathrm{IF}} = \int S(\lambda) \int_{\Omega_c} w(\Omega)\, "
        r"R\big(\lambda, \theta_i(\Omega), d(\Omega)\big)\, d\Omega\, d\lambda,"
        r"\qquad \mathrm{CE}_{2\pi} = \frac{P_{\mathrm{IF}}^{\mathrm{in\text{-}band}}}"
        r"{P_{2\pi}^{\mathrm{in\text{-}band}}}"
    )
    st.markdown(
        "The emitted power is split exactly into forward hemisphere, central hole, "
        "beyond the rim, coating loss and delivered; the residual is reported as "
        "*budget closure*."
    )
    st.markdown(
        "**Figure error** (small-slope approximation): a surface height error "
        r"$\Delta z$ adds the reflected wavefront error"
    )
    st.latex(r"W = 2\, \Delta z \cos\theta_i")

# ------------------------------------------------------------------ data
with tabs[6]:
    st.markdown("Result tables from `experiments/collector_studies.py`.")
    files = sorted(RESULTS.glob("*.csv")) if RESULTS.exists() else []
    if files:
        pick = st.selectbox("Table", [f.name for f in files], key="data_pick")
        df = pd.read_csv(RESULTS / pick)
        st.dataframe(df, hide_index=True, width="stretch")
        st.download_button("Download CSV", df.to_csv(index=False), pick, "text/csv", key="dl_csv")
    else:
        st.info("No stored results: run `python experiments/collector_studies.py`.")
