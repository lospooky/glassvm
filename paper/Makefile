TECTONIC ?= tectonic
LATEXINDENT ?= latexindent
PYTHON ?= python3
BUILD_DIR ?= build
RESULTS_DIR ?=
TEX_SOURCES := $(wildcard manuscript/*.tex manuscript/sections/*.tex manuscript/figures/*.tex)

.PHONY: all draft heterogeneity section5-figures check-tba final format clean

all: draft

heterogeneity:
	$(PYTHON) scripts/generate_heterogeneity.py

section5-figures:
	@test -n "$(RESULTS_DIR)" || (echo "Set RESULTS_DIR to the completed paper-run directory" >&2; exit 1)
	$(PYTHON) scripts/generate_section5_figures.py --results-dir "$(RESULTS_DIR)"

check-tba:
	$(PYTHON) scripts/check_tba.py

format:
	@set -e; for file in $(TEX_SOURCES); do \
		$(LATEXINDENT) -s -m -l=latexindent.yaml -c=build -w "$$file"; \
	done

draft:
	$(PYTHON) scripts/generate_heterogeneity.py
	$(PYTHON) scripts/check_tba.py
	mkdir -p $(BUILD_DIR)
	cd manuscript && $(TECTONIC) --outdir ../$(BUILD_DIR) main.tex

final:
	$(PYTHON) scripts/generate_heterogeneity.py
	$(PYTHON) scripts/check_tba.py --final
	mkdir -p $(BUILD_DIR)
	cd manuscript && $(TECTONIC) --outdir ../$(BUILD_DIR) main.tex

clean:
	rm -rf $(BUILD_DIR)
