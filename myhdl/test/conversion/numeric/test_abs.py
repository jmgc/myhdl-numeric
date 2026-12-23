"""abs() of a numeric value converts: it is the value's abs() method, with
the width of the value (abs of the minimum is the minimum, as in
hardware)."""

from myhdl import block, instance, delay, Signal, uintba, sintba, sfixba
from myhdl.conversion import verify

VALUES = (-128, -5, 0, 5, 127)
FRACS = (-32, -5, 0, 5, 31)  # f's raw value, quarters


@block
def bench_abs():
    s = Signal(sintba(0, 8))
    f = Signal(sfixba(0, 4, -2))
    o = Signal(sintba(0, 8))
    g = Signal(sfixba(0, 4, -2))
    w = Signal(sintba(0, 9))

    @instance
    def logic():
        for i in range(len(VALUES)):
            s.next = VALUES[i]
            f.next[:] = FRACS[i]
            yield delay(1)
            o.next = abs(s)
            g.next = abs(f)
            v = abs(s)
            w.next = abs(s) + 1
            yield delay(1)
            print(o, g, v, w)
            print(abs(s))

    return logic


def test_abs():
    assert verify(bench_abs()) == 0
