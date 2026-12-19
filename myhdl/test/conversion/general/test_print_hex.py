"""print() of a bare intbv signal gives the same hex text in MyHDL, VHDL
and Verilog, so benches written for upstream MyHDL verify."""
import pytest

from myhdl import (block, Signal, intbv, modbv, instance, delay,
                   StopSimulation, concat)
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def bench_print_hex():
    u8 = Signal(intbv(0)[8:])
    u3 = Signal(intbv(0)[3:])
    s8 = Signal(intbv(0, min=-128, max=128))
    w40 = Signal(intbv(0)[40:])
    m12 = Signal(modbv(0)[12:])

    @instance
    def check():
        # Verilog regs start as x: give the concat's sources a value first
        u8.next = 0
        m12.next = 0
        yield delay(1)
        for i in range(6):
            u8.next = i * 37
            u3.next = i
            s8.next = i * 23 - 60
            w40.next = concat(u8, u8, m12, m12)
            m12.next = i * 700
            yield delay(10)
            print(u8)
            print(u3)
            print(s8)
            print(w40)
            print(m12)
            print("%s %s" % (u8, s8))
            print(int(u8), int(s8))
        raise StopSimulation

    return check


def test_print_hex_verify():
    assert bench_print_hex().verify_convert() == 0
