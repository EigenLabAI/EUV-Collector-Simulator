"""Validation suite for the collector engine (``euv-collector validate``).

Every check compares the implementation with a closed form, an exact identity,
an independent algorithm or an independent package, and has a fixed limit.
"""

from __future__ import annotations

import numpy as np

from euv_collector.common.numerics import check, observed_order

from .collector import Coating, CollectorDesign, FigureError, gaussian_source, trace
from .geometry import Ellipsoid, reflect, ring_quadrature
from .materials import VACUUM, constant
from .multilayer import (
    Layer,
    Stack,
    absorption_profile,
    bragg_period,
    ideal_mosi,
    matrix_solve,
    optimize_period,
    parratt,
    realistic_mosi,
)

WL = 13.5e-9


def _fresnel():
    n1 = 1.5
    st = Stack((), constant("glass", n1), VACUUM)
    th = np.radians(np.linspace(0, 85, 18))
    c0 = np.cos(th)
    c1 = np.sqrt(1 - (np.sin(th) / n1) ** 2)
    rs = (c0 - n1 * c1) / (c0 + n1 * c1)
    rp = (n1 * c0 - c1) / (n1 * c0 + c1)  # tangential-field convention
    es = np.max(np.abs(matrix_solve(st, 500e-9, th, "s")["R"] - rs**2))
    ep = np.max(np.abs(matrix_solve(st, 500e-9, th, "p")["R"] - rp**2))
    brewster = float(matrix_solve(st, 500e-9, np.arctan(n1), "p")["R"])
    return [
        check("single-interface Fresnel R_s vs closed form", es, 1e-14),
        check("single-interface Fresnel R_p vs closed form", ep, 1e-14),
        check("R_p at Brewster's angle", brewster, 1e-28),
    ]


def _lossless_and_quarter_wave():
    nH, nL, ns, lam = 2.3, 1.38, 1.52, 600e-9
    N = 8
    layers = []
    for _ in range(N):
        layers += [
            Layer(constant("H", nH), lam / (4 * nH)),
            Layer(constant("L", nL), lam / (4 * nL)),
        ]
    st = Stack(tuple(layers), constant("sub", ns), VACUUM)
    th = np.radians([0, 20, 40, 60])
    worst = max(
        float(
            np.max(
                np.abs(matrix_solve(st, lam, th, p)["R"] + matrix_solve(st, lam, th, p)["T"] - 1)
            )
        )
        for p in "sp"
    )
    # (H L)^N on a substrate: Y = (nH/nL)^(2N) * ns, R = ((1 - Y)/(1 + Y))^2
    Y = (nH / nL) ** (2 * N) * ns
    R_an = ((1 - Y) / (1 + Y)) ** 2
    R_num = float(matrix_solve(st, lam, 0.0, "s")["R"])
    return [
        check("lossless stack: R + T = 1 (s, p, 4 angles)", worst, 1e-13),
        check("quarter-wave stack R vs closed form", abs(R_num - R_an), 1e-13),
    ]


def _beer_lambert():
    kap, d = 0.01, 50e-9
    st = Stack((Layer(constant("absorber", 1 + 1j * kap), d),), VACUUM, VACUUM)
    T = float(matrix_solve(st, WL, 0.0, "s")["T"])
    k0 = 2 * np.pi / WL
    # index-matched real part (n = 1): only the weak reflection from kappa remains
    T_bl = np.exp(-2 * k0 * np.sqrt((1 + 1j * kap) ** 2).imag * d)
    R = float(matrix_solve(st, WL, 0.0, "s")["R"])
    return [
        check(
            "Beer–Lambert transmission of an index-matched absorber (rel.)",
            abs(T - T_bl) / T_bl,
            2 * R + 1e-6,
        )
    ]


def _solvers_agree():
    st = ideal_mosi().stack()
    wl = np.linspace(12.8e-9, 14.2e-9, 57)
    worst = 0.0
    for th in np.radians([0, 10, 25]):
        for p in "sp":
            a = matrix_solve(st, wl, th, p)["r"]
            b = parratt(st, wl, th, p)
            worst = max(worst, float(np.max(np.abs(a - b))))
    out = [
        check(
            "characteristic matrix vs Parratt recursion |Δr| (Mo/Si, s/p, 3 angles)", worst, 1e-12
        )
    ]
    try:
        import tmm
    except ImportError:  # pragma: no cover
        return out + [
            {
                "check": "tmm cross-check",
                "value": np.nan,
                "limit": np.nan,
                "kind": "skip",
                "pass": True,
            }
        ]
    ns = [complex(n) for n in st.indices(WL)]
    ds = [np.inf] + [L.thickness for L in st.layers] + [np.inf]
    w = 0.0
    for th in np.radians([0, 10, 25]):
        for p in "sp":
            t = tmm.coh_tmm(p, ns, ds, th, WL)
            m = matrix_solve(st, WL, th, p)
            w = max(w, abs(float(m["R"]) - t["R"]), abs(float(m["T"]) - t["T"]))
    return out + [check("R and T vs the independent tmm package (Mo/Si, s/p, 3 angles)", w, 1e-12)]


