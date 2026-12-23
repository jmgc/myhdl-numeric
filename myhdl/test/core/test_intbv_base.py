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
    assert repr(c) == "bitarray('0000010100000101', high=16, low=0)"
    assert len(c) == 16


def test_concat_returns_bitarray():
    assert repr(concat(a, u)) == \
        "bitarray('0000010100000101', high=16, low=0)"
    assert repr(concat(True, False, '1')) == "bitarray('101', high=3, low=0)"
    assert repr(concat(Signal(intbv(5)[4:]), True)) == \
        "bitarray('01011', high=5, low=0)"
    assert repr(concat(5, True)) == \
        "bitarray('1011', high=4, low=0)"   # 5 takes 3 bits
    with pytest.raises(TypeError, match="concat: an unsized negative first "
                                        "argument has no width"):
        concat(-1, True)


def test_bitarray_signed_unsigned_reinterpret():
    # raw bits: the constructor reads them
    b = bitarray(7, 3, 0)
    assert repr(b.signed()) == "bitarray('111', high=3, low=0)"
    assert repr(b.unsigned()) == "bitarray('0111', high=4, low=0)"
    assert repr(sintba(b.signed())) == 'sintba(-0x1, high=3)'
    assert repr(sintba(b.unsigned())) == 'sintba(0x7, high=4)'
    assert sintba(concat(True, True, True).signed()) == -1
    assert sintba(concat(intbv(5, min=0, max=8), True, True).signed()) == -9


def test_numeric_signed_unsigned():
    # raw bits, with a leading 0 when the number is not negative
    assert repr(uintba(7, 3).signed()) == "bitarray('0111', high=4, low=0)"
    assert repr(uintba(7, 3).unsigned()) == "bitarray('0111', high=4, low=0)"
    assert repr(sintba(-1, 3).signed()) == "bitarray('111', high=3, low=0)"
    assert repr(sintba(-1, 3).unsigned()) == \
        "bitarray('0111', high=4, low=0)"
    f = sfixba(-0.5, 2, -2)
    assert repr(f.signed()) == 'sfixba(-0x0.8, high=2, low=-2)'
    assert repr(f.unsigned()) == 'sfixba(+0x0.8, high=3, low=-2)'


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
    assert repr(bitarray(5, intbv(5)[8:])) == "bitarray('00101', high=5, low=0)"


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


def test_bitarray_operands_keep_raw_bits():
    # numeric operators read a plain bitarray operand as raw bits, not
    # through bitarray.signed() (values pinned before signed() changed)
    b3 = bitarray(0b101, 3, 0)
    b8 = bitarray(0xf0, 8, 0)
    assert repr(b3 | b8) == "bitarray('11110101', high=8, low=0)"
    assert repr(b3 ^ b8) == "bitarray('11110101', high=8, low=0)"
    assert repr(b8 & b3) == "bitarray('00000000', high=8, low=0)"
    # sfixba construction and in-place operators (values fail if these
    # sites read the bitarray through bitarray.signed())
    # raw bits are two's complement at their own width, as sintba reads
    # them; .unsigned() adds the zero bit that keeps them positive
    assert repr(sfixba(b3, 4, 0)) == 'sfixba(-0x3., high=4, low=0)'
    assert repr(sfixba(b3.unsigned(), 4, 0)) == 'sfixba(+0x5., high=4, low=0)'
    # arithmetic with raw bits is refused: read them as an sfixba first
    x = sfixba(1.5, 4, -2)
    x += sfixba(bitarray(0b11, 1, -1), 1, -1)
    assert repr(x) == 'sfixba(+0x1.0, high=4, low=-2)'
    x = sfixba(1.5, 4, -2)
    x -= sfixba(bitarray(0b11, 1, -1), 1, -1)
    assert repr(x) == 'sfixba(+0x2.0, high=4, low=-2)'
    with pytest.raises(TypeError, match=r"a bitarray \(raw bits\)"):
        x += bitarray(0b11, 1, -1)


BITS_COMPARE = r"compare uintba\(\.\.\.\) or sintba\(\.\.\.\) of it"


