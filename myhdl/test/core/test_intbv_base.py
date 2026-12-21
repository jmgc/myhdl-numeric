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
from myhdl.numeric._bitarray import bitarray, _isNumeric, _isNumericType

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
    # A Signal of intbv accepts numeric values (uintba, sintba, bitarray)
    s1 = Signal(intbv(0)[8:]); s1.next = uintba(3, 8); assert s1._next == 3
    s3 = Signal(intbv(0, min=-8, max=8)); s3.next = sintba(-3, 4)
    assert s3._next == -3
    s4 = Signal(intbv(0)[8:]); s4.next = bitarray(5, 8); assert s4._next == 5
    with pytest.raises(ValueError):
        Signal(intbv(0)[4:]).next = uintba(200, 8)
    with pytest.raises(TypeError, match="Expected int or intbv, got sfixba"):
        Signal(intbv(0)[8:]).next = sfixba(1.5, 4, -2)
    # a modbv signal wraps a numeric value like an int
    s5 = Signal(modbv(0)[4:]); s5.next = uintba(19, 8); assert s5._next == 3
    # A Signal of uintba accepts an intbv value and keeps its type
    s2 = Signal(uintba(0, 8))
    s2.next = intbv(3)[8:]
    assert repr(s2._next) == 'uintba(0x3, high=8)'


def test_intbv_is_bitarray():
    assert isinstance(intbv(5)[8:], bitarray) and isinstance(modbv(0)[4:], bitarray)
    assert not _isNumeric(intbv(5)[8:]) and _isNumeric(uintba(5, 8))


def test_is_numeric_type():
    assert not _isNumericType(intbv) and not _isNumericType(modbv)
    assert _isNumericType(bitarray) and _isNumericType(uintba)
    assert _isNumericType(sintba) and _isNumericType(sfixba)
    assert not _isNumericType(int)


def test_intbv_bounds_and_width():
    assert intbv(5)[8:].high == 8 and intbv(5)[8:].low == 0
    assert intbv(5).high == 0 and intbv(5).low == 0
    assert intbv(-3, min=-8, max=8).is_signed is True
    assert intbv(5)[8:].is_signed is False


def test_intbv_defines_every_bitarray_dunder():
    missing = [n for n in vars(bitarray) if n.startswith('__') and n.endswith('__')
               and n not in ('__dict__', '__weakref__', '__module__', '__doc__')
               and n not in vars(intbv)]
    # Python 2 names that Python 3 never calls
    assert missing == [] or set(missing) <= {'__div__', '__rdiv__', '__idiv__'}


def test_intbv_as_high_argument_is_an_int():
    # bitarray(value, high) reads high.high/high.low from a bit vector;
    # an intbv there is still used as int(high).
    assert repr(bitarray(5, intbv(5)[8:])) == "bitarray('101', high=5, low=2)"


def test_numeric_from_intbv_signal_raises():
    # a Signal delegates attribute lookup to its intbv value; the numeric
    # constructors still refuse it
    for cls in (bitarray, uintba, sintba):
        with pytest.raises(TypeError):
            cls(Signal(intbv(5)[8:]))


def test_numeric_only_methods_raise():
    x = intbv(5)[8:]
    calls = {'resize': (8,), 'swap': (), 'unsigned': (), 'internal': (),
             'and_reduce': (), 'or_reduce': (), 'xor_reduce': ()}
    for name, args in calls.items():
        with pytest.raises(TypeError, match="use uintba or sintba"):
            getattr(x, name)(*args)
    assert x.signed() == 5


def test_resize_refuses_intbv_format():
    fmt = intbv(0)[8:]
    for value in (sintba(3, 8), sfixba(3, 8, 0)):
        with pytest.raises(TypeError, match="use uintba or sintba"):
            value.resize(fmt)
        with pytest.raises(TypeError, match="use uintba or sintba"):
            value.resize(modbv(0)[8:])
    with pytest.raises(TypeError, match="use uintba or sintba"):
        uintba(3, 8).resize(fmt)
    # int and numeric formats keep working
    assert sintba(3, 8).resize(4).high == 4
    assert sintba(3, 8).resize(sintba(0, 6)).high == 6
    assert sfixba(3, 8, 0).resize(sfixba(0, 6, 0)).high == 6


def test_intbv_from_numeric():
    v = intbv(uintba(5, 8))
    assert v == 5 and len(v) == 8 and v.min == 0 and v.max == 256
    # a plain bitarray is unsigned too
    b = intbv(bitarray(5))
    assert b == 5 and b.min == 0 and len(b) == len(bitarray(5))
    sval = sintba(-3, 4)
    assert sval._val == -3
    w = intbv(sval)
    assert w == -3 and len(w) == 4 and w.min == -8 and w.max == 8
    assert intbv(sintba(3, 4)) == 3
    with pytest.raises(TypeError, match="intbv of an sfixba: use int"):
        intbv(sfixba(1.5, 4, -2))
    # modbv inherits the constructor
    m = modbv(uintba(5, 8))
    assert m == 5 and len(m) == 8


def test_intbv_from_intbv_unchanged():
    for src in (intbv(5, min=-8, max=8), modbv(5, min=0, max=16)):
        c = intbv(src)
        assert c == 5 and c.min == src.min and c.max == src.max
        assert len(c) == len(src)
