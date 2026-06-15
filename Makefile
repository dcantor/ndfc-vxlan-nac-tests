DATA      ?= data/
TEMPLATES ?= templates/
OUTPUT    ?= output/

.PHONY: help render dryrun test test-robot test-d2d test-vrf test-network clean

help:
	@echo "make render        Render .robot files from data, no NDFC needed"
	@echo "make dryrun        Render + Robot dry-run (syntax/keyword check, no API)"
	@echo "make test          Run everything: Robot NDFC checks + OSPF D2D (needs NDFC_* and NXOS_* env vars)"
	@echo "make test-robot    Run only the Robot NDFC intent checks (needs NDFC_* env vars)"
	@echo "make test-d2d      Run only PyATS D2D device tests: OSPF, EVPN, PIM, NVE, VNI (needs NXOS_* env vars)"
	@echo "make test-vrf      Run only VRF-tagged Robot tests"
	@echo "make test-network  Run only network-tagged Robot tests"
	@echo "make clean         Remove the output directory"

render:
	nac-test -d $(DATA) -t $(TEMPLATES) -o $(OUTPUT) --render-only

dryrun:
	nac-test -d $(DATA) -t $(TEMPLATES) -o $(OUTPUT) --dry-run

test:
	nac-test -d $(DATA) -t $(TEMPLATES) -o $(OUTPUT)

test-robot:
	nac-test -d $(DATA) -t $(TEMPLATES) -o $(OUTPUT) --robot

test-d2d:
	nac-test -d $(DATA) -t $(TEMPLATES) -o $(OUTPUT) --pyats

test-vrf:
	nac-test -d $(DATA) -t $(TEMPLATES) -o $(OUTPUT) -i vrf

test-network:
	nac-test -d $(DATA) -t $(TEMPLATES) -o $(OUTPUT) -i network

clean:
	rm -rf $(OUTPUT)
