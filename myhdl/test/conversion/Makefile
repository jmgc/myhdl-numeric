# Run every conversion test directory with the simulators it supports.
# Extra pytest arguments: make ARGS=-x
DIRS = general numeric toVHDL toVerilog toVerilog2

.PHONY: all $(DIRS) gitclean

all: $(DIRS)

$(DIRS):
	$(MAKE) -C $@

gitclean:
	git clean -dfx
