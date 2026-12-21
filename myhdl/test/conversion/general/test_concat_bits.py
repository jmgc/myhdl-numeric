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
                   concat, ConversionError)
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
    with pytest.raises(ConversionError, match=r'\.unsigned\(\)'):
        compare_bits(a, y).convert(hdl=hdl, path=str(tmp_path))
