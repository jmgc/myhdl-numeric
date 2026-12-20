"""Slices and indexes of slice signals convert to one slice of the root
signal (upstream test_ShadowSignal::test_RecurseShadowSignal, printed as
integers)."""
import pytest

from myhdl import (block, Signal, intbv, instance, delay, StopSimulation,
                   always_comb)
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def bench_slice_of_slice():
    s = Signal(intbv(0)[16:])
    su = s(16, 8)
    sl = s(8, 0)
    suu = su(8, 4)        # s(16, 12)
    sul = su(4, 0)        # s(12, 8)
    slu = sl(8, 4)        # s(8, 4)
    sll = sl(4, 0)        # s(4, 0)
    sull = sul(2, 0)      # three levels: s(10, 8)
    bit = suu(1)          # index of a slice of a slice: s(13)

    @instance
    def check():
        for i in range(25):
            s.next = 0x4567 + i * 39
            yield delay(10)
            print(int(su), int(sl))
            print(int(suu), int(sul), int(slu), int(sll))
            print(int(sull), int(bit))
        raise StopSimulation

    return check


def test_slice_of_slice_verify():
    assert bench_slice_of_slice().verify_convert() == 0


@block
def sos_port(a, y):
    hi = a(8, 4)
    hi_lo = hi(2, 0)      # a is read only through a slice of a slice

    @always_comb
    def comb():
        y.next = hi_lo

    return comb


@pytest.mark.parametrize('hdl', ['VHDL', 'Verilog'])
def test_slice_of_slice_port_read(hdl, tmp_path):
    import warnings
    a, y = Signal(intbv(0)[8:]), Signal(intbv(0)[2:])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        sos_port(a, y).convert(hdl=hdl, path=str(tmp_path))
    unused = [str(w.message) for w in caught
              if 'not used' in str(w.message) or 'not read' in str(w.message)]
    assert unused == []
