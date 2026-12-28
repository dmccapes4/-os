# MakefileBook. Include by absolute name so ~/Makefile and make -C both work.
BOOK := $(dir $(realpath $(lastword $(MAKEFILE_LIST))))
.DEFAULT_GOAL := help
PY := /usr/bin/python3
STATION := $(PY) "$(BOOK)book.py"
include $(sort $(wildcard $(BOOK)mk/[0-9][0-9]-*.mk))
