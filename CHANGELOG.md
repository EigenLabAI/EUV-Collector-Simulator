# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-12-07

### Fixed
- In-band power was overstated. The 2 % band was integrated by summing the whole
  trapezoid weights of the spectral nodes inside it, so each edge node also carried
  the half interval lying outside the band. `collector.band_weights` now integrates
  the piecewise-linear spectrum over the band exactly, whatever the grid. Found when
  the engine was coupled to a source with a grid that is fine inside the band and
  coarse outside, where the error was 5 %.

### Changed
- Numbers that depend on the band move with the fix (default design, per 100 W
  emitted): in-band emitted 41.07 → 40.35 W, delivered with the graded coating
  9.43 → 9.27 W and with the uniform coating 1.49 → 1.46 W. Collection efficiencies
  are ratios and move in the fourth digit (45.93 → 45.95 % graded).
- Five validation checks of the band integral (25 in total).

## [0.1.0] - 2026-12-06

### Added
- Optical constants of Mo, Si, Ru, MoSi2, B4C and any formula from the Henke/CXRO
  atomic scattering factors (via `periodictable`), in the n = 1 − δ + iβ convention.
- Multilayer solvers: characteristic matrices (s, p, unpolarised) and the Parratt
  recursion with Névot–Croce roughness; field-integral absorption per layer.
- Mo/Si designs (ideal; realistic with MoSi2 interlayers, roughness and Ru cap),
  refraction-corrected Bragg period, period and Γ optimisation, bandwidth.
- Ellipsoidal collector: exact ray–surface hits, specular reflection, laterally
  graded or uniform coating, figure errors (astigmatism, coma, spherical, tilt).
- Ring quadrature with exact cell solid angles and a Monte Carlo alternative; a power
  budget that closes to machine precision; IF spot and angular profile.
- Self-contained foundation (`euv_collector.common`): units with Pint at the
  boundary, frames, data contracts, HDF5 + manifest provenance, numerics.
- `euv-collector` CLI (`run`, `validate`, `reflectivity`, `info`), YAML configs.
- 20-check validation suite, pytest suite, Streamlit app with AppTest and
  Playwright end-to-end tests, CI on Linux and macOS.
