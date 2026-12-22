"""sfixba // is the floor of the exact quotient, in simulation and in the
converted code; by zero, // and % saturate within the format."""

import pytest

from myhdl import block, instance, delay, Signal, sfixba
from myhdl.conversion import verify


@block
def bench_sfixba_floordiv():
    a = Signal(sfixba(0, 8, -4))
    b = Signal(sfixba(0, 3, -6))
    q = Signal(sfixba(0, 15, 0))
    h = Signal(sfixba(0, 8, 0))
    k = Signal(sfixba(0, 6, 0))

    @instance
    def logic():
        # quotients that a division rounds to the next integer
        a.next = sfixba(3.6875, 8, -4)
        b.next = sfixba(3.703125, 3, -6)
        yield delay(1)
        q.next = a // b
        h.next = a // 2
        yield delay(1)
        print(q, h)
        a.next = sfixba(-8.6875, 8, -4)
        b.next = sfixba(1.734375, 3, -6)
        yield delay(1)
        q.next = a // b
        h.next = a // 3
        yield delay(1)
        print(q, h)
        a.next = sfixba(49.9375, 8, -4)
        b.next = sfixba(-3.328125, 3, -6)
        yield delay(1)
        q.next = a // b
        k.next = 7 // b
        yield delay(1)
        print(q, k)
    return logic


@block
def bench_sfixba_by_zero():
    a = Signal(sfixba(1.5, 4, -2))
    z = Signal(sfixba(0, 4, -2))
    r = Signal(sfixba(0, 4, -2))
    q = Signal(sfixba(0, 7, 0))

    @instance
    def logic():
        yield delay(1)
        r.next = a % z
        q.next = a // z
        yield delay(1)
        print(r, q)
        a.next = sfixba(-1.5, 4, -2)
        yield delay(1)
        r.next = a % z
        q.next = a // z
        yield delay(1)
        print(r, q)
    return logic


def test_sfixba_floordiv():
    assert verify(bench_sfixba_floordiv()) == 0


def test_sfixba_by_zero():
    if verify.simulator == 'ghdl':
        # fixed_pkg reports a division by zero as an error, which stops
        # the GHDL simulation
        pytest.skip("fixed_pkg stops on a division by zero")
    assert verify(bench_sfixba_by_zero()) == 0
