"""uintba, sintba and sfixba arithmetic wraps at the width of the operands,
as numeric_std and fixed_pkg do, also when the result is assigned to a wider
signal: the converted code must not widen the operands first, as it does
for an intbv, whose arithmetic does not wrap."""

from myhdl import block, instance, delay, Signal, uintba, sintba, sfixba
from myhdl.conversion import verify


@block
def bench_wider_target():
    a = Signal(uintba(12, 4))
    b = Signal(sintba(-7, 4))
    c = Signal(sintba(6, 4))
    ru = Signal(uintba(0, 8))
    rs = Signal(sintba(0, 8))

    @instance
    def logic():
        yield delay(1)
        ru.next = a + a
        rs.next = b + b
        yield delay(1)
        print(ru, rs)
        ru.next = a - 13
        rs.next = c + c
        yield delay(1)
        print(ru, rs)
        ru.next = a << 1
        rs.next = b - c
        yield delay(1)
        print(ru, rs)
        ru.next = a + 5
        rs.next = b * c
        yield delay(1)
        print(ru, rs)
    return logic


@block
def bench_unsigned_minus_int():
    d = Signal(uintba(3, 8))
    a = Signal(uintba(13, 4))

    @instance
    def logic():
        yield delay(1)
        print(d - 4 > 0, a - 14 == 15)
        print(d - 4, a - 14)
    return logic


@block
def bench_sfixba_shift_wider():
    x = Signal(sfixba(1.75, 4, -2))
    w = Signal(sfixba(0, 8, -6))

    @instance
    def logic():
        yield delay(1)
        w.next = x << 2
        yield delay(1)
        print(w)
    return logic


@block
def bench_sintba_resize():
    # resize keeps the low bits when it narrows (wraps), and sign-extends
    # when it widens, as in simulation
    a = Signal(sintba(-9, 6))
    fmt = Signal(sintba(0, 4))
    n = Signal(sintba(0, 4))
    m = Signal(sintba(0, 4))
    w = Signal(sintba(0, 8))
    vals = tuple(sintba(v, 6) for v in (-9, 9, -32, 31, -1, 5))

    @instance
    def logic():
        for i in range(len(vals)):
            a.next = vals[i]
            yield delay(1)
            n.next = a.resize(4)
            m.next = a.resize(fmt)
            w.next = a.resize(8)
            yield delay(1)
            print(n, m, w)
    return logic


@block
def bench_sfixba_shift_narrower():
    # an sfixba assigned to a narrower one saturates, a shift result too
    x = Signal(sfixba(-8, 4, -2))
    n = Signal(sfixba(0, 2, -1))
    vals = tuple(sfixba(v, 4, -2) for v in (-8, 7.75, 1.5, -1.25))

    @instance
    def logic():
        for i in range(len(vals)):
            x.next = vals[i]
            yield delay(1)
            n.next = x >> 1
            yield delay(1)
            print(n)
            n.next = x << 1
            yield delay(1)
            print(n)
    return logic


def test_wider_target():
    assert verify(bench_wider_target()) == 0


def test_unsigned_minus_int():
    assert verify(bench_unsigned_minus_int()) == 0


def test_sfixba_shift_wider():
    assert verify(bench_sfixba_shift_wider()) == 0


def test_sintba_resize():
    assert verify(bench_sintba_resize()) == 0


def test_sfixba_shift_narrower():
    assert verify(bench_sfixba_shift_narrower()) == 0
