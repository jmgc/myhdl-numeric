"""always_seq with a reset converts the reset values of numeric signals
and variables (uintba, sintba, sfixba, bitarray)."""

import pytest

from myhdl import (block, Signal, ResetSignal, always_seq, instance, delay,
                   uintba, sintba, sfixba, concat, StopSimulation)
from myhdl.numeric._bitarray import bitarray
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def seq_reset(clk, reset, u, s, f, r, v_out):
    @always_seq(clk.posedge, reset=reset)
    def logic():
        u.next = u + 1
        s.next = s - 1
        f.next = (f + sfixba(0.25, f)).resize(f)
        r.next = concat(r[3:0], r[3])

    @always_seq(clk.posedge, reset=reset)
    def counter():
        cnt = uintba(5, 4)
        cnt += 1
        v_out.next = cnt

    return logic, counter


@block
def bench_seq_reset():
    clk = Signal(bool(0))
    reset = ResetSignal(1, active=1, isasync=False)
    u = Signal(uintba(3, 4))
    s = Signal(sintba(-2, 4))
    f = Signal(sfixba(0.5, 3, -2))
    r = Signal(bitarray(0b1001, 4, 0))
    v_out = Signal(uintba(0, 4))

    dut = seq_reset(clk, reset, u, s, f, r, v_out)

    @instance
    def clock():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(12):
            if i == 2:
                reset.next = 0
            if i == 8:
                reset.next = 1
            if i == 10:
                reset.next = 0
            yield clk.negedge
            print(int(u), int(s), f, int(r), int(v_out))
        raise StopSimulation()

    return dut, clock, stimulus


def test_seq_reset_numeric_verify():
    assert bench_seq_reset().verify_convert() == 0