def _absorption():
    ap = absorption_profile(realistic_mosi(roughness=0.0).stack(), WL, 0.0)
    return [check("Poynting closure: R + T + Σ ∫ k0² Im(n²)|E|² dz − 1", abs(ap["closure"]), 1e-8)]


def _bragg():
    d = ideal_mosi()
    d_opt = optimize_period(d, WL, 0.0)[0]
    d_br = bragg_period(WL, 0.0, d)
    th = np.radians(20)
    rel20 = abs(optimize_period(d, WL, th)[0] - bragg_period(WL, th, d)) / bragg_period(WL, th, d)
    return [
        check(
            "optimum period vs refraction-corrected Bragg law, 0° (rel.)",
            abs(d_opt - d_br) / d_br,
            0.02,
        ),
        check("optimum period vs refraction-corrected Bragg law, 20° (rel.)", rel20, 0.02),
    ]


def _roughness():
    # weak-contrast interface: Névot–Croce -> Debye–Waller exp(-2 k_z^2 sigma^2) on R
    n1 = 0.999 + 0.001j
    sig = 0.5e-9
    rough = Stack((), constant("m", n1), VACUUM, substrate_roughness=sig)
    smooth = Stack((), constant("m", n1), VACUUM)
    ratio = abs(parratt(rough, WL, 0.0, "s")) ** 2 / abs(parratt(smooth, WL, 0.0, "s")) ** 2
    k = 2 * np.pi / WL
    dw = np.exp(-4 * k**2 * sig**2)
    return [
        check("Névot–Croce → Debye–Waller for weak contrast (rel.)", abs(ratio - dw) / dw, 2e-3)
    ]


def _geometry():
    E = Ellipsoid(1.0, 0.2)
    u, dO, beta, _ = ring_quadrature(np.radians(8), np.radians(75), 40, 36)
    p = E.hit(u)
    n = E.normal(p)
    d = reflect(u, n)
    from .geometry import line_distance

    miss = float(line_distance(p, d, E.f2).max())
    resid = float(np.abs(E.residual(p)).max())
    om = 2 * np.pi * (np.cos(np.radians(8)) - np.cos(np.radians(75)))
    # reflection law: rotating the normal by eps about (u x n) rotates the reflected ray by 2 eps
    from euv_collector.common.frames import rotation

    eps = 1e-4
    k = 7
    ax = np.cross(u[k], n[k])
    n2 = rotation(ax, eps) @ n[k]
    d2 = reflect(u[k : k + 1], n2[None])[0]
    ang = np.arccos(np.clip(d2 @ d[k], -1, 1))
    return [
        check("every reflected ray passes through F2 (max miss) [m]", miss, 1e-12),
        check("hit points on the ellipsoid (implicit residual)", resid, 1e-12),
        check("Σ cell solid angles vs 2π(cos β_in − cos β_out)", abs(dO.sum() - om), 1e-12),
        check("normal tilt ε → reflected-ray tilt 2ε (rel.)", abs(ang - 2 * eps) / (2 * eps), 1e-5),
    ]


def _budget_and_sampling():
    src = gaussian_source(n=21)
    des = CollectorDesign(coating=Coating(graded=True, n_table=10))
    r = trace(des, src, 24, 24)
    out = [
        check(
            "power-budget closure |residual| / emitted",
            abs(r.budget["closure_residual"]) / r.budget["emitted"],
            1e-12,
        )
    ]
    # quadrature convergence of the delivered power (observed order)
    vals = [trace(des, src, nb, 24).budget["delivered_to_if"] for nb in (8, 16, 32, 64)]
    e = [abs(v - vals[-1]) for v in vals[:-1]]
    p = observed_order(e[0], e[1]) if e[1] > 0 else np.inf
    out.append(check("ring-quadrature observed order (delivered power)", p, 1.5, ">="))
    mc = [trace(des, src, 24, 24, "mc", seed=s).budget["delivered_to_if"] for s in range(6)]
    z = abs(np.mean(mc) - vals[-1]) / (np.std(mc, ddof=1) / np.sqrt(len(mc)))
    out.append(check("Monte Carlo agrees with quadrature (z-score)", z, 3.0))
    # figure error: a uniform small tilt shifts the IF centroid by ~2 eps x path length
    eps = 2e-6
    rt = trace(CollectorDesign(coating=des.coating, figure=FigureError(tilt_x=eps)), src, 24, 24)
    from .collector import if_spot

    w = rt.pupil.power.sum(1)
    path = np.linalg.norm(rt.rays["hit"] - des.ellipsoid.f2[None], axis=1)
    pred = float(np.sum(w * path) / w.sum()) * 2 * eps
    got = float(abs(if_spot(rt)["centroid_m"][0]))
    out.append(
        check(
            "uniform figure tilt: IF centroid shift vs small-slope estimate 2ε·path (rel.)",
            abs(got - pred) / pred,
            0.25,
        )
    )
    return out


def run_validation() -> list[dict]:
    rows = []
    for f in (
        _fresnel,
        _lossless_and_quarter_wave,
        _beer_lambert,
        _solvers_agree,
        _absorption,
        _bragg,
        _roughness,
        _geometry,
        _budget_and_sampling,
    ):
        rows += f()
    return rows
