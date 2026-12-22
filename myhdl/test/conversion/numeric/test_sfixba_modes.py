"""sfixba.resize() rounds and saturates as the simulation does in the
converted code: resize(high, low) with the object's modes, resize(fmt) with
the format's, resize(high, low, maths) with the given ones. An arithmetic
result has the default modes, as fixed_pkg's operators."""

from myhdl import block, instance, delay, Signal, sfixba, fixmath
from myhdl.conversion import verify

WRAP = fixmath(overflow=fixmath.overflows.wrap,
               rounding=fixmath.roundings.truncate)
DEFAULT = fixmath()


@block
def bench_resize_modes():
    x = Signal(sfixba(5.75, 6, -2, WRAP))
    y = Signal(sfixba(-5.25, 6, -2))
    fw = sfixba(0, 3, 0, WRAP)
    fd = sfixba(0, 3, 0)
    r = Signal(sfixba(0, 3, 0))
    w = Signal(sfixba(0, 3, 0, WRAP))

    @instance
    def logic():
        yield delay(1)
        r.next = x.resize(3, 0)
        w.next = y.resize(3, 0)
        yield delay(1)
        print(r, w)
        r.next = x.resize(fd)
        w.next = y.resize(fw)
        yield delay(1)
        print(r, w)
        r.next = x.resize(3, 0, DEFAULT)
        w.next = y.resize(3, 0, WRAP)
        yield delay(1)
        print(r, w)
        # the sum has the default modes: it saturates and rounds
        r.next = (x + x).resize(3, 0)
        # assigned to a wrapping signal: the signal's modes
        w.next = x
        yield delay(1)
        print(r, w)
    return logic


def test_resize_modes():
    assert verify(bench_resize_modes()) == 0
