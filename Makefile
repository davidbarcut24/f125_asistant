.PHONY: lint format typecheck test check install install-gui gui

install:
	pip install -e '.[dev]'

install-gui:
	pip install -e '.[dev,gui]'

gui:
	python -m f125_assistant --gui

lint:
	ruff check .
	ruff format --check .

format:
	ruff format .
	ruff check --fix .

typecheck:
	mypy f125_assistant/

test:
	pytest tests/ -v

cov:
	pytest tests/ -v --cov=f125_assistant --cov-report=term-missing

check: lint typecheck test
