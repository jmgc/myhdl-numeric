import pytest

from myhdl import (block, instance, delay, Signal, uintba, sintba, sfixba,
                   bitarray, conversion, ToVerilogError)
from myhdl.test.conftest import bug


@block
def variable_slices():
    u = Signal(uintba(0, 16))
    s = Signal(sintba(0, 16))
    f = Signal(sfixba(0, 6, -6))
    b = Signal(bitarray(0, 12, 0))

    @instance
    def stimulus():
        for i in range(20):
            u.next = i * 1637 + 5
            s.next = i * 1789 - 30000
            f.next = i * 0.29 - 5.5
            b.next = i * 97
            yield delay(1)
            for j in range(9):
                k = j - 6
                print(f"{u[j+4:j]} {s[j + 5:j]} {s[4 + j:j]} {u[j+1:j]}")
                print(f"{f[k+4:k]} {f[k + 1:k]} {b[j+3:j]}")
                print(f"{(s + 1)[j+6:j+1]} {int((u + s)[j+3:j])} "
                      f"{s[j+3:j] + 1}")

    return stimulus


@bug("Slices with variable bounds are not supported", "VHDL")
def test_variable_slices():
    assert conversion.verify(variable_slices()) == 0


@block
def variable_width_slice():
    u = Signal(uintba(0, 16))

    @instance
    def stimulus():
        for j in range(4):
            yield delay(1)
            print(u[j:0])

    return stimulus


def test_variable_width_slice():
    with pytest.raises(ToVerilogError):
        variable_width_slice().convert(hdl='Verilog')


@block
def sfixba_formats():
    s0 = Signal(sfixba(0, 4, -4))
    s1 = Signal(sfixba(0, 1, -5))
    s2 = Signal(sfixba(0, 5, 1))
    s3 = Signal(sfixba(0, 0, -6))
    s4 = Signal(sfixba(0, -2, -7))
    s5 = Signal(sfixba(0, 6, 0))
    s6 = Signal(sfixba(0, 9, -2))
    s7 = Signal(sfixba(0, 2, 0))

    @instance
    def stimulus():
        for i in range(70):
            v = i * 0.37 - 13.0
            s0.next = v
            s1.next = v
            s2.next = v
            s3.next = v
            s4.next = v
            s5.next = v
            s6.next = v
            s7.next = v
            yield delay(1)
            print(f"{s0:b} {s0:o} {s0:x} | {s1:b} {s1:o} {s1:x}")
            print(f"{s2:b} {s2:o} {s2:x} | {s3:b} {s3:x}")
            print(f"{s4:b} {s4:x} | {s5:b} {s5:o} {s5:x}")
            print(f"{s6:b} {s6:o} {s6:x} | {s7:b} {s7:o} {s7:x}")

    return stimulus


@bug("to_sfixed of a real rounds through 3 guard bits: -50.52 gives -50, "
     "not -51", "VHDL")
def test_sfixba_formats():
    assert conversion.verify(sfixba_formats()) == 0
