# Run the tests of this directory: make, or make <simulator>.
# Extra pytest arguments: make ARGS=-x
PYTEST ?= python -m pytest -q -p no:cacheprovider
ARGS ?=
SIMS = ghdl nvc vcom iverilog vlog cver

.PHONY: all $(SIMS) clean gitclean

all: ghdl iverilog

$(SIMS):
	$(PYTEST) --sim $@ $(ARGS)

clean:
	- rm *.o *.out *.v *.vhd *.pyc *~ *.vcd* *.log *_ghdl

gitclean:
	git clean -dfx
