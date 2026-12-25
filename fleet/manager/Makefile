PYTHON ?= python3
PROFILE ?= lightbringer
.PHONY: test run install
test:
	$(PYTHON) -m unittest discover -s tests
run:
	$(PYTHON) app.py --profile "$(PROFILE)"
install:
	sh install.sh "$(PROFILE)"
