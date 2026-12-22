"""Verilog conversions that must give the simulation's values.

Signed shifts of an intbv expression, and Python's floor division and
modulo with negative operands."""

from myhdl import block, instance, delay, Signal, intbv
from myhdl.conversion import verify


@block
def bench_signed_shift():
    a = Signal(intbv(0, min=-8, max=8))
    b = Signal(intbv(0, min=-8, max=8))
    o = Signal(intbv(0, min=-16, max=16))

    @instance
    def logic():
        a.next = 7
        b.next = -8
        yield delay(1)
        o.next = (a - b) >> 1
        yield delay(1)
        print(int(o))
        o.next = (b - a) >> 1
        yield delay(1)
        print(int(o))
    return logic


@block
def bench_floor_division():
    a = Signal(intbv(-13, min=-16, max=16))
    q = Signal(intbv(0, min=-16, max=16))
    r = Signal(intbv(0, min=-16, max=16))
    vals = (-13, 13, -12, 7, -1)

    @instance
    def logic():
        for i in range(len(vals)):
            a.next = vals[i]
            yield delay(1)
            q.next = a // 4
            r.next = a % 4
            yield delay(1)
            print(int(q), int(r))
    return logic


@block
def bench_int_floor_division():
    vals = (-7, 7, -8)

    @instance
    def logic():
        x = 0
        for i in range(len(vals)):
            x = vals[i]
            yield delay(1)
            print(x // 2, x % 2, x // -2, x % -2)
    return logic


@block
def bench_int_augmented_floor():
    vals = (-7, 7, -8)

    @instance
    def logic():
        x = 0
        y = 0
        for i in range(len(vals)):
            x = vals[i]
            y = vals[i]
            yield delay(1)
            x //= 2
            y %= -2
            print(x, y)
    return logic


def test_signed_shift():
    assert verify(bench_signed_shift()) == 0


def test_floor_division():
    assert verify(bench_floor_division()) == 0


def test_int_floor_division():
    assert verify(bench_int_floor_division()) == 0


def test_int_augmented_floor():
    assert verify(bench_int_augmented_floor()) == 0