@pytest.mark.parametrize('number', [5, True, intbv(5)[3:], modbv(5)[3:]],
                         ids=['int', 'bool', 'intbv', 'modbv'])
def test_bitarray_number_equality_raises(number):
    b = bitarray(5, 3, 0)
    with pytest.raises(TypeError, match=BITS_COMPARE):
        b == number
    with pytest.raises(TypeError, match=BITS_COMPARE):
        number == b
    with pytest.raises(TypeError, match=BITS_COMPARE):
        b != number
    with pytest.raises(TypeError, match=BITS_COMPARE):
        number != b
    with pytest.raises(TypeError, match=BITS_COMPARE):
        concat(True, False, True) == number


def test_numeric_equality_unchanged():
    b = bitarray(5, 3, 0)
    assert b == bitarray(5, 3, 0)
    assert not (b != bitarray(5, 3, 0))
    assert b == uintba(5, 3)
    assert uintba(5, 3) == 5
    assert uintba(5, 3) == intbv(5)[3:]
    assert sintba(-1, 3) == -1
    assert sfixba(1.5, 4, -2) == 1.5
    assert uintba(concat(True, False, True)) == 5


@pytest.mark.parametrize('number', [intbv(5)[3:], modbv(5)[3:]],
                         ids=['intbv', 'modbv'])
def test_intbv_bitarray_compare_names_its_type(number):
    b = bitarray(5, 3, 0)
    name = type(number).__name__
    for compare in (lambda: number == b, lambda: number != b,
                    lambda: number < b, lambda: number <= b,
                    lambda: number > b, lambda: number >= b,
                    lambda: Signal(number) == b):
        with pytest.raises(TypeError, match="compare with %s: " % name):
            compare()


RAW_BITS_ADVICE = r"use uintba\(\.\.\.\) or sintba\(\.\.\.\) of it"


def test_bitarray_arithmetic_advice():
    b = concat(intbv(5)[3:], True)
    for op in (lambda: b + 1, lambda: 1 + b, lambda: b - 1, lambda: b * b,
               lambda: b // 2, lambda: b % 2, lambda: b ** 2,
               lambda: 1 << b, lambda: b & 1, lambda: 1 | b,
               lambda: b ^ intbv(1)[4:], lambda: intbv(1)[4:] & b,
               lambda: uintba(1, 4) + b, lambda: b + uintba(1, 4),
               lambda: b + sintba(1, 4), lambda: b + intbv(1)[4:]):
        with pytest.raises(TypeError, match=RAW_BITS_ADVICE):
            op()
    c = concat(intbv(5)[3:], True)
    with pytest.raises(TypeError, match=RAW_BITS_ADVICE):
        c += 1
    for op in (lambda: b < 5, lambda: 5 <= b, lambda: b > True,
               lambda: uintba(1, 4) < b):
        with pytest.raises(TypeError, match=BITS_COMPARE):
            op()


def test_numeric_operators_with_bitarray_unchanged():
    b = bitarray(5, 4, 0)
    # bitwise operators with raw bits keep raw bits
    assert type(b & uintba(1, 4)) is bitarray
    assert type(uintba(1, 4) & b) is bitarray
    # arithmetic and ordering with raw bits are refused, sfixba included
    with pytest.raises(TypeError, match=r"a bitarray \(raw bits\)"):
        sfixba(1.5, 4, -2) + b
    with pytest.raises(TypeError, match=r"a bitarray \(raw bits\)"):
        b < sfixba(7.5, 5, -2)
    # numeric types that do not support an operator return NotImplemented
    assert bitarray.__add__(uintba(1, 4), 1) is NotImplemented
    assert bitarray.__lt__(uintba(1, 4), 1) is NotImplemented


def test_intbv_refusal_method_names():
    for name in ('resize', 'swap', 'unsigned', 'internal',
                 'and_reduce', 'or_reduce', 'xor_reduce'):
        method = getattr(intbv, name)
        assert method.__name__ == name
        assert method.__qualname__ == 'intbv.' + name
        assert 'use uintba or sintba' in method.__doc__
