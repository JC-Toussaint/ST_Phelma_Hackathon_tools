# Tests sans carte de l'outil générique NanoEdge (profils, reconnaissance, interface)
# Linux, WSL2 ou Windows (MSYS2) : sous Windows, Python s'appelle python
ifeq ($(OS),Windows_NT)
PYTHON ?= python
# Python en UTF-8 : sinon print() échoue sur « → », « ↔ »… (cp1252)
export PYTHONUTF8 := 1
else
PYTHON ?= python3
endif

test:
	$(PYTHON) test_outil.py

.PHONY: test
