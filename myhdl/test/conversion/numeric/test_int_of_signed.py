"""int() of a signed value is an integer in VHDL, not a natural, even when
the value is not negative at conversion time."""

from myhdl import block, instance, delay, Signal, sfixba, sintba, intbv
from myhdl.conversion import verify


@block
def bench_int_of_signed():
    a = Signal(sfixba(0, 4, -2))
    s = Signal(sintba(0, 6))
    b = Signal(intbv(0, min=-8, max=8))

    @instance
    def logic():
        for k in range(-8, 8):
            a.next[:] = k
            s.next = k
            b.next = k
            yield delay(1)
            i = int(a)
            j = int(s)
            n = int(b)
            print(i, j, n)

    return logic


def test_int_of_signed():
    assert verify(bench_int_of_signed()) == 0
