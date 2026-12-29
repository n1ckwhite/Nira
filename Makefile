PYTHON ?= python3
.PHONY: setup run migrate test lint smoke check backup

setup run migrate test lint smoke check:
	$(PYTHON) scripts/dev.py $@

backup:
	@$(PYTHON) scripts/dev.py backup --db "$${DB:?Set DB}" --output "$${OUTPUT:?Set OUTPUT}"
