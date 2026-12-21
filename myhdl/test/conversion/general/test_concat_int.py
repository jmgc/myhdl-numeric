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

"""int() of raw bits (a concat result or a ConcatSignal) reads them as
unsigned, in simulation and in the converted HDL; a ConcatSignal takes the
bits of an sfixba source."""

import pytest

from myhdl import (block, Signal, intbv, sfixba, instance, delay, concat,
                   ConcatSignal)
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def bench_concat_int():
    a = Signal(intbv(0)[3:])
    b = Signal(bool(0))
    s = ConcatSignal(a, b, "1")

    @instance
    def check():
        for i in range(8):
            a.next = i
            b.next = i % 2
            yield delay(10)
            print(int(concat(a, True)), int(s))
            assert int(concat(a, True)) == 2 * i + 1
            assert int(s) == 4 * i + 2 * (i % 2) + 1

    return check


def test_concat_int_verify():
    assert bench_concat_int().verify_convert() == 0


@block
def bench_concat_sfixba_source():
    f = Signal(sfixba(0, 3, -1))    # 4 bits, step 0.5
    b = Signal(bool(0))
    s = ConcatSignal(b, f, "10")

    @instance
    def check():
        for j in range(2):
            for k in range(-4, 4):
                b.next = j
                f.next = k
                yield delay(10)
                print(int(s))
                assert int(s) == 64 * j + 4 * ((2 * k + 16) % 16) + 2

    return check


def test_concat_sfixba_source_verify():
    assert bench_concat_sfixba_source().verify_convert() == 0
