"""A list of signals inside a @block converts to a memory: the block's
memories survive the hierarchy extraction of the conversion."""

import pytest

from myhdl import (block, Signal, always, always_comb, instance, delay,
                   uintba, StopSimulation)
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def ram_block(dout, din, addr, we, clk, depth=16):
    mem = [Signal(uintba(0, 8)) for _ in range(depth)]

    @always(clk.posedge)
    def write():
        if we:
            mem[addr].next = din

    @always_comb
    def read():
        dout.next = mem[addr]

    return write, read


@block
def bench_ram_block(depth=16):
    dout = Signal(uintba(0, 8))
    din = Signal(uintba(0, 8))
    addr = Signal(uintba(0, 4))
    we = Signal(bool(0))
    clk = Signal(bool(0))

    dut = ram_block(dout, din, addr, we, clk, depth)

    @instance
    def stimulus():
        for i in range(depth):
            yield clk.negedge
            din.next = 3 * i + 1
            addr.next = i
            we.next = True
        yield clk.negedge
        we.next = False
        for i in range(depth):
            addr.next = i
            yield clk.negedge
            print(int(dout))
        raise StopSimulation()

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    return dut, stimulus, clkgen


def test_ram_block_verify():
    assert bench_ram_block().verify_convert() == 0


@pytest.mark.parametrize('hdl', ['VHDL', 'Verilog'])
def test_ram_block_elaborated_then_converted(hdl, tmp_path):
    dout, din = Signal(uintba(0, 8)), Signal(uintba(0, 8))
    addr = Signal(uintba(0, 4))
    we, clk = Signal(bool(0)), Signal(bool(0))
    inst = ram_block(dout, din, addr, we, clk)
    inst.convert(hdl=hdl, path=str(tmp_path))
