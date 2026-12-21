"""print() of a bool signal gives the same text (True/False) in MyHDL, VHDL
and Verilog, as print() of a plain bool does."""
import pytest

from myhdl import block, Signal, intbv, instance, delay, StopSimulation
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def bench_print_bool():
    b = Signal(bool(0))
    v = Signal(intbv(0)[1:])

    @instance
    def check():
        for i in range(4):
            b.next = i % 2
            v.next = i % 2
            yield delay(10)
            print(b)
            print(v)
            print("%s %d" % (b, b))
            print(int(b))
            print(b == 1)
        raise StopSimulation

    return check


def test_print_bool_verify():
    assert bench_print_bool().verify_convert() == 0
