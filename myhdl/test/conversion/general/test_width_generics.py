"""Instances that differ only in widths share one entity.

With toVHDL.use_generics, the widths a block computes from its integer
arguments (read from its source) are written as expressions of generics.
"""
import re

import pytest

from myhdl import Signal, intbv, modbv, always, instance, delay, \
    StopSimulation, conversion, toVHDL
from myhdl.conversion._verify import _simulators


def acc(dout, din, clk, width):
    total = Signal(modbv(0)[width + 1:])

    @always(clk.posedge)
    def logic():
        total.next = total + din
        dout.next = total[width:]

    return logic


def acc_bench():
    clk = Signal(bool(0))
    d8 = Signal(intbv(0)[8:])
    q8 = Signal(intbv(0)[8:])
    d4 = Signal(intbv(0)[4:])
    q4 = Signal(intbv(0)[4:])
    u8 = acc(q8, d8, clk, 8)
    u4 = acc(q4, d4, clk, 4)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(20):
            d8.next = (i * 37) % 256
            d4.next = i % 16
            yield clk.negedge
            print(int(q8), int(q4))
        raise StopSimulation()

    return u8, u4, clkgen, stimulus


def _vhdl(name):
    with open(name + ".vhd") as f:
        return f.read()


def _verify(bench, use_generics):
    if _simulators[conversion.verify.simulator].hdl != "VHDL":
        pytest.skip("VHDL feature")
    old = toVHDL.use_generics
    try:
        toVHDL.use_generics = use_generics
        assert conversion.verify(bench) == 0
    finally:
        toVHDL.use_generics = old
    return _vhdl(bench.__name__)


@pytest.mark.xfail(strict=True, reason="ports: task 6")
def test_two_widths_one_entity():
    text = _verify(acc_bench, True)
    assert re.findall(r'(?m)^entity (acc(?:_\d+)?) is', text) == ["acc"]
    assert re.search(r'WIDTH: integer', text)
    assert "unsigned(WIDTH + 1 - 1 downto 0)" in text or \
        "unsigned(WIDTH downto 0)" in text
    assert len(re.findall(r'WIDTH => [48]\b', text)) == 2


def test_declared_width_is_symbolic():
    text = _verify(acc_bench, True)
    assert re.search(r'signal total: unsigned\(WIDTH', text)


def test_two_widths_without_generics():
    text = _verify(acc_bench, False)
    assert len(re.findall(r'(?m)^entity (acc(?:_\d+)?) is', text)) == 2
