# MyHDL cosimulation module for GHDL (VHDL), using GHDL's VPI.
GHDL ?= ghdl

all: myhdl_vpi.vpi

myhdl_vpi.o: myhdl_vpi.c
	$(GHDL) --vpi-compile $(CC) -c -Wall -O2 -o $@ $<

myhdl_vpi.vpi: myhdl_vpi.o
	$(GHDL) --vpi-link $(CC) -o $@ $<

clean:
	rm -f myhdl_vpi.o myhdl_vpi.vpi
	rm -rf test/work

.PHONY: test
test: myhdl_vpi.vpi
	cd test && PYTHONPATH=$(CURDIR)/../..:$$PYTHONPATH python test_all.py
	cd test && PYTHONPATH=$(CURDIR)/../..:$$PYTHONPATH python test_all_tovhdl.py
	cd test && PYTHONPATH=$(CURDIR)/../..:$$PYTHONPATH python -m unittest -v test_tovhdl_fixed
