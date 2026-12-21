#  This file is part of the myhdl library, a Python package for using
#  Python as a Hardware Description Language.
#
#  Copyright (C) 2003-2015 Jan Decaluwe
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

#  You should have received a copy of the GNU Lesser General Public
#  License along with this library; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA 02111-1307 USA

""" Characterization tests for mixing intbv with the numeric types.

These tests pin the current behaviour so that changing the class
hierarchy (bitarray as the base of intbv) does not change it.
"""

import pytest

from myhdl import intbv, modbv, uintba, sintba, sfixba, concat, Signal

a = intbv(5)[8:]
u = uintba(5, 8)
s = intbv(-3, min=-8, max=8)
si = sintba(-3, 4)


def test_numeric_from_intbv():
    assert repr(uintba(a)) == 'uintba(0x5, high=8)'
    assert repr(sintba(s)) == 'sintba(-0x3, high=4)'


def test_mixed_compare_and_add():
    assert (u == a) is True
    assert (a == u) is True
    assert (si == s) is True
    assert repr(u + a) == 'uintba(0xa, high=8)'
    assert repr(a + u) == 'uintba(0xa, high=8)'
    assert repr(si + s) == 'sintba(-0x6, high=4)'
    assert repr(sfixba(1.5, 4, -2) + a) == 'sfixba(+0x6.8, high=5, low=-2)'
    assert (u < a) is False


def test_mixed_bitwise_raises():
    with pytest.raises(TypeError):
        a & u
    with pytest.raises(TypeError):
        u & a


def test_concat_mixed():
    assert repr(concat(u, a)) == 'uintba(0x505, high=16)'
    c = concat(a, u)
    assert type(c) is intbv
    assert repr(c) == 'intbv(1285)'
    assert len(c) == 16


def test_intbv_own_behaviour():
    assert f'{a}' == '05'
    assert str(s) == 'd'
    with pytest.raises(TypeError):
        format(a, 'x')
    with pytest.raises(TypeError):
        format(a, 'd')
    assert len(intbv(5)) == 0
    assert repr(intbv(5)[3:]) == 'intbv(5)'
    assert a.signed() == 5
    assert bin(a) == '0b101'
    assert hex(a) == '0x5'
    with pytest.raises(TypeError):
        hash(a)
    m = modbv(0)[4:]
    m += 17
    assert repr(m) == 'modbv(1)'


def test_signal_assignments():
    # A Signal of intbv refuses a numeric value (pinned as today's behaviour)
    t = Signal(intbv(0)[8:])
    with pytest.raises(TypeError):
        t.next = uintba(3, 8)
    # A Signal of uintba accepts an intbv value and keeps its type
    s2 = Signal(uintba(0, 8))
    s2.next = intbv(3)[8:]
    assert repr(s2._next) == 'uintba(0x3, high=8)'
