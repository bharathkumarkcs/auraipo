WAVE ?= 1

.PHONY: test lint eval-smoke bench up down docker-up release-check traceability nightly accept-part1 accept-part2 accept-part3 accept-all

PYTHON := $(if $(wildcard .venv/Scripts/python.exe),.venv/Scripts/python.exe,python)
BACKEND_PYTHON := $(if $(wildcard .venv/Scripts/python.exe),../.venv/Scripts/python.exe,python)

test:
	cd backend && $(BACKEND_PYTHON) -m pytest -m "unit or contract or module" --cov=app --cov-report=term-missing

lint:
	cd backend && $(BACKEND_PYTHON) -m ruff check app tests
	cd backend && $(BACKEND_PYTHON) -m black --check app tests
	cd backend && $(BACKEND_PYTHON) -m mypy app
	$(PYTHON) tools/no_float_lint.py
	$(PYTHON) tools/licence_gate.py

eval-smoke:
	$(PYTHON) eval/scorecard.py --smoke

bench:
	$(PYTHON) tools/bench_llm.py

up:
	$(PYTHON) run.py

docker-up:
	$(MAKE) -f Makefile.docker up

down:
	$(MAKE) -f Makefile.docker down

release-check:
	$(PYTHON) tools/public_release_check.py

traceability:
	$(PYTHON) tools/gen_traceability.py

nightly:
	cd backend && $(BACKEND_PYTHON) -m pytest -q
	cd backend && $(BACKEND_PYTHON) -m ruff check app tests
	cd backend && $(BACKEND_PYTHON) -m black --check app tests
	cd backend && $(BACKEND_PYTHON) -m mypy .
	$(PYTHON) tools/licence_gate.py
	$(PYTHON) tools/no_float_lint.py
	$(PYTHON) tools/confidential_guard.py --history
	-$(PYTHON) tools/public_release_check.py --quiet
	PYTHONPATH=. $(PYTHON) eval/scoring/run_draft_stub.py
	PYTHONPATH=. $(PYTHON) eval/scoring/ipo_scorer.py --gold eval/gold/tonbo_rhp_gold_draft.csv --predictions eval/scoring/extractor_stub.json --ipo tonbo_stub --dev --out eval/scoring/tonbo_stub_scores.csv --json-out eval/scoring/tonbo_stub_scores.json
	PYTHONPATH=.:backend $(PYTHON) eval/scoring/quality_traps.py --out reports/quality_traps.md --json-out eval/scoring/quality_traps.json
	PYTHONPATH=. $(PYTHON) eval/scoring/build_scorecard.py --out reports/scorecard.md

accept-part1:
	$(PYTHON) tools/accept.py --part 1 --wave $(WAVE)

accept-part2:
	$(PYTHON) tools/accept.py --part 2 --wave $(WAVE)

accept-part3:
	$(PYTHON) tools/accept.py --part 3 --wave $(WAVE)

accept-all:
	$(PYTHON) tools/accept.py --part all --wave $(WAVE)
