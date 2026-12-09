# Agent-neutral entry points for meta-pipe. Any coding agent, CI job or human can run these;
# none of them needs a particular agent. See AGENTS.md and docs/AGENT_PORTABILITY.md.
#
#   make help
#   make status PROJECT=my-project

SHELL := /bin/bash
PROJECT ?=
STAGE ?=
P := $(if $(PROJECT),--project $(PROJECT),)

.PHONY: help setup verify init status progress check-stage skills test lint-length llm-check r-deps metapipe metapipe-test keys

help: ## list targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

setup: ## one-time environment setup (R, Python, Quarto)
	bash setup.sh

r-deps: ## install missing R packages (binaries, parallel); CHECK=1 to only report, GROUPS=core,nma
	Rscript tooling/setup/r_deps.R $(if $(CHECK),--check,) $(if $(GROUPS),--groups $(GROUPS),)

metapipe: ## install the optional metapipe R package (one-call NMA engine)
	R CMD INSTALL packages/metapipe

metapipe-test: ## metapipe tests + parity with the pipeline's R scripts (about 2 min)
	R CMD INSTALL packages/metapipe && Rscript packages/metapipe/tests/test-metapipe.R
	cd tooling/python && uv run pytest tests/test_metapipe.py -q

verify: ## check the environment
	bash verify_environment.sh

init: ## create a project skeleton: make init PROJECT=name
	@test -n "$(PROJECT)" || { echo "usage: make init PROJECT=name"; exit 2; }
	uv run tooling/python/init_project.py --name $(PROJECT)

status: ## stage-by-stage status: make status PROJECT=name
	@test -n "$(PROJECT)" || { echo "usage: make status PROJECT=name"; exit 2; }
	cd tooling/python && uv run project_status.py --project $(PROJECT) --verbose

progress: ## write projects/<name>/.progress/ snapshot (what agent hooks call)
	bash tooling/hooks/pipeline-progress.sh $(P)

check-stage: ## stage gate: make check-stage STAGE=03 [PROJECT=name]
	@test -n "$(STAGE)" || { echo "usage: make check-stage STAGE=01..10 [PROJECT=name]"; exit 2; }
	bash tooling/hooks/check-stage.sh $(P) $(STAGE)

lint-length: ## manuscript length linter: make lint-length PROJECT=name
	@test -n "$(PROJECT)" || { echo "usage: make lint-length PROJECT=name"; exit 2; }
	uv run ma-manuscript-quarto/scripts/length_lint.py --dir projects/$(PROJECT)/07_manuscript

skills: ## copy ma-*/ skills into .claude/skills (= .agents/skills); TARGET=dir for another agent
	bash tooling/sync-skills.sh $(if $(TARGET),--target $(TARGET),)

llm-check: ## show which LLM backend the scripted steps will use, and ping it
	cd tooling/python && uv run llm_backend.py "Reply with the single word OK."

keys: ## API keys: which are set (never values), template links and the cloud KEY UPLOAD message
	uv run tooling/python/import_keys_csv.py status
	uv run tooling/python/import_keys_csv.py where

test: ## Python unit tests and available R integration tests
	cd tooling/python && uv run --locked pytest -q tests
