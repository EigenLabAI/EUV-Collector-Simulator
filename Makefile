PY ?= python

.PHONY: install build test e2e lint format validate demo app studies results

install:      ## editable install with dev tools (pytest, ruff, streamlit, playwright, tmm)
	$(PY) -m pip install -e ".[dev]"

build:        ## wheel + sdist into dist/
	$(PY) -m pip wheel --no-deps -w dist .

lint:         ## ruff lint + format check
	ruff check . && ruff format --check .

format:
	ruff format . && ruff check . --fix

test:         ## physics, foundation, CLI and Streamlit (AppTest) tests
	$(PY) -m pytest -q

e2e:          ## browser end-to-end tests (needs: playwright install chromium)
	$(PY) -m pytest -m e2e -q

validate:     ## 20-check validation suite (closed forms + the independent tmm solver)
	$(PY) -m euv_collector validate

demo:         ## default graded collector -> runs/collector_default/
	$(PY) -m euv_collector run --config configs/collector/default.yaml --out runs/collector_default

app:          ## interactive front end
	streamlit run app/streamlit_app.py

studies:      ## every README table and figure (~20 s)
	$(PY) experiments/collector_studies.py

results: studies demo  ## all configs + studies
	$(PY) -m euv_collector run --config configs/collector/uniform_coating.yaml --out runs/collector_uniform
	$(PY) -m euv_collector run --config configs/collector/figure_error.yaml --out runs/collector_figure_error
