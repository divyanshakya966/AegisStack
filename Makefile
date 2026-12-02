.PHONY: help setup install install-system install-dev uninstall lock run serve test test-cov lint format typecheck check clean analyze review refactor deps sast index export monitor audit sbom docker-build docker-run deb rpm packages

DIR ?= .
FORMATS ?= md,html,pdf
LOG ?= /var/log/auth.log
IMAGE ?= aegisstack:dev

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

setup:  ## Create a virtual environment and install AegisStack with every extra
	python3 -m venv venv
	./venv/bin/pip install --upgrade pip
	./venv/bin/pip install -e ".[dev,web]"
	@echo "✅ Setup complete. Run: source venv/bin/activate"

install:  ## Install AegisStack in editable mode with the `aegis` command
	python3 -m pip install -e ".[web]"

install-system:  ## Install AegisStack system-wide (no editable mode)
	python3 -m pip install .

install-dev:  ## Install AegisStack with the development and test tooling
	python3 -m pip install -e ".[dev,web]"

uninstall:  ## Remove the installed AegisStack package
	python3 -m pip uninstall -y aegisstack

lock:  ## Generate the hash-pinned lock file
	python3 -m pip install --upgrade pip-tools
	pip-compile --generate-hashes --strip-extras --extra dev --extra web \
		--output-file requirements.lock pyproject.toml

run:  ## Start the interactive agent
	aegis

run-code:  ## Start with codellama model
	aegis --model codellama

serve:  ## Start the local web dashboard
	aegis --serve

test:  ## Run all tests
	pytest tests/ -v

test-cov:  ## Run tests with a coverage report
	pytest tests/ -v --cov=src/aegisstack --cov-report=html
	@echo "Coverage report: htmlcov/index.html"

lint:  ## Run the ruff linter
	ruff check .

format:  ## Format the code with black
	black . --line-length 120

typecheck:  ## Run the mypy type checker
	mypy

check: lint typecheck test  ## Run every local quality gate

clean:  ## Remove caches and temporary files
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage reports 2>/dev/null || true
	rm -rf .rpmbuild .debian-build dist 2>/dev/null || true
	@echo "✅ Cleaned"

analyze:  ## Analyze a log file (usage: make analyze LOG=/path/to/log)
	@test -n "$(LOG)" || (echo "Usage: make analyze LOG=/path/to/log" && exit 1)
	aegis --analyze-log $(LOG)

review:  ## Review code for issues (usage: make review FILE=myfile.py)
	@test -n "$(FILE)" || (echo "Usage: make review FILE=myfile.py" && exit 1)
	aegis --review-code $(FILE)

refactor:  ## Suggest refactoring steps (usage: make refactor FILE=myfile.py)
	@test -n "$(FILE)" || (echo "Usage: make refactor FILE=myfile.py" && exit 1)
	aegis --refactor $(FILE)

deps:  ## Audit dependencies (usage: make deps DIR=.)
	aegis --deps $(DIR)

sast:  ## Run static analysis (usage: make sast DIR=src)
	aegis --sast $(DIR)

index:  ## Index a project into the knowledge base (usage: make index DIR=.)
	aegis --index $(DIR)

export:  ## Export the latest report (usage: make export FORMATS=md,html,pdf)
	aegis --export latest --formats $(FORMATS)

monitor:  ## Watch a log file for threats (usage: make monitor LOG=/var/log/auth.log)
	aegis --monitor $(LOG)

audit:  ## Audit the locked dependency set for known vulnerabilities
	python3 -m pip install --upgrade pip-audit
	pip-audit --requirement requirements.lock --strict --progress-spinner off

sbom:  ## Generate a CycloneDX SBOM for the project
	python3 -m pip install --upgrade cyclonedx-bom
	cyclonedx-py environment --outfile aegisstack-sbom.json --output-format JSON

docker-build:  ## Build the container image (usage: make docker-build IMAGE=aegisstack:dev)
	docker build --build-arg APP_VERSION=dev -t $(IMAGE) .

docker-run:  ## Run the container image (usage: make docker-run IMAGE=aegisstack:dev)
	docker run --rm -p 127.0.0.1:8000:8000 $(IMAGE)

deb:  ## Build a Debian package for Kali and Ubuntu
	./packaging/debian/build.sh

rpm:  ## Build an RPM package for Fedora and RHEL
	./packaging/rpm/build.sh

packages: deb rpm  ## Build both the Debian and the RPM packages
