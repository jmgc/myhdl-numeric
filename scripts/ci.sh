#!/bin/bash
# Run one group of the test suite, as continuous integration does:
#
#   CI_TARGET=core      core and numeric tests (no HDL simulator; default)
#   CI_TARGET=ghdl      VHDL conversion and co-simulation tests (GHDL)
#   CI_TARGET=iverilog  Verilog conversion and co-simulation tests
#                       (Icarus Verilog)
#   CI_TARGET=all       all three
#
# Run it from anywhere in the checkout. Extra pytest arguments go in ARGS,
# e.g. ARGS=-x. The tests use the checkout's myhdl, installed or not.

ROOT=$(cd "$(dirname "$0")/.." && pwd)
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
TEST="$ROOT/myhdl/test"

if [ -t 1 ]; then
  ANSI_RED=$(tput setaf 1)
  ANSI_GREEN=$(tput setaf 2)
  ANSI_CYAN=$(tput setaf 6)
  ANSI_RESET=$(tput sgr0)
fi

foundError=0

run_test() {
  echo -e "\n${ANSI_CYAN}running test: $* ${ANSI_RESET}"
  if "$@"; then
    echo "${ANSI_GREEN}[PASSED] $* ${ANSI_RESET}"
  else
    echo "${ANSI_RED}[FAILED] $* ${ANSI_RESET}"
    foundError=1
  fi
  echo
}

run_core() {
  run_test make -C "$TEST/core"
  run_test make -C "$TEST/numeric"
}

run_ghdl() {
  run_test make -C "$TEST/bugs" ghdl
  run_test make -C "$TEST/conversion/general" ghdl
  run_test make -C "$TEST/conversion/numeric" ghdl
  run_test make -C "$TEST/conversion/toVHDL" ghdl
  run_test make -C "$ROOT/cosimulation/ghdl" test
}

run_iverilog() {
  run_test make -C "$TEST/bugs" iverilog
  run_test make -C "$TEST/conversion/general" iverilog
  run_test make -C "$TEST/conversion/numeric" iverilog
  run_test make -C "$TEST/conversion/toVerilog" iverilog
  run_test make -C "$TEST/conversion/toVerilog2" iverilog
  run_test make -C "$ROOT/cosimulation/icarus" test
}

CI_TARGET=${CI_TARGET:-core}
echo -e "Running $CI_TARGET tests\n"

case "$CI_TARGET" in
  core) run_core ;;
  ghdl) run_ghdl ;;
  iverilog) run_iverilog ;;
  all) run_core; run_ghdl; run_iverilog ;;
  *)
    echo "unknown CI_TARGET '$CI_TARGET': use core, ghdl, iverilog or all"
    exit 2
    ;;
esac

exit $foundError
