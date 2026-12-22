#  This file is part of the myhdl library, a Python package for using
#  Python as a Hardware Description Language.
#
#  Copyright (C) 2003-2008 Jan Decaluwe
#
#  The myhdl library is free software; you can redistribute it and/or
#  modify it under the terms of the GNU Lesser General Public License as
#  published by the Free Software Foundation; either version 2.1 of the
#  License, or (at your option) any later version.
#
#  This library is distributed in the hope that it will be useful, but
#  WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
#  Lesser General Public License for more details.
#
#  You should have received a copy of the GNU Lesser General Public
#  License along with this library; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA 02111-1307 USA

"""A concat result is a bitarray (raw bits): .signed() and .unsigned()
read its bits, and comparing it with a number is refused."""

import pytest

from myhdl import (block, Signal, intbv, instance, always_comb, delay,
                   concat, ConcatSignal, ConversionError)
from myhdl.numeric._bitarray import bitarray
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def reinterpret(a, b, d, e, f):
    s = Signal(bitarray(0, 4, 0))

    @always_comb
    def variable_form():
        v = concat(a, True)
        b.next = v.signed()
        d.next = v.unsigned()

    @always_comb
    def drive():
        s.next = concat(a, True)

    @always_comb
    def signal_form():
        e.next = s.signed()
        f.next = s.unsigned()

    return variable_form, drive, signal_form


@block
def bench_concat_bits():
    a = Signal(intbv(0)[3:])
    b = Signal(intbv(0, min=-8, max=8))
    d = Signal(intbv(0)[4:])
    e = Signal(intbv(0, min=-8, max=8))
    f = Signal(intbv(0)[4:])
    dut = reinterpret(a, b, d, e, f)

    @instance
    def check():
        for i in range(8):
            a.next = i
            yield delay(10)
            print(int(b), int(d), int(e), int(f))
            if i >= 4:
                assert b == 2 * i + 1 - 16
            else:
                assert b == 2 * i + 1
            assert d == 2 * i + 1
            assert e == b
            assert f == d

    return dut, check


def test_concat_bits_verify():
    assert bench_concat_bits().verify_convert() == 0


@block
def compare_bits(a, y):

    @always_comb
    def logic():
        if concat(a, True) == 3:
            y.next = 1
        else:
            y.next = 0

    return logic


@pytest.mark.parametrize('hdl', ['VHDL', 'Verilog'])
def test_concat_bits_compare_refused(hdl, tmp_path):
    a = Signal(intbv(0)[3:])
    y = Signal(bool(0))
    with pytest.raises(ConversionError, match=r'uintba\(\.\.\.\)'):
        compare_bits(a, y).convert(hdl=hdl, path=str(tmp_path))


@block
def shift_bits(a, b, y0, y1, y2, y3, y4, y5, y6, y7, y8):
    """Raw bits shift within their own width, then go to the target."""
    c = ConcatSignal(a, b)

    @always_comb
    def expression_form():
        y0.next = concat(a, True) << 1
        y1.next = concat(a, True) >> 1

    @always_comb
    def variable_form():
        v = concat(a, True, False)
        y2.next = v << 1
        y3.next = v >> 2

    @always_comb
    def augmented_form():
        v = concat(a, True, False)
        v <<= 1
        y4.next = v
        w = concat(a, True, False)
        w >>= 1
        y5.next = w

    @always_comb
    def signal_form():
        y6.next = c << 2
        y7.next = c >> 1
        y8.next = c[3:0] << 1

    return expression_form, variable_form, augmented_form, signal_form


@block
def bench_concat_shift():
    a = Signal(intbv(0)[3:])
    b = Signal(bool(0))
    y0, y1, y2, y3, y4, y5, y6, y7, y8 = [Signal(intbv(0)[6:])
                                          for _ in range(9)]
    dut = shift_bits(a, b, y0, y1, y2, y3, y4, y5, y6, y7, y8)

    @instance
    def check():
        for i in range(8):
            a.next = i
            b.next = i % 2
            yield delay(10)
            print(int(y0), int(y1), int(y2), int(y3), int(y4), int(y5),
                  int(y6), int(y7), int(y8))
            # a 3-, 4- or 5-bit result: the top bits shifted out are lost
            assert y0 == (2 * i + 1) * 2 % 16
            assert y1 == (2 * i + 1) // 2
            assert y2 == (4 * i + 2) * 2 % 32
            assert y3 == (4 * i + 2) // 4
            assert y4 == y2
            assert y5 == (4 * i + 2) // 2
            assert y6 == (2 * i + i % 2) * 4 % 16
            assert y7 == (2 * i + i % 2) // 2
            assert y8 == (2 * i + i % 2) % 8 * 2 % 8

    return dut, check


def test_concat_shift_verify():
    assert bench_concat_shift().verify_convert() == 0


@block
def concat_of_bits(a, b, y, z):
    """Raw bits (a ConcatSignal, a raw-bits variable) inside a concat."""
    c = ConcatSignal(a, b)

    @always_comb
    def signal_form():
        y.next = concat(c, a[2:])

    @always_comb
    def variable_form():
        v = concat(a, b)
        z.next = concat(v, a[2:])

    return signal_form, variable_form


@block
def bench_concat_of_bits():
    a = Signal(intbv(0)[3:])
    b = Signal(bool(0))
    y = Signal(intbv(0)[6:])
    z = Signal(intbv(0)[6:])
    dut = concat_of_bits(a, b, y, z)

    @instance
    def check():
        for i in range(8):
            a.next = i
            b.next = i % 2
            yield delay(10)
            print(int(y), int(z))
            assert y == (2 * i + i % 2) * 4 + i % 4
            assert z == y

    return dut, check


def test_concat_of_bits_verify():
    assert bench_concat_of_bits().verify_convert() == 0


@block
def order_bits(a, y):

    @always_comb
    def logic():
        y.next = concat(a, True) < 5

    return logic


@block
def order_bits_reversed(a, y):

    @always_comb
    def logic():
        y.next = 5 <= concat(a, True)

    return logic


@block
def order_bits_intbv(a, y):

    @always_comb
    def logic():
        y.next = concat(a, True) > a

    return logic


@block
def in_bits_tuple(a, y):

    @always_comb
    def logic():
        if concat(a, True) in (1, 3):
            y.next = 1
        else:
            y.next = 0

    return logic


@block
def not_in_bits_tuple(a, y):

    @always_comb
    def logic():
        if concat(a, True) not in (1, 3):
            y.next = 1
        else:
            y.next = 0

    return logic


@pytest.mark.parametrize('hdl', ['VHDL', 'Verilog'])
@pytest.mark.parametrize('design', [order_bits, order_bits_reversed,
                                    order_bits_intbv, in_bits_tuple,
                                    not_in_bits_tuple])
def test_concat_bits_order_refused(design, hdl, tmp_path):
    a = Signal(intbv(0)[3:])
    y = Signal(bool(0))
    with pytest.raises(ConversionError, match=r'uintba\(\.\.\.\)'):
        design(a, y).convert(hdl=hdl, path=str(tmp_path))
