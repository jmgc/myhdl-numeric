"""An sfixba constant of the block used in a generator converts (VHDL
used to refuse it: "Object type is not supported in this context")."""

import pytest

from myhdl import (block, Signal, ResetSignal, always_seq, instance, delay,
                   sfixba, StopSimulation)
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def scale_offset(y, x, clk, reset):
    gain = sfixba(0.375, 1, -11)
    offset = sfixba(-0.25, 1, -11)

    @always_seq(clk.posedge, reset=reset)
    def logic():
        y.next = (gain * x + offset).resize(y)

    return logic


@block
def bench_sfixba_constant():
    y = Signal(sfixba(0, 2, -11))
    x = Signal(sfixba(0, 1, -11))
    clk = Signal(bool(0))
    reset = ResetSignal(1, active=1, isasync=False)
    dut = scale_offset(y, x, clk, reset)

    @instance
    def clock():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        yield clk.negedge
        reset.next = 0
        x.next = sfixba(0.5, 1, -11)
        yield clk.negedge
        print(y)
        x.next = sfixba(-1.0, 1, -11)
        yield clk.negedge
        print(y)
        x.next = sfixba(0.999, 1, -11)
        yield clk.negedge
        print(y)
        x.next = sfixba(-0.3, 1, -11)
        yield clk.negedge
        print(y)
        yield clk.negedge
        print(y)
        raise StopSimulation()

    return dut, clock, stimulus


def test_sfixba_constant_verify():
    assert bench_sfixba_constant().verify_convert() == 0
