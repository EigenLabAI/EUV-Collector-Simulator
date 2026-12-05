# Contributing

Thanks for your interest. Bug reports, physics corrections, new materials or coating
designs, new validation cases, collector geometries and documentation fixes are all
welcome.

## Development setup

You need Python ≥ 3.11. Everything is pure Python (NumPy/SciPy; `periodictable` ships
the Henke/CXRO scattering factors; `tmm` is used only for cross-checks).

```bash
git clone https://github.com/CommonCapital/EUV-Collector-Simulator.git
cd EUV-Collector-Simulator
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Before you open a pull request

```bash
ruff check . && ruff format --check .        # lint and formatting
pytest                                        # physics, foundation, CLI, AppTest
euv-collector validate                        # 20 closed-form / independent-solver checks
playwright install chromium && pytest -m e2e  # browser end-to-end tests
```

## Ground rules

- **Units.** Everything inside the package is SI (metres, watts, radians). Unit strings
  such as `"13.5 nm"` are accepted only at the configuration boundary (`to_si`).
- **Validate new physics.** A new solver, material model or geometry needs a test
  against a closed form, an independent code or a convergence study, and ideally a new
  entry in `validation.py`.
- **Report numbers honestly.** If a change moves a README number, regenerate it with
  `make studies` and say so in the pull request, including when it gets worse.
- **Self-contained.** The project must keep working on its own; do not add a
  dependency on another simulator package.
- Update `CHANGELOG.md` under *Unreleased*.

By contributing you agree that your work is released under the MIT licence and that
you follow the [Code of Conduct](CODE_OF_CONDUCT.md).
