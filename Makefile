.PHONY: setup fmt check evals evals-check bakeoff

setup:
	uv sync
	uv run pre-commit install

fmt:
	uv run ruff format .
	uv run ruff check --fix .

# Runs exactly what CI runs.
check:
	uv run pre-commit run --all-files
	uv run mypy
	uv run pytest --cov
	$(MAKE) evals-check

# Re-measure and overwrite evals/results/latest.json. Commit the result.
evals:
	uv run python evals/measure.py > evals/results/latest.json.tmp
	mv evals/results/latest.json.tmp evals/results/latest.json

# Fail if measure.py disagrees with the committed latest.json, or a README figure disagrees with it.
evals-check:
	@tmp="$$(mktemp)"; \
	uv run python evals/measure.py > "$$tmp"; rc=$$?; \
	if [ $$rc -eq 0 ]; then diff -u evals/results/latest.json "$$tmp"; rc=$$?; fi; \
	rm -f "$$tmp"; \
	if [ $$rc -ne 0 ]; then echo "evals-check: measure.py output differs from evals/results/latest.json (run make evals)"; exit $$rc; fi
	uv run python scripts/check-readme-numbers.py

# Re-run the layout bake-off and write evals/baseline/layout-bakeoff.json. Needs Graphviz on the
# PATH, and node with the elkjs package: set ELKJS_DIR to its folder. CI does not run this.
bakeoff:
	uv run python evals/bakeoff/run.py --record

# The baselines are recorded once, by their own scripts, and CI never runs them. Each script
# refuses to repeat a held-out run, and the model script needs a go and spends model usage:
#   uv run python evals/baseline/run_tool.py --split dev
#   uv run python evals/baseline/run_llm_only.py --split dev      (calls `claude -p`, capped)
#   uv run python evals/baseline/run_cfn_diagram.py --install DIR --split dev
#   uv run python evals/baseline/record_freeze.py                  (once, before the held-out run)
