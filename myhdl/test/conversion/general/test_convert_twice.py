""" Converting the same block object more than once (convert, then analyze,
then the other HDL) must not see the drivers of the earlier conversion. """
import pytest

from myhdl import block, always, Signal, intbv
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def ct_sub(clk, a, b):
    count = Signal(intbv(0)[8:])

    @always(clk.posedge)
    def seq():
        count.next = count + a
        b.next = count

    return seq


@block
def ct_top(clk, a, b, c):
    # one sub-block used twice: the two instances share one entity
    u1 = ct_sub(clk, a, b)
    u2 = ct_sub(clk, a, c)
    return u1, u2


def _signals():
    return (Signal(bool(0)), Signal(intbv(0)[8:]), Signal(intbv(0)[8:]),
            Signal(intbv(0)[8:]))


def test_convert_vhdl_twice():
    t = ct_top(*_signals())
    t.convert(hdl='VHDL', name='ct_top_twice')
    t.convert(hdl='VHDL', name='ct_top_twice')


def test_convert_then_analyze():
    t = ct_top(*_signals())
    t.convert(hdl='VHDL', name='ct_top_then')
    assert t.analyze_convert() == 0
    assert t.analyze_convert() == 0


def test_convert_vhdl_then_verilog():
    t = ct_top(*_signals())
    t.convert(hdl='VHDL', name='ct_top_both')
    t.convert(hdl='Verilog', name='ct_top_both')


def test_hdlclass_convert_three_times():
    from myhdl.test.conversion.general.test_hdlclass import (
        XYMotors, _xymotors_signals)
    dfc = XYMotors(*_xymotors_signals())
    for hdl in ('VHDL', 'Verilog', 'VHDL'):
        dfc.convert(hdl=hdl, name='xymotors_again')
