# One-command execution contract:
#   make run   -> builds nothing, runs the full pipeline end-to-end (< 5 s)
#   make test  -> the automated suite
#   make bench -> throughput measurement
PYTHON ?= python3
export PYTHONPATH := src

.PHONY: run test verify bench serve docker-build docker-run clean

run:            ## end-to-end on the sample book
	$(PYTHON) -m bondengine demo

verify:         ## system invariants; non-zero exit on violation
	$(PYTHON) -m bondengine verify

test:
	$(PYTHON) -m pytest -q

bench:
	$(PYTHON) -m bondengine bench --rounds 300

serve:
	$(PYTHON) -m bondengine serve --host 0.0.0.0 --port 8000

docker-build:
	docker build -t bondengine:1.0.0 .

docker-run:
	docker run --rm bondengine:1.0.0 demo

clean:
	rm -rf .pytest_cache src/*.egg-info **/__pycache__
