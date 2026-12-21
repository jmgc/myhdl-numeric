"""always_seq with a reset converts the reset values of numeric signals
(uintba, sintba, sfixba, bitarray) and of block-level variables that it
updates in place (reset registers)."""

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


@block
def var_reset(clk, reset, f_out, s_out):
    # block-level variables updated in place: reset registers
    f = sfixba(0.75, 2, -4)
    s = sintba(-3, 4)

    @always_seq(clk.posedge, reset=reset)
    def logic():
        f[:] = (f + sfixba(0.125, f)).resize(f)
        s[:] = s + 1
        f_out.next = f
        s_out.next = s

    return logic


@block
def bench_var_reset():
    clk = Signal(bool(0))
    reset = ResetSignal(1, active=1, isasync=False)
    f_out = Signal(sfixba(0, 2, -4))
    s_out = Signal(sintba(0, 4))

    dut = var_reset(clk, reset, f_out, s_out)

    @instance
    def clock():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(8):
            if i == 4:
                reset.next = 0
            yield clk.negedge
            print(int(reset), f_out, int(s_out))
        raise StopSimulation()

    return dut, clock, stimulus


def test_var_reset_values_in_simulation(capsys):
    bench_var_reset().run_sim(quiet=1)
    rows = capsys.readouterr().out.splitlines()
    # first cycle after reset: the declared values (0.75, -3) plus one step
    assert rows[4].split() == ['0', '00.1110', '-2']


def test_var_reset_verify():
    assert bench_var_reset().verify_convert() == 0
