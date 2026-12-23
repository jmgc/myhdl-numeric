"""A one-bit vector read as a bool, and a bool assigned to a one-bit
sintba, convert to code that the HDL simulator accepts and that computes
what the simulation computes."""

from myhdl import (block, instance, delay, Signal, bitarray, uintba,
                   sintba)
from myhdl.conversion import verify


@block
def bench_one_bit_to_bool():
    v = Signal(bitarray(0, 1, 0))
    x = Signal(uintba(0, 1))
    y = Signal(uintba(0, 1))
    p = Signal(bool(0))
    o = Signal(bool(0))
    q = Signal(bool(0))

    @instance
    def logic():
        for i in range(8):
            n = uintba(i, 3)
            v.next = n[0]
            x.next = n[1]
            y.next = n[2]
            yield delay(1)
            p.next = v
            o.next = x ^ y
            if v:
                q.next = 1
            else:
                q.next = 0
            yield delay(1)
            print(p, o, q)

    return logic


def test_one_bit_to_bool():
    assert verify(bench_one_bit_to_bool()) == 0


@block
def bench_bool_to_one_bit_sintba():
    b = Signal(bool(0))
    s = Signal(sintba(0, 1))

    @instance
    def logic():
        for i in range(2):
            b.next = bool(i)
            yield delay(1)
            s.next = b
            yield delay(1)
            print(s)

    return logic


def test_bool_to_one_bit_sintba():
    assert verify(bench_bool_to_one_bit_sintba()) == 0
