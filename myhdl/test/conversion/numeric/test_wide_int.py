"""int() of a numeric value wider than an HDL integer.

Python's int has no width; the converted code keeps such a value as a
signed vector wide enough for it, so arithmetic, assignment and print give
the simulation's values."""

from myhdl import block, instance, delay, Signal, uintba, sintba, sfixba
from myhdl.conversion import verify


@block
def bench_wide_int_print():
    u = Signal(uintba(2**39 + 12345, 40))
    s = Signal(sintba(-2**38 - 5, 40))
    m = Signal(sintba(-2**39, 40))
    f = Signal(sfixba(-2.0**36 - 2.75, 40, -4))

    @instance
    def logic():
        yield delay(1)
        print(int(u))
        print(int(s))
        print(int(m))
        print(int(f))
        print("%d %d" % (int(u), int(s)))
        u.next = 2**40 - 1
        s.next = -2**39
        f.next = sfixba(2.0**38 + 2.5, 40, -4)
        yield delay(1)
        print(int(u))
        print(int(s))
        print(int(f))
        x = 2**40 + 3
        print(x, -x, x - 2**41)
    return logic


@block
def bench_wide_int_arithmetic():
    u = Signal(uintba(2**39 + 12345, 40))
    s = Signal(sintba(-2**38 - 5, 40))
    o = Signal(uintba(0, 41))
    p = Signal(sintba(0, 43))
    m = Signal(sintba(-2**39, 40))

    @instance
    def logic():
        yield delay(1)
        o.next = int(u) + 1
        p.next = int(s) * 4 - int(u)
        yield delay(1)
        print(o)
        print(p)
        print(int(o), int(p))
        u.next = uintba(2**40 - 1, 40)
        yield delay(1)
        o.next = int(u) + int(u)
        p.next = int(u) - int(s)
        yield delay(1)
        print(int(o), int(p))
        # computed at the width the value needs, not the operands'
        print(int(u) + int(u), -int(u), int(u) * int(s), -int(m))
    return logic


@block
def bench_wide_int_variable():
    u = Signal(uintba(2**39 + 12345, 40))
    s = Signal(sintba(-2**38 - 5, 40))

    @instance
    def logic():
        yield delay(1)
        x = int(u)
        y = int(s)
        print(x, y)
        x = int(s)
        print(x)
    return logic


@block
def bench_wide_int_index():
    # where the HDL needs an integer, the value must fit in one
    u = Signal(uintba(2**39 + 2, 40))
    mem = [Signal(uintba(i * 3, 8)) for i in range(4)]
    o = Signal(uintba(0, 8))

    @instance
    def logic():
        yield delay(1)
        o.next = mem[int(u) - 2**39]
        yield delay(1)
        print(o)
        for i in range(int(u) - 2**39):
            print(i)
    return logic


@block
def bench_narrow_int():
    # an int() that fits stays an HDL integer
    u = Signal(uintba(2**30 + 7, 31))
    s = Signal(sintba(-2**31, 32))

    @instance
    def logic():
        yield delay(1)
        x = int(u)
        x = x + int(s)
        print(int(u), int(s), x)
    return logic


def test_wide_int_print():
    assert verify(bench_wide_int_print()) == 0


def test_wide_int_arithmetic():
    assert verify(bench_wide_int_arithmetic()) == 0


def test_wide_int_variable():
    assert verify(bench_wide_int_variable()) == 0


def test_wide_int_index():
    assert verify(bench_wide_int_index()) == 0


def test_narrow_int():
    assert verify(bench_narrow_int()) == 0
