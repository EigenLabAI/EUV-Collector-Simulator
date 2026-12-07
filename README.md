# EUV Collector Simulator

[![CI](https://github.com/CommonCapital/EUV-Collector-Simulator/actions/workflows/ci.yml/badge.svg)](https://github.com/CommonCapital/EUV-Collector-Simulator/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Validation](https://img.shields.io/badge/validation-20%2F20%20checks-brightgreen)

**A tested, open simulator of the first mirror in an EUV lithography scanner.** It
computes Mo/Si multilayer reflectance from first principles (Henke atomic scattering
factors), traces a near-normal-incidence ellipsoidal collector ray by ray, grades its
coating across the mirror, and follows every watt from the plasma to the intermediate
focus (IF) in a power budget that closes to machine precision.

<p align="center">
  <img src="docs/images/collector_mirror_3d.png" width="49%" alt="Graded collector mirror coloured by local multilayer period, with rays from the plasma to the IF">
  <img src="docs/images/collector_cross_section.png" width="49%" alt="Meridional cross-section: rays from F1 (plasma) reflect off the ellipsoid to F2 (IF)">
</p>

It is a standalone project. It is also designed as the collector component of
**LithoSim**, an open multiphysics EUV scanner simulator assembled from independent
projects, alongside the
[Optical Diffraction Simulator](https://github.com/CommonCapital/Optical-Diffraction-Simulator),
the [FDTD Electromagnetic Solver](https://github.com/CommonCapital/FDTD-Electromagnetic-Solver),
the [Computational Lithography Simulator](https://github.com/CommonCapital/Computational-Lithography-Simulator)
and [Wafer-Stage Motion Control](https://github.com/CommonCapital/Wafer-Stage-Motion-Control).

---

## Contents

- [Headline results](#headline-results)
- [Quick start](#quick-start)
- [Interactive app](#interactive-app)
- [Physics and mathematics](#physics-and-mathematics)
- [Results](#results)
- [Validation](#validation)
- [Project layout](#project-layout)
- [Limitations](#limitations)
- [Citing, contributing, licence](#citing-contributing-licence)

## Headline results

All numbers are at 13.5 nm and come from `make studies` (about 20 s on an Apple M1).

| Quantity | Value |
|---|---|
| Ideal Mo/Si, 40 periods, normal incidence | **R = 72.98 %**, period 6.909 nm, FWHM 0.630 nm |
| Realistic stack (MoSi₂ interlayers, 0.3 nm roughness, 2 nm Ru cap) | **R = 70.16 %**, FWHM 0.565 nm |
| Optimal Mo fraction Γ (ideal stack) | 0.409, R = 73.00 % |
| Collector: L = 1.0 m, vertex 0.2 m, β from 8° to 75° | Ø 0.559 m, 4.60 sr (73.1 % of 2π), IF NA 0.252 |
| In-band collection efficiency CE₂π, **graded** coating | **45.9 %**, 9.27 W at the IF per 100 W emitted |
| In-band collection efficiency CE₂π, **uniform** coating | **7.2 %**, 1.46 W at the IF |
| Power-budget closure | 0 W residual (to double precision) |
| Validation suite | **25 / 25** checks pass |

Grading the multilayer period to follow the local angle of incidence is worth a factor
of **6.3** in delivered in-band power for this geometry.

## Quick start

```bash
git clone https://github.com/CommonCapital/EUV-Collector-Simulator.git
cd EUV-Collector-Simulator
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

euv-collector validate                       # 25 checks against closed forms and tmm
euv-collector reflectivity --preset realistic
euv-collector run --config configs/collector/default.yaml --out runs/collector_default
streamlit run app/streamlit_app.py           # interactive front end
```

A run writes `manifest.json` (config, config hash, package versions, git commit,
hardware, metrics), `collector.h5` (the IF pupil: ray positions, directions, spectral
power and phase, each with units and axes attributes), `budget.csv` and figures.

Configs are YAML. Numbers are SI; strings may carry units and are converted once,
with a dimension check:

```yaml
source:   {total_power: "100 W", center: "13.5 nm", fwhm: "0.6 nm", range: ["12.5 nm", "14.5 nm"], n: 81}
geometry: {L: "1.0 m", vertex: "0.2 m", beta_in: "8 deg", beta_out: "75 deg"}
coating:  {preset: realistic, graded: true}
figure:   {astig: "50 nm", rho_max: "0.3 m"}
sampling: {method: quadrature, n_beta: 60, n_phi: 72}
```

From Python:

```python
from euv_collector.multilayer import realistic_mosi, optimize_period, reflectance
from euv_collector.run import run

d = realistic_mosi()
period, R = optimize_period(d, 13.5e-9)  # 6.920 nm, 0.7016
out = run({"coating": {"graded": False}})  # uniform coating
print(out["metrics"]["inband_ce_2pi"])  # 0.0725
```

## Interactive app

`streamlit run app/streamlit_app.py` opens seven tabs: **Overview**, **Multilayer
designer** (periods, Γ, roughness, cap, interlayers, wavelength and angle, with R(λ),
R(θ) and per-layer absorption), **Angle map** (fixed versus graded period),
**Collector trace** (geometry, coating, figure error, sampling; 3D mirror,
cross-section, power budget, IF profile, grading, downloads), **Validation**,
**Theory** and **Data**.

<p align="center">
  <img src="docs/images/app_overview.png" width="49%" alt="App overview tab">
  <img src="docs/images/app_multilayer.png" width="49%" alt="App multilayer designer tab">
</p>

## Physics and mathematics

### 1. Optical constants

At EUV wavelengths every material is weakly absorbing with an index just below one.
The complex index follows from the Henke/CXRO atomic scattering factors
$f_1 + i f_2$ (shipped by the `periodictable` package), with $r_e$ the classical
electron radius and $n_j$ the number density of atom species $j$:

```math
\tilde n = 1 - \delta + i\beta, \qquad
\delta + i\beta = \frac{r_e \lambda^2}{2\pi} \sum_j n_j \left(f_1^{(j)} + i f_2^{(j)}\right)
```

The 1/e intensity attenuation length is $\ell = \lambda / (4\pi\beta)$.

### 2. Thin-film stack: characteristic matrices

With time dependence $e^{-i\omega t}$, a layer of index $n_j$ and thickness $d_j$ has
normal wavenumber $k_{z,j} = k_0 \sqrt{n_j^2 - n_0^2 \sin^2\theta_0}$ (branch chosen
so that $\mathrm{Im}\,k_{z,j} \ge 0$), phase $\delta_j = k_{z,j} d_j$ and admittance
$Y_j = k_{z,j}/k_0$ for s and $Y_j = k_0 n_j^2 / k_{z,j}$ for p polarisation. The stack matrix is the product of

```math
M_j = \begin{pmatrix} \cos\delta_j & -\dfrac{i}{Y_j}\sin\delta_j \\ -i Y_j \sin\delta_j & \cos\delta_j \end{pmatrix},
\qquad M = \prod_j M_j = \begin{pmatrix} m_{11} & m_{12} \\ m_{21} & m_{22} \end{pmatrix}
```

and, with ambient admittance $Y_0$ and substrate admittance $Y_s$,

```math
r = \frac{Y_0 m_{11} + Y_0 Y_s m_{12} - m_{21} - Y_s m_{22}}{Y_0 m_{11} + Y_0 Y_s m_{12} + m_{21} + Y_s m_{22}},
\qquad R = |r|^2
```

Unpolarised reflectance is the mean of the s and p values.

### 3. Parratt recursion with Névot–Croce roughness

The second, independent solver builds the reflection amplitude from the substrate
upward, with $R_{N} = 0$ and Fresnel coefficients $r_{j,j+1}$:

```math
R_j = \frac{r_{j,j+1} + R_{j+1}\, e^{2 i k_{z,j+1} d_{j+1}}}{1 + r_{j,j+1}\, R_{j+1}\, e^{2 i k_{z,j+1} d_{j+1}}}
```

Interface roughness of rms $\sigma$ multiplies each Fresnel coefficient by the
Névot–Croce factor:

```math
r_{j,j+1} \;\to\; r_{j,j+1}\, \exp\left(-2\, k_{z,j}\, k_{z,j+1}\, \sigma^2\right)
```

For weak index contrast this tends to the Debye–Waller form
$\exp(-2 k_{z}^2 \sigma^2)$, which the validation suite checks.

### 4. Absorption inside the stack

The field inside layer $j$ is $E(z) = a_j e^{i k_{z,j} z} + b_j e^{-i k_{z,j} z}$, with
$a_j, b_j$ from the tangential fields at its top. The absorbed fraction of a unit
incident s-wave is integrated with Simpson's rule:

```math
A_j = \frac{1}{\mathrm{Re}\,k_{z,0}} \int_0^{d_j} k_0^2\, \mathrm{Im}(n_j^2)\, |E(z)|^2\, dz,
\qquad R + T + \sum_j A_j = 1
```

The closure of this balance (Poynting's theorem) is a validation check.

### 5. Bragg condition and grading

A period $d$ with Mo fraction $\Gamma$ and thickness-weighted mean decrement
$\bar\delta = \Gamma\,\delta_{\mathrm{Mo}} + (1-\Gamma)\,\delta_{\mathrm{Si}}$ reflects
order $m$ at

```math
m\lambda = 2 d \cos\theta \sqrt{1 - \frac{2\bar\delta}{\cos^2\theta}}
```

The code starts from this period and maximises $R(\lambda, \theta)$ numerically. On a
**graded** collector the period at each point is the optimum for the local angle of
incidence $\theta_i$, so $d$ grows roughly like $1/\cos\theta_i$ toward the rim.

### 6. Ellipsoidal collector

The plasma sits at focus F1 (origin) and the IF at F2, a distance $L$ along $+z$. With
the vertex a distance $v$ behind F1, the semi-axes are $a = L/2 + v$,
$c = L/2$, $b = \sqrt{a^2 - c^2}$ and the surface is

```math
\frac{x^2 + y^2}{b^2} + \frac{(z - c)^2}{a^2} = 1
```

A ray from F1 with direction $\mathbf{u}$ hits the surface at the positive root of a
quadratic; the inward unit normal is the normalised gradient, and specular reflection
gives

```math
\mathbf{u}' = \mathbf{u} - 2\,(\mathbf{u}\cdot\mathbf{n})\,\mathbf{n},
\qquad \cos\theta_i = |\mathbf{u}\cdot\mathbf{n}|
```

Every reflected ray passes through F2 (checked to $2\times 10^{-15}$ m).

### 7. Power budget

The source has spectral power $S(\lambda)$ (Gaussian, 0.6 nm FWHM, 12.5 to 14.5 nm,
integrated with trapezoid weights) and angular weight $w(\Omega)$ (isotropic by
default). The mirror covers polar angles $\beta_{\mathrm{in}} \le \beta \le
\beta_{\mathrm{out}}$ measured from the backward axis. Rings of equal $\cos\beta$ have
exact solid angles $\Delta\Omega = \Delta\phi\,(\cos\beta_k - \cos\beta_{k+1})$, and the
delivered power is

```math
P_{\mathrm{IF}} = \int S(\lambda) \int_{\Omega_c} w(\Omega)\,
R\big(\lambda,\, \theta_i(\Omega),\, d(\Omega)\big)\, d\Omega\, d\lambda
```

The emitted power is split exactly:

```math
P_{\mathrm{emit}} = P_{\mathrm{forward}} + P_{\mathrm{hole}} + P_{\mathrm{rim}} + P_{\mathrm{coating}} + P_{\mathrm{IF}}
```

with the analytic parts (forward hemisphere, central hole, beyond rim) from
`scipy.integrate.quad`. The **in-band** collection efficiency uses the 2 % band
around 13.5 nm. The band is integrated over the band itself: every interval of the
spectral grid contributes only the part of it that lies inside, so the result does
not depend on where the nodes fall (`collector.band_weights`). Version 0.1.0 summed
the whole trapezoid weights of the nodes inside the band, which also counted the half
interval outside each edge node; that overstated the in-band power by 1.8 % on the
default grid and by more on grids that are coarse next to the band.

```math
\mathrm{CE}_{2\pi} = \frac{P_{\mathrm{IF}}^{\mathrm{in\text{-}band}}}{P_{2\pi}^{\mathrm{in\text{-}band}}}
```

### 8. Figure error

A normal surface displacement $\Delta z(x, y)$ (astigmatism, coma, spherical or tilt)
tilts the local normal by $\nabla \Delta z$, which tilts the reflected ray by twice that
angle. In the small-slope approximation it adds a reflected wavefront error

```math
W = 2\, \Delta z \cos\theta_i
```

The IF spot (rms radius) and wavefront rms follow from the traced rays.

## Results

### Optical constants at 13.5 nm

| Material | δ | β | Attenuation length [nm] |
|---|---|---|---|
| Mo | 0.0762 | 0.00644 | 167 |
| Si | 0.00100 | 0.00183 | 588 |
| Ru | 0.1133 | 0.0170 | 63 |
| MoSi₂ | 0.0307 | 0.00433 | 248 |
| B₄C | 0.0362 | 0.00515 | 209 |

Mo gives the index contrast and Si is the low-absorption spacer, which is why Mo/Si
works at 13.5 nm.

### From an ideal to a realistic Mo/Si mirror

<p align="center"><img src="docs/images/collector_spectra.png" width="75%" alt="Reflectance spectra: ideal, rough, with interlayers, with Ru cap"></p>

| Design (40 periods, period re-optimised each time) | Period [nm] | R at 13.5 nm | FWHM [nm] | In-band mean R |
|---|---|---|---|---|
| Ideal Mo/Si, sharp interfaces | 6.909 | 72.98 % | 0.630 | 71.8 % |
| + 0.3 nm roughness | 6.913 | 71.90 % | 0.612 | 70.6 % |
| + MoSi₂ interlayers (1.0 / 0.5 nm) | 6.910 | 69.08 % | 0.568 | 67.5 % |
| + 2 nm Ru cap (realistic) | 6.920 | 70.16 % | 0.565 | 68.5 % |

Roughness costs about 1 point and the interlayers about 3 more. The 2 nm Ru cap
**raises** R by about 1 point in this model (the cap adds one more reflecting interface
in phase with the stack). Real caps oxidise and collect carbon, which this model does
not include. The refraction-corrected Bragg law predicts 6.970 nm for the ideal stack,
0.88 % above the numerical optimum.

<p align="center"><img src="docs/images/collector_periods_gamma.png" width="80%" alt="Peak reflectance against number of periods and against Γ"></p>

| Periods N | 5 | 10 | 20 | 30 | 40 | 50 | 60 | 80 |
|---|---|---|---|---|---|---|---|---|
| R, ideal | 10.9 % | 31.7 % | 60.7 % | 70.3 % | 73.0 % | 73.7 % | 73.9 % | 73.9 % |
| R, realistic | 12.7 % | 30.4 % | 56.6 % | 66.9 % | 70.2 % | 71.1 % | 71.4 % | 71.5 % |

Reflectance saturates near 50 periods: deeper layers are not reached because of
absorption.

### Why the collector coating must be graded

<p align="center"><img src="docs/images/collector_angle_map.png" width="70%" alt="Reflectance against wavelength and incidence angle for a fixed period"></p>

With one period everywhere (the normal-incidence optimum), the reflectance peak moves
away from 13.5 nm as the angle of incidence grows. At 13.5 nm the realistic stack falls
from 70.2 % at 0° to 49.4 % at 10°, 1.6 % at 20° and 0.03 % at 30°, the rim of this
collector. A graded period follows the angle:

<p align="center"><img src="docs/images/collector_grading.png" width="85%" alt="Period and incidence angle against radial position on the mirror"></p>

### Collector design and power budget

| Geometry (L = 1.0 m, vertex 0.2 m, β from 8° to 75°) | Value |
|---|---|
| Semi-axes a, b | 0.700 m, 0.490 m |
| Outer / inner diameter | 0.559 m / 0.056 m |
| Collected solid angle | 4.596 sr = 73.1 % of 2π |
| Angle of incidence on the mirror | 3.3° to 30.2° |
| IF cone half-angle | 1.3° to 14.6°, NA 0.252 |

<p align="center"><img src="docs/images/collector_budget.png" width="85%" alt="Power budget bars for graded and uniform coatings"></p>

| Per 100 W emitted (all wavelengths, 4π sr) | Graded coating | Uniform coating |
|---|---|---|
| Forward hemisphere (never reaches the mirror) | 50.00 W | 50.00 W |
| Central hole | 0.49 W | 0.49 W |
| Beyond the rim | 12.94 W | 12.94 W |
| Absorbed or transmitted by the coating | 19.99 W | 32.76 W |
| Delivered to the IF (all wavelengths) | 16.58 W | 3.81 W |
| **In-band delivered** (of 40.35 W emitted in band) | **9.27 W** | **1.46 W** |
| In-band mean reflectance | 62.8 % | 9.9 % |
| **In-band CE₂π** | **45.9 %** | **7.2 %** |
| Closure residual | 0 | 0 |

<p align="center"><img src="docs/images/collector_if_profile.png" width="65%" alt="In-band radiance against cone angle at the IF"></p>

The IF sees a hollow cone: nothing below 1.3° (the central hole) and a long tail out to
14.6°.

### Rim angle: efficiency against size and NA

| β_out | Collected (of 2π) | In-band mean R | In-band CE₂π | IF NA | Outer Ø [m] |
|---|---|---|---|---|---|
| 45° | 28.3 % | 66.8 % | 18.9 % | 0.137 | 0.322 |
| 55° | 41.7 % | 65.8 % | 27.4 % | 0.172 | 0.398 |
| 65° | 56.8 % | 64.5 % | 36.6 % | 0.210 | 0.477 |
| 75° | 73.1 % | 62.8 % | 45.9 % | 0.252 | 0.559 |
| 82° | 85.1 % | 61.4 % | 52.3 % | 0.284 | 0.618 |

A larger rim collects more light at slightly lower mean reflectance (steeper
incidence) and delivers a wider IF cone, which the illuminator downstream has to
accept.

### Figure error

<p align="center"><img src="docs/images/collector_figure_error.png" width="75%" alt="IF spot and wavefront error against astigmatism amplitude"></p>

| Astigmatism amplitude | IF rms spot | Wavefront rms | In-band at IF |
|---|---|---|---|
| 0 nm | 0.000 µm | 0.0 nm | 9.270 W |
| 10 nm | 0.083 µm | 5.8 nm | 9.270 W |
| 100 nm | 0.830 µm | 58.1 nm | 9.270 W |
| 1000 nm | 8.30 µm | 581 nm | 9.270 W |

Both the spot and the wavefront scale linearly with the error amplitude, and the
delivered power does not change (the coating sees the same angles to first order).
Collector figure error matters for IF size and illuminator étendue, not for
throughput.

## Validation

`euv-collector validate` runs 25 checks against closed forms, an independent code and
convergence tests. All pass.

| Check | Result | Limit |
|---|---|---|
| Single-interface Fresnel R_s, R_p vs closed form | 7.8 × 10⁻¹⁶ | 10⁻¹⁴ |
| R_p at Brewster's angle | 3.8 × 10⁻³³ | 10⁻²⁸ |
| Lossless stack: R + T = 1 (s, p, 4 angles) | 6.7 × 10⁻¹⁶ | 10⁻¹³ |
| Quarter-wave stack R vs closed form | 0 | 10⁻¹³ |
| Beer–Lambert transmission of an index-matched absorber (rel.) | 7.6 × 10⁻⁵ | 1.2 × 10⁻⁴ |
| Characteristic matrix vs Parratt, \|Δr\| | 5.2 × 10⁻¹⁵ | 10⁻¹² |
| R and T vs the independent `tmm` package | 1.3 × 10⁻¹⁴ | 10⁻¹² |
| Poynting closure R + T + ΣA − 1 | 3.1 × 10⁻¹¹ | 10⁻⁸ |
| Optimum period vs Bragg law, 0° / 20° (rel.) | 0.88 % / 0.71 % | 2 % |
| Névot–Croce → Debye–Waller, weak contrast (rel.) | 2.2 × 10⁻⁴ | 2 × 10⁻³ |
| Every reflected ray passes through F2 [m] | 2.0 × 10⁻¹⁵ | 10⁻¹² |
| Hit points on the ellipsoid (implicit residual) | 3.3 × 10⁻¹⁶ | 10⁻¹² |
| Σ cell solid angles vs 2π(cos β_in − cos β_out) | 1.8 × 10⁻¹⁵ | 10⁻¹² |
| Normal tilt ε → reflected-ray tilt 2ε (rel.) | 2.4 × 10⁻⁸ | 10⁻⁵ |
| Power-budget closure / emitted | 0 | 10⁻¹² |
| Ring-quadrature observed order | 9.4 | ≥ 1.5 |
| Monte Carlo vs quadrature (z-score) | 0.51 | ≤ 3 |
| Uniform tilt: IF centroid shift vs small-slope estimate (rel.) | 9.4 % | 25 % |
| Band weights integrate a linear spectrum exactly on a random grid (rel.) | 0 | 10⁻¹³ |
| Band weights over the whole grid equal the trapezoid weights | 3.2 × 10⁻¹⁸ | 10⁻¹⁵ |
| In-band power of the Gaussian source vs the error function (rel.) | 7.2 × 10⁻⁴ | 2 × 10⁻³ |
| In-band power unchanged when nodes are added at the band edges (rel.) | 2.2 × 10⁻¹⁶ | 10⁻¹² |
| Summing whole node weights would overstate that band by (rel.) | 35 % | ≥ 2 % |

The last check is deliberately loose: the small-slope estimate ignores the change in
path length across the mirror, and the measured 9 % gap is that approximation's
error, not the tracer's.

## Project layout

```
src/euv_collector/
  materials.py     Henke optical constants, attenuation length
  multilayer.py    characteristic matrices, Parratt, absorption, Mo/Si designs, optimisers
  geometry.py      ellipsoid, ray hits, normals, reflection, ring quadrature, Monte Carlo
  collector.py     source spectrum, graded coating, figure error, trace, power budget, IF spot
  run.py           config-driven runs: manifest.json, collector.h5, budget.csv, figures
  validation.py    the 20-check suite
  plotting.py      figures
  common/          self-contained foundation: units, frames, contracts, provenance, numerics
configs/collector/ default, uniform coating, figure error
experiments/       collector_studies.py: every table and figure in this README
results/collector/ the study outputs (CSV + summary.json)
app/               Streamlit front end
tests/             pytest (physics, foundation, CLI, AppTest) and Playwright e2e
```

Make targets: `install`, `test`, `e2e`, `validate`, `demo`, `studies`, `results`, `app`,
`lint`, `format`, `build`.

## Limitations

- **Optical constants** come from tabulated atomic scattering factors at bulk density.
  Thin-film densities, oxidation, carbon growth and hydrogen effects are not modelled.
- **Interlayer and roughness values** are illustrative, literature-scale numbers, not
  a measured vendor recipe. Roughness is one rms value for every interface.
- **The Ru cap gain** reported above is a model result for a clean cap.
- **The source** is an isotropic (or cosine) point emitter with a Gaussian spectrum. A
  real laser-produced plasma has a finite size, anisotropic emission and out-of-band
  light, debris and heat load, none of which are included yet.
- **No spectral purity filter, no thermal deformation** of the mirror, no obscurations
  from vanes or the droplet generator.
- **Figure error** uses the small-slope approximation and a ray picture of the IF; no
  diffraction at the IF.

## Citing, contributing, licence

If you use this software, please cite it via [`CITATION.cff`](CITATION.cff). Contributions
are welcome: see [`CONTRIBUTING.md`](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md). Security reports: [`SECURITY.md`](SECURITY.md).

Released under the [MIT licence](LICENSE) © 2026 CommonCapital.
# EUV-Collector-Simulator
