# Convenience targets for macOS/Linux. On Windows, run the commands in docs/SETUP.md directly.
PY ?= python3
VENV = .venv
BIN = $(VENV)/bin

.PHONY: setup models seed api web simulate test test-api test-edge typecheck

setup:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -e face_core -e "api[dev]" -e "edge[dev]" tzdata
	cd web && npm install

models:
	$(BIN)/python -m face_core.download

seed:
	cd api && ../$(BIN)/python -m app.manage seed --reset

api:
	cd api && ../$(BIN)/uvicorn app.main:app --reload --port 8000

web:
	cd web && npm run dev

simulate:
	cd edge && ../$(BIN)/python -m edge --config config.example.yaml simulate --count 30 --interval 3

test: test-api test-edge typecheck

test-api:
	cd api && ../$(BIN)/pytest -q

test-edge:
	cd edge && ../$(BIN)/pytest -q

typecheck:
	cd web && npx tsc -b
