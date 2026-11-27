# Hitbase-MRI: common commands (macOS / Linux). Run `make` for the list.
.DEFAULT_GOAL := help
PY = $(shell scripts/python.sh)

help:  ## Show this list
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-8s %s\n", $$1, $$2}'

setup:  ## One-time install: Python env, frontend packages, PACS images
	@scripts/setup.sh

start:  ## Start PACS + API + viewer and open the viewer
	@scripts/start.sh

stop:  ## Stop everything (Orthanc data is kept)
	@scripts/stop.sh

status:  ## Check which services are up
	@scripts/status.sh

logs:  ## Follow API and viewer logs
	@tail -f .run/api.log .run/frontend.log

demo:  ## Load the 10 demonstration cases (tools/demo_cases.txt) into the PACS and viewer
	@test -n "$(PY)" || exit 1
	@$(PY) tools/demo.py $(if $(CHECKPOINT),--checkpoint $(CHECKPOINT))

push:  ## Load a case into the PACS: make push CASE=BraTS-GLI-00528-101 [MASK=path.nii.gz]
	@test -n "$(CASE)" || (echo "Usage: make push CASE=<case id> [MASK=<mask.nii.gz>]"; exit 1)
	@test -n "$(PY)" || exit 1
	@$(PY) tools/push_to_pacs.py $(CASE) $(if $(MASK),--mask $(MASK))

report:  ## Rebuild docs/results and docs/img from the training logs (CPU only)
	@test -n "$(PY)" || exit 1
	@$(PY) tools/report_results.py

check:  ## Verify DICOM and prediction geometry on synthetic volumes (no data needed)
	@test -n "$(PY)" || exit 1
	@$(PY) tools/check_geometry.py

.PHONY: help setup start stop status logs demo push report check
