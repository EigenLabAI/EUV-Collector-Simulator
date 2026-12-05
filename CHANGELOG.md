# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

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
