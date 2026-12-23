# Run the tests of this directory: make. They need no HDL simulator.
# Extra pytest arguments: make ARGS=-x
PYTEST ?= python -m pytest -q -p no:cacheprovider
ARGS ?=

.PHONY: all clean

all:
	$(PYTEST) $(ARGS)

clean:
	- rm *.o *.out *.v *.vhd *.pyc *~ *.vcd* *.log *_ghdl
