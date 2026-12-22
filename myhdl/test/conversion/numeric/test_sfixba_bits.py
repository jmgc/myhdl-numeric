"""Conversions between sfixba and the other bit vectors: the converted code
must give the values the simulation gives."""

from myhdl import block, instance, delay, Signal, uintba, sintba, sfixba, \
    bitarray, concat
from myhdl.conversion import verify


@block
def bench_sfixba_to_integer():
    # sintba(f) and uintba(f) drop the fraction (truncate) and saturate
    a = Signal(sfixba(0, 4, -2))
    s = Signal(sintba(0, 4))
    u = Signal(uintba(0, 4))
    s3 = Signal(sintba(0, 3))
    u2 = Signal(uintba(0, 2))
    vals = tuple(sfixba(v, 4, -2) for v in
                 (-2.5, -1.5, 2.5, 1.5, -2.75, 3.25, -0.5, 7.75, -6.5, -8.0))

    @instance
    def logic():
        for i in range(len(vals)):
            a.next = vals[i]
            yield delay(10)
            s.next = sintba(a.val, 4)
            u.next = uintba(a.val, 4)
            s3.next = sintba(a.val, 3)
            u2.next = uintba(a.val, 2)
            yield delay(10)
            print(s, u, s3, u2)
    return logic


@block
def bench_concat_sfixba():
    # concat takes the bits of an sfixba, not its value; its result is raw
    # bits, which a signed target reads as two's complement
    a = Signal(uintba(13, 4))
    c = Signal(sfixba(-1.25, 3, -2))
    s3 = Signal(sintba(-3, 3))
    r = Signal(sfixba(0, 9, 0))
    rw = Signal(sfixba(0, 12, -2))
    si = Signal(sintba(0, 12))
    si2 = Signal(sintba(0, 12))
    u = Signal(uintba(0, 12))
    b = Signal(bitarray(0, 12, 0))
    rv = Signal(sfixba(0, 12, -2))

    @instance
    def logic():
        x = sfixba(-1.25, 3, -2)
        yield delay(1)
        print(concat(a, c), concat(c, a))
        r.next = concat(c, a)
        rw.next = concat(c, a)
        si.next = concat(c, a)
        si2.next = concat(s3, a)
        u.next = concat(c, a)
        b.next = concat(c, a)
        rv.next = concat(x, a)
        yield delay(1)
        print(r, rw, si, si2, u, b, rv)
    return logic


@block
def bench_sfixba_to_raw_bits():
    # raw bits take the bits of an sfixba by position: its integer bits,
    # sign-extended or cut to their width
    f = Signal(sfixba(-1.25, 4, -3))
    v = Signal(bitarray(0, 7, 0))
    n = Signal(bitarray(0, 3, 0))
    w = Signal(bitarray(0, 10, 0))

    @instance
    def logic():
        yield delay(1)
        v.next = f
        n.next = f
        w.next = f
        yield delay(1)
        print(v, n, w)
    return logic


@block
def bench_swap_low_not_zero():
    a = Signal(bitarray(0b1101100, 7, 0))
    u = Signal(uintba(0b1101100, 7))
    f = Signal(sfixba(-1.25, 4, -3))
    b = Signal(bitarray(0, 4, 0))
    w = Signal(uintba(0, 4))
    g = Signal(sfixba(0, 4, -3))

    @instance
    def logic():
        yield delay(1)
        b.next = a[6:2].swap()
        w.next = u[6:2].swap()
        g.next = f.swap()
        yield delay(1)
        print(b, w, g)
    return logic


def test_sfixba_to_integer():
    assert verify(bench_sfixba_to_integer()) == 0


def test_concat_sfixba():
    assert verify(bench_concat_sfixba()) == 0


def test_sfixba_to_raw_bits():
    assert verify(bench_sfixba_to_raw_bits()) == 0


def test_swap_low_not_zero():
    assert verify(bench_swap_low_not_zero()) == 0
