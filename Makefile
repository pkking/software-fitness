.PHONY: portability-developer portability-external portability-report portability-verify

OUT ?= /tmp/software-fitness-portability-out
REVISION ?= f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4

portability-developer:
	bash docs/portability/developer-workflow.sh $(OUT)/developer

portability-external:
	bash docs/portability/external-agent-demo.sh $(OUT)/external-agent .

portability-report:
	python3 docs/portability/build_report.py

portability-verify:
	python3 framework/tools/content_hash.py check
	python3 framework/tools/validate.py
	python3 -m unittest discover -s framework/tests
	python3 framework/tools/check_protection.py --base main --head HEAD
