#  This file is part of the myhdl library, a Python package for using
#  Python as a Hardware Description Language.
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

"""Verilog code for the numeric types (bitarray, uintba, sintba, sfixba).

Verilog has no fixed point types, and its expression widths depend on the
context, so the numeric operations are converted to Verilog functions of
fixed widths, one for each operation and operand formats.

The function bodies are not written by hand: the numeric library itself is
run with symbolic values.  Each numeric object keeps its value in ``_val``;
a symbolic ``_val`` (:class:`SymInt`) records every integer operation as a
Verilog statement on a wide signed register, which holds the exact Python
integer.  Everything the library decides on formats (types, high, low,
rounding and overflow modes) is plain Python, so the converted operation
follows the library to the letter.  The few library methods that branch on
the value itself are replaced, while the symbolic run lasts, by versions
that select between both outcomes (:func:`ite`).
"""

import operator
import re
import sys
from contextlib import contextmanager
from copy import copy

from ..numeric._bitarray import bitarray, _isNumeric
from ..numeric._sintba import sintba
from ..numeric._uintba import uintba
from ..numeric._sfixba import sfixba, fixmath


class DynamicBranch(Exception):
    """The numeric library branched on a symbolic value."""


class _WidthOverflow(Exception):
    """A constant does not fit in the width of the helper registers."""


class _Body:
    """The statements and registers of one Verilog function."""

    def __init__(self, width):
        self.width = width
        self.lines = []
        self.regs = []
        self.bits = []
        self.reals = []

    def reg(self, expr):
        name = "t%d" % len(self.regs)
        self.regs.append(name)
        self.lines.append("%s = %s;" % (name, expr))
        return name

    def bit(self, expr):
        name = "b%d" % len(self.bits)
        self.bits.append(name)
        self.lines.append("%s = %s;" % (name, expr))
        return name

    def real(self, expr):
        name = "r%d" % len(self.reals)
        self.reals.append(name)
        self.lines.append("%s = %s;" % (name, expr))
        return name


_body = None


def _lit(n):
    """A literal of the width of the registers."""
    n = int(n)
    width = _body.width
    if abs(n) >= (1 << (width - 2)):
        raise _WidthOverflow()
    if n < 0:
        return "(-%d'sh%x)" % (width, -n)
    return "%d'sh%x" % (width, n)


def _name(value):
    if isinstance(value, SymInt):
        return value.v
    if isinstance(value, SymBool):
        return "(%s ? %s : %s)" % (value.v, _lit(1), _lit(0))
    if isinstance(value, (bool, int)):
        return _lit(value)
    raise TypeError("Unexpected operand: %r" % (value,))


def _cond(value):
    if isinstance(value, SymBool):
        return value.v
    if isinstance(value, SymInt):
        return "(%s != %s)" % (value.v, _lit(0))
    return "1'b1" if value else "1'b0"


# The library constructors test for a zero value only to shorten their
# work: the general path gives zero too.  The test is static for them.
_ZERO_TESTS = {bitarray.__init__.__code__, sfixba.__init__.__code__}


class SymFloat(float):
    """A symbolic float: a Verilog real register."""

    def __new__(cls, v):
        result = float.__new__(cls, 0.0)
        result.v = v
        return result

    @staticmethod
    def _real(value):
        if isinstance(value, SymFloat):
            return value.v
        if isinstance(value, (int, float)):
            return repr(float(value))
        raise TypeError("Unexpected operand: %r" % (value,))

    def _bin(self, other, fmt):
        if not isinstance(other, (int, float)) or isinstance(other, SymInt):
            return NotImplemented
        return SymFloat(_body.real(fmt % (self.v, self._real(other))))

    def _rbin(self, other, fmt):
        if not isinstance(other, (int, float)) or isinstance(other, SymInt):
            return NotImplemented
        return SymFloat(_body.real(fmt % (self._real(other), self.v)))

    def __add__(self, other):
        return self._bin(other, "%s + %s")

    def __radd__(self, other):
        return self._rbin(other, "%s + %s")

    def __sub__(self, other):
        return self._bin(other, "%s - %s")

    def __rsub__(self, other):
        return self._rbin(other, "%s - %s")

    def __mul__(self, other):
        return self._bin(other, "%s * %s")

    def __rmul__(self, other):
        return self._rbin(other, "%s * %s")

    def __truediv__(self, other):
        return self._bin(other, "%s / %s")

    def __rtruediv__(self, other):
        return self._rbin(other, "%s / %s")

    def __neg__(self):
        return SymFloat(_body.real("-%s" % self.v))

    def _cmp(self, other, op, zero_test=None):
        if not isinstance(other, (int, float)) or isinstance(other, SymInt):
            return NotImplemented
        if zero_test is not None and (isinstance(other, SymFloat) or
                                      other != 0):
            zero_test = None
        return SymBool(_body.bit("%s %s %s" % (self.v, op,
                                               self._real(other))),
                       zero_test)

    def __eq__(self, other):
        return self._cmp(other, "==", False)

    def __ne__(self, other):
        return self._cmp(other, "!=", True)

    def __lt__(self, other):
        return self._cmp(other, "<")

    def __le__(self, other):
        return self._cmp(other, "<=")

    def __gt__(self, other):
        return self._cmp(other, ">")

    def __ge__(self, other):
        return self._cmp(other, ">=")

    __hash__ = None

    def __bool__(self):
        raise DynamicBranch("branch on a value")

    def _static(self, *args):
        raise DynamicBranch("static use of a value")

    __int__ = __index__ = __float__ = __trunc__ = __round__ = _static
    __floor__ = __ceil__ = __abs__ = __mod__ = __floordiv__ = _static
    __pow__ = __rpow__ = is_integer = hex = as_integer_ratio = _static

    def __repr__(self):
        return "SymFloat(%s)" % self.v


class SymBool:
    """A symbolic boolean: a one bit Verilog register."""

    def __init__(self, v, zero_test=None):
        self.v = v
        self.zero_test = zero_test

    def __bool__(self):
        if self.zero_test is not None and \
                sys._getframe(1).f_code in _ZERO_TESTS:
            return self.zero_test
        raise DynamicBranch("branch on a value")

    def _bin(self, other, op):
        if isinstance(other, bool):
            other = "1'b1" if other else "1'b0"
        elif isinstance(other, SymBool):
            other = other.v
        else:
            return NotImplemented
        return SymBool(_body.bit("%s %s %s" % (self.v, op, other)))

    def __and__(self, other):
        return self._bin(other, "&")

    __rand__ = __and__

    def __or__(self, other):
        return self._bin(other, "|")

    __ror__ = __or__

    def __xor__(self, other):
        return self._bin(other, "^")

    __rxor__ = __xor__

    def __invert__(self):
        return SymBool(_body.bit("!%s" % self.v))

    def __eq__(self, other):
        return ~self._bin(other, "^")

    def __ne__(self, other):
        return self._bin(other, "^")

    __hash__ = None


def bool_not(value):
    if isinstance(value, SymBool):
        return ~value
    return not value


def bool_and(*values):
    result = True
    for value in values:
        if isinstance(value, SymBool):
            result = value if result is True else result & value
        elif not value:
            return False
    return result


def bool_or(*values):
    result = False
    for value in values:
        if isinstance(value, SymBool):
            result = value if result is False else result | value
        elif value:
            return True
    return result


def ite(cond, a, b):
    """cond ? a : b, for integer values."""
    if isinstance(cond, SymInt):
        cond = cond != 0
    if not isinstance(cond, SymBool):
        return a if cond else b
    if not _is_sym(a, b) and a == b:
        return a
    return SymInt(_body.reg("%s ? %s : %s" % (cond.v, _name(a), _name(b))))


class SymInt(int):
    """A symbolic integer: a wide signed Verilog register."""

    def __new__(cls, v):
        result = int.__new__(cls, 0)
        result.v = v
        return result

    def _bin(self, other, fmt):
        if not isinstance(other, (int, SymBool)):
            return NotImplemented
        return SymInt(_body.reg(fmt % (self.v, _name(other))))

    def _rbin(self, other, fmt):
        if not isinstance(other, (int, SymBool)):
            return NotImplemented
        return SymInt(_body.reg(fmt % (_name(other), self.v)))

    def _cmp(self, other, op, zero_test=None):
        if not isinstance(other, (int, SymBool)):
            return NotImplemented
        if zero_test is not None and (isinstance(other, SymInt) or
                                      other != 0):
            zero_test = None
        return SymBool(_body.bit("%s %s %s" % (self.v, op, _name(other))),
                       zero_test)

    def __add__(self, other):
        return self._bin(other, "%s + %s")

    def __radd__(self, other):
        return self._rbin(other, "%s + %s")

    def __sub__(self, other):
        return self._bin(other, "%s - %s")

    def __rsub__(self, other):
        return self._rbin(other, "%s - %s")

    def __mul__(self, other):
        return self._bin(other, "%s * %s")

    def __rmul__(self, other):
        return self._rbin(other, "%s * %s")

    def __and__(self, other):
        return self._bin(other, "%s & %s")

    def __rand__(self, other):
        return self._rbin(other, "%s & %s")

    def __or__(self, other):
        return self._bin(other, "%s | %s")

    def __ror__(self, other):
        return self._rbin(other, "%s | %s")

    def __xor__(self, other):
        return self._bin(other, "%s ^ %s")

    def __rxor__(self, other):
        return self._rbin(other, "%s ^ %s")

    def __lshift__(self, other):
        return self._bin(other, "%s <<< %s")

    def __rlshift__(self, other):
        return self._rbin(other, "%s <<< %s")

    def __rshift__(self, other):
        return self._bin(other, "%s >>> %s")

    def __rrshift__(self, other):
        return self._rbin(other, "%s >>> %s")

    @staticmethod
    def _floordiv(a, b):
        # Python floors, Verilog truncates
        a, b = _name(a), _name(b)
        q = _body.reg("%s / %s" % (a, b))
        r = _body.reg("%s %% %s" % (a, b))
        zero = _lit(0)
        return SymInt(_body.reg(
            "((%s != %s) && ((%s < %s) != (%s < %s))) ? %s - %s : %s" %
            (r, zero, r, zero, b, zero, q, _lit(1), q)))

    @staticmethod
    def _mod(a, b):
        a, b = _name(a), _name(b)
        r = _body.reg("%s %% %s" % (a, b))
        zero = _lit(0)
        return SymInt(_body.reg(
            "((%s != %s) && ((%s < %s) != (%s < %s))) ? %s + %s : %s" %
            (r, zero, r, zero, b, zero, r, b, r)))

    def __floordiv__(self, other):
        if not isinstance(other, int):
            return NotImplemented
        return self._floordiv(self, other)

    def __rfloordiv__(self, other):
        if not isinstance(other, int):
            return NotImplemented
        return self._floordiv(other, self)

    def __mod__(self, other):
        if not isinstance(other, int):
            return NotImplemented
        return self._mod(self, other)

    def __rmod__(self, other):
        if not isinstance(other, int):
            return NotImplemented
        return self._mod(other, self)

    def __neg__(self):
        return SymInt(_body.reg("-%s" % self.v))

    def __pos__(self):
        return self

    def __invert__(self):
        return SymInt(_body.reg("~%s" % self.v))

    def __abs__(self):
        return ite(self < 0, -self, self)

    def __eq__(self, other):
        return self._cmp(other, "==", False)

    def __ne__(self, other):
        return self._cmp(other, "!=", True)

    def __lt__(self, other):
        return self._cmp(other, "<")

    def __le__(self, other):
        return self._cmp(other, "<=")

    def __gt__(self, other):
        return self._cmp(other, ">")

    def __ge__(self, other):
        return self._cmp(other, ">=")

    __hash__ = None

    def __bool__(self):
        raise DynamicBranch("branch on a value")

    def _static(self, *args):
        raise DynamicBranch("static use of a value")

    __int__ = __index__ = __float__ = bit_length = __trunc__ = _static
    __round__ = __floor__ = __ceil__ = _static

    def __repr__(self):
        return "SymInt(%s)" % self.v


def _bits(value, high, low=0):
    """The bits [high-1:low] of an integer, as a non negative integer."""
    if isinstance(value, SymInt):
        return SymInt(_body.reg("%s[%d:%d]" % (value.v, high - 1, low)))
    return (value >> low) & ((1 << (high - low)) - 1)


def _bit(value, index):
    if isinstance(value, SymInt):
        if isinstance(index, SymInt):
            return SymBool(_body.bit("%s[%s]" % (value.v, index.v)))
        return SymBool(_body.bit("%s[%d]" % (value.v, index)))
    if isinstance(index, SymInt):
        return ((value >> index) & 1) != 0
    return bool((value >> index) & 1)


def _sign_extend(value, width):
    if isinstance(value, SymInt):
        return SymInt(_body.reg("$signed(%s[%d:0])" % (value.v, width - 1)))
    lim = 1 << (width - 1)
    value &= (1 << width) - 1
    return value - (lim << 1) if value & lim else value


def _is_sym(*values):
    for value in values:
        if isinstance(value, (SymInt, SymBool, SymFloat)):
            return True
        if _isNumeric(value) and isinstance(value._val, SymInt):
            return True
    return False


# Symbolic versions of the library methods that branch on the values.

_patches = {}


def _patch(cls, name):
    def decorator(func):
        _patches[(cls, name)] = func
        return func

    return decorator


def _orig(cls, name):
    return _originals[(cls, name)]


_originals = {}


@_patch(sintba, '_wrap')
def _sintba_wrap(self):
    if not _is_sym(self):
        return _orig(sintba, '_wrap')(self)
    self._val = _sign_extend(self._val, self._high)


@_patch(sfixba, '_wrap')
def _sfixba_wrap(self):
    if not _is_sym(self):
        return _orig(sfixba, '_wrap')(self)
    self._val = _sign_extend(self._val, self._high - self._low)


@_patch(bitarray, '_from_int')
def _bitarray_from_int(self, value, high, low):
    if not _is_sym(value):
        return _orig(bitarray, '_from_int')(self, value, high, low)
    self._val = value
    length = 32 if self._signed else 31
    self._handle_limits(high, low, length)
    self._wrap()


@_patch(uintba, '_from_int')
def _uintba_from_int(self, value, high, low=0):
    if not _is_sym(value):
        return _orig(uintba, '_from_int')(self, value, high, low)
    _bitarray_from_int(self, value, high, low)


@_patch(sfixba, '_from_int')
def _sfixba_from_int(self, value, high, low):
    if not _is_sym(value):
        return _orig(sfixba, '_from_int')(self, value, high, low)
    # a Verilog integer: 32 bits, the sign bit included
    length = 32
    if low is None:
        low = 0
    self._handle_limits(high, low, length)
    if self._high >= 0:
        self._resize(bitarray(value, length, 0))
        self._wrap()
    else:
        self._val = 0


@_patch(sfixba, '_from_float')
def _sfixba_from_float(self, value, high, low):
    if not _is_sym(value):
        return _orig(sfixba, '_from_float')(self, value, high, low)
    if high is None or low is None:
        raise DynamicBranch("format of a float value")
    self._handle_limits(high, low, high - low)
    high, low = self._high, self._low
    # The value with two more fraction bits: the rounding bit, and a bit
    # for all the lower ones.  It is floored: the bits of the two's
    # complement value.  Large values are clipped, beyond the range.
    scaled = value * float(2 ** (2 - low))
    bound = float(2 ** (high - low + 3))
    clipped = SymFloat(_body.real("(%s >= %s) ? %s : ((%s < %s) ? %s : %s)" %
                                  (scaled.v, repr(bound), repr(bound),
                                   scaled.v, repr(-bound), repr(-bound),
                                   scaled.v)))
    rounded = SymInt(_body.reg(clipped.v))  # to the nearest integer
    floor = SymInt(_body.reg("(%s > %s) ? %s - %s : %s" %
                             (rounded.v, clipped.v, rounded.v, _lit(1),
                              rounded.v)))
    sticky = SymBool(_body.bit("(%s - %s) != 0.0" % (clipped.v, floor.v)))
    bits = bitarray(0, high + 3, low - 2)
    bits._val = floor | ite(sticky, 1, 0)
    self._resize(bits, self.overflow, self.rounding)
    self._wrap()


@_patch(bitarray, '_divide')
def _divide(l, r):
    if not _is_sym(l, r):
        return _originals[(bitarray, '_divide')](l, r)
    # Verilog division truncates, as _divide does
    return SymInt(_body.reg("%s / %s" % (_name(l), _name(r))))


@_patch(bitarray, '_module')
def _module(l, r):
    if not _is_sym(l, r):
        return _originals[(bitarray, '_module')](l, r)
    xnum = abs(l)
    rneg = r < 0
    xdenom = ite(rneg, -r, r)
    module = xnum % xdenom
    lneg = l < 0
    nonzero = module != 0
    return ite(bool_and(rneg, lneg), -module,
               ite(bool_and(rneg, nonzero), module - xdenom,
                   ite(bool_and(lneg, nonzero), xdenom - module, module)))


@_patch(bitarray, '__getitem__')
def _getitem(self, key):
    if isinstance(key, slice) or not _is_sym(self, key):
        return _orig(bitarray, '__getitem__')(self, key)
    if isinstance(key, SymInt):
        return _bit(self._val, key - self._low)
    i = key.__index__()
    if (i >= self._high) or (i < self._low):
        raise IndexError("bitarray[i] requires i between the margins")
    return _bit(self._val, i - self._low)


@_patch(bitarray, '__setitem__')
def _setitem(self, key, val):
    if isinstance(key, slice) or not _is_sym(self, key, val):
        return _orig(bitarray, '__setitem__')(self, key, val)
    if isinstance(key, SymInt):
        index = key - self._low
        mask = 1 << index
    else:
        index = key.__index__() - self._low
        mask = 1 << index
    if _isNumeric(val):
        val = val._val != 0
    if isinstance(val, (SymBool, SymInt)):
        set_ = ite(val, mask, 0)
        self._val = (self._val & ~mask) | set_
    elif val:
        self._val = self._val | mask
    else:
        self._val = self._val & ~mask
    self._wrap()


@_patch(bitarray, '__ilshift__')
def _ilshift(self, other):
    if not _is_sym(self, other):
        return _orig(bitarray, '__ilshift__')(self, other)
    if _isNumeric(other) and other.low == 0:
        other = other._val
    elif not isinstance(other, int):
        return NotImplemented
    self._val = self._val << other
    self._wrap()
    return self


@_patch(bitarray, '__irshift__')
def _irshift(self, other):
    if not _is_sym(self, other):
        return _orig(bitarray, '__irshift__')(self, other)
    if _isNumeric(other) and other.low == 0:
        other = other._val
    elif not isinstance(other, int):
        return NotImplemented
    self._val = self._val >> other
    self._wrap()
    return self


@_patch(bitarray, 'swap')
def _swap(self):
    if not _is_sym(self):
        return _orig(bitarray, 'swap')(self)
    result = type(self)(0, self._high, self._low)
    value = self._val
    reverse_buffer = 0
    for _ in range(self._high - self._low):
        reverse_buffer = reverse_buffer << 1
        reverse_buffer = reverse_buffer | (value & 1)
        value = value >> 1
    result._val = reverse_buffer
    result._wrap()
    return result


def _shift(op, rop):
    def method(self, other):
        if not _is_sym(self, other):
            return _orig(sintba, op)(self, other)
        if isinstance(other, int):
            value = other
        elif isinstance(other, sintba):
            value = other._val
        else:
            return NotImplemented
        result = copy(self)
        result._val = rop(self._val, value)
        result._wrap()
        return result

    return method


_patch(sintba, '__lshift__')(_shift('__lshift__', operator.lshift))
_patch(sintba, '__rshift__')(_shift('__rshift__', operator.rshift))


@_patch(sintba, '__abs__')
def _sintba_abs(self):
    if not _is_sym(self):
        return _orig(sintba, '__abs__')(self)
    return type(self)(abs(self._val), self)


@_patch(sintba, '__ne__')
def _sintba_ne(self, other):
    return bool_not(self == other)


@_patch(sfixba, '__ne__')
def _sfixba_ne(self, other):
    return bool_not(self == other)


@_patch(sfixba, '__abs__')
def _sfixba_abs(self):
    if not _is_sym(self):
        return _orig(sfixba, '__abs__')(self)
    result = type(self)(0, self, high=self._high + 1)
    result._val = abs(self._val)
    return result


def _saturated(high, low, sign):
    """The raw bits of the largest value, or the smallest if sign."""
    val = (1 << (high - low - 1)) - 1
    if isinstance(sign, SymBool):
        return ite(sign, val + 1, val)
    return val + 1 if sign else val


@_patch(sfixba, '_resize')
def _sfixba_resize(self, val, overflow=None, rounding=None):
    if not _is_sym(val):
        return _orig(sfixba, '_resize')(self, val, overflow, rounding)
    if overflow is None or not hasattr(fixmath.overflows, str(overflow)):
        overflow_style = self._overflow
    else:
        overflow_style = overflow
    if rounding is None or not hasattr(fixmath.roundings, str(rounding)):
        rounding_style = self._rounding
    else:
        rounding_style = rounding
    saturate = overflow_style == fixmath.overflows.saturate
    round_ = rounding_style == fixmath.roundings.round

    arghigh = val._high
    arglow = val._low
    left_index = self._high
    right_index = self._low
    width = left_index - right_index
    if left_index <= right_index:
        raise TypeError('The result value must have a size')

    invec = val._val  # bit k of invec is bit k + arglow of val
    sign = _bit(invec, arghigh - 1 - arglow)
    needs_rounding = False

    if right_index >= arghigh:  # sign expansion
        result = ite(sign, (1 << width) - 1, 0)
        if round_:
            if right_index == arghigh:
                needs_rounding = True
            else:
                result = 0
    elif left_index <= arglow:  # overflow
        if saturate:
            result = ite(_bits(invec, arghigh - arglow) != 0,
                         _saturated(left_index, right_index, sign), 0)
        else:
            result = 0
    elif arghigh > left_index:
        top = _bits(invec, arghigh - 1 - arglow, left_index - 1 - arglow)
        ones = (1 << (arghigh - left_index)) - 1
        if right_index > arglow:
            kept = _bits(invec, left_index - arglow, right_index - arglow)
        else:
            kept = _bits(invec, left_index - arglow) << (arglow - right_index)
        if saturate:
            overflows = ite(sign, top != ones, top != 0)
            overflows = overflows != 0
            result = ite(overflows, _saturated(left_index, right_index, sign),
                         kept)
            if right_index > arglow and round_:
                needs_rounding = bool_not(overflows)
        else:
            result = kept
            needs_rounding = right_index > arglow and round_
    else:  # arghigh <= left_index
        if arglow >= right_index:
            result = _bits(invec, arghigh - arglow) << (arglow - right_index)
        else:
            result = _bits(invec, arghigh - arglow, right_index - arglow)
            needs_rounding = round_
        if left_index > arghigh:  # sign extend
            ones = ((1 << (left_index - arghigh)) - 1) << \
                (arghigh - right_index)
            result = result | ite(sign, ones, 0)

    if needs_rounding is not False:
        # round to nearest, ties to even
        length = right_index - arglow
        lsb = _bit(result, 0) if isinstance(result, SymInt) else \
            bool(result & 1)
        remainder_msb = _bit(invec, length - 1)
        if length > 1:
            rest = _bits(invec, length - 1) != 0
            rounds = bool_and(remainder_msb, bool_or(lsb, rest))
        else:
            rounds = bool_and(lsb, remainder_msb)
        rounds = bool_and(needs_rounding, rounds)
        maximum = (1 << (width - 1)) - 1
        rounded = (result + 1) & ((1 << width) - 1)
        if saturate:
            rounded = ite(result == maximum, maximum, rounded)
        result = ite(rounds, rounded, result)
    self._val = result


@_patch(sfixba, '__truediv__')
def _sfixba_truediv(self, other):
    if not _is_sym(self, other):
        return _orig(sfixba, '__truediv__')(self, other)
    if isinstance(other, (int, float)):
        value = sfixba(other, self)
    elif isinstance(other, sfixba):
        value = other
    elif _isNumeric(other):
        value = sfixba(other, maths=self)
    else:
        return NotImplemented
    high = self._high - value._low + 1
    low = self._low - value._high + 1
    zero = sfixba(0, high, low)
    zero_val = ite(self._val >= 0, zero.max - 1, zero.min)
    l = self.resize(self._high + 1,
                    self._high - (high - low + self._guard_bits) + 1,
                    fixmath(overflow=fixmath.overflows.wrap,
                            rounding=fixmath.roundings.truncate))
    division = self._divide(l._val, value._val)
    dresult = sfixba(0, high, low - self._guard_bits)
    dresult._val = division
    result = dresult.resize(high, low, self)
    result._val = ite(value._val == 0, zero_val, result._val)
    return result


@_patch(sfixba, '__mod__')
def _sfixba_mod(self, other):
    if not _is_sym(self, other):
        return _orig(sfixba, '__mod__')(self, other)
    if isinstance(other, (int, float)):
        value = sfixba(other, self)
    elif isinstance(other, sfixba):
        value = other
    elif _isNumeric(other):
        value = sfixba(other, maths=self)
    else:
        return NotImplemented
    l_abs = abs(self)
    r_abs = abs(value)
    l_resize = l_abs.resize(max(l_abs._high, r_abs._low + 1),
                            r_abs._low - self._guard_bits,
                            fixmath(overflow=fixmath.overflows.wrap,
                                    rounding=fixmath.roundings.truncate))
    r_resize = r_abs.resize(r_abs._high,
                            r_abs._low - self._guard_bits,
                            fixmath(overflow=fixmath.overflows.wrap,
                                    rounding=fixmath.roundings.truncate))
    rem_result = sfixba(0, r_resize)

    high = value._high
    low = min(value._low, self._low)
    result = sfixba(0, high, low)
    # saturated by the sign of the dividend, as fixed_pkg does
    zero_val = ite(self._val >= 0, result.max - 1, result.min)

    dresult = sfixba(0, min(self._high, value._high) + 1,
                     min(self._low, value._low))
    if r_abs._low < l_abs._high:
        rem_result._val = l_resize._val % r_resize._val
        dresult = rem_result.resize(dresult.high, dresult.low,
                                    fixmath(overflow=fixmath.overflows.wrap,
                                            rounding=self.rounding))
    if l_abs._low < r_abs._low:
        dhigh = min(r_abs._low, l_abs._high)
        dresult[dhigh:l_abs._low] = l_abs[dhigh:l_abs._low]

    nonzero = dresult._val != 0
    lneg = self._val < 0
    rneg = value._val < 0

    def resized(arg):
        tmp = sfixba(0, result)
        tmp._resize(arg)
        return tmp._val

    val = ite(bool_and(lneg, bool_not(rneg), nonzero), resized(value - dresult),
              ite(bool_and(lneg, rneg), resized(-dresult),
                  ite(bool_and(bool_not(lneg), rneg, nonzero),
                      resized(dresult + value), resized(dresult))))
    result._val = val
    result._wrap()
    result._val = ite(r_resize._val == 0, zero_val, result._val)
    return result


@_patch(sfixba, '__floordiv__')
def _sfixba_floordiv(self, other):
    if not _is_sym(self, other):
        return _orig(sfixba, '__floordiv__')(self, other)
    if isinstance(other, (int, float)):
        value = sfixba(other, self)
    elif isinstance(other, sfixba):
        value = other
    elif _isNumeric(other):
        value = sfixba(other, maths=self)
    else:
        return NotImplemented
    # the floor of the exact quotient; by zero, the floor of the saturated
    # division
    low = min(self._low, value._low)
    result = sfixba(0, max(self._high - value._low + 1, 2), 0)
    quotient = (self._val << (self._low - low)) // \
        (value._val << (value._low - low))
    zero = (self / value).floor()
    result._val = ite(value._val == 0, zero._val, quotient)
    return result


@contextmanager
def symbolic(body):
    """Run the numeric library with symbolic values."""
    global _body
    if _body is not None:
        raise AssertionError("nested symbolic numeric run")
    _body = body
    for (cls, name), func in _patches.items():
        _originals[(cls, name)] = cls.__dict__[name]
        if name in ('_divide', '_module'):
            func = staticmethod(func)
        setattr(cls, name, func)
    try:
        yield body
    finally:
        for (cls, name) in _patches:
            setattr(cls, name, _originals[(cls, name)])
        _body = None


# Operands of the converted operations


class Dynamic:
    """A value known in the converted code only."""

    def __init__(self, expr, proto=None, bits=32):
        self.expr = expr
        self.proto = proto
        # the width of an int: a Verilog integer, or a wider signed value
        self.bits = bits

    @property
    def is_int(self):
        return self.proto is int

    @property
    def is_bool(self):
        return self.proto is bool

    def key(self):
        if self.proto is int and self.bits != 32:
            return "int%d" % self.bits
        if self.proto in (int, bool, float):
            return self.proto.__name__
        return format_key(proto_of(self.proto))

    def width(self):
        if self.proto is int:
            return self.bits
        if self.proto is float:
            return 64
        if self.proto is bool:
            return 1
        return len(self.proto)


def format_key(obj):
    key = (type(obj).__name__, obj.high, obj.low)
    if isinstance(obj, sfixba):
        key += (str(obj.overflow), str(obj.rounding), obj.guard_bits)
    return key


def static_key(value):
    if _isNumeric(value):
        return ('const',) + format_key(value) + (value._val,)
    if hasattr(value, '_init') and _isNumeric(value._init):
        # a signal used as a format
        return ('format',) + format_key(value._init)
    if isinstance(value, fixmath):
        return ('fixmath', str(value.overflow), str(value.rounding),
                value.guard_bits)
    return (type(value).__name__, repr(value))


def proto_of(obj):
    """A fresh numeric object of the format of obj."""
    if hasattr(obj, '_init') and _isNumeric(obj._init):
        obj = obj._init
    result = copy(obj)
    return result


def is_numeric(obj):
    return _isNumeric(obj) or \
        (hasattr(obj, '_init') and _isNumeric(obj._init))


def raw_literal(value):
    """A Verilog literal with the bits of a numeric value."""
    width = len(value)
    bits = value._val & ((1 << width) - 1)
    if value.is_signed:
        return "$signed(%d'h%x)" % (width, bits)
    return "%d'h%x" % (width, bits)


_re_names = re.compile(r"\b[tbr][0-9]+\b")


def raw_value(fmt, value):
    """A numeric value of the format fmt, with the raw bits value."""
    result = copy(fmt)
    result._val = value
    result._wrap()
    return result


def magnitude(x, shift):
    """The magnitude of the raw value of x, shifted left."""
    return abs(x._val) << shift


class _TraceInt(int):
    """A stand-in for the raw value of a number, that records how a
    format method of the library prints its digits.

    It formats as placeholder characters, one per digit, that give the
    position of the digit (the least significant is 0)."""

    def __new__(cls, trace, neg, shift=0):
        result = int.__new__(cls, -1 if neg else 1)
        result.trace = trace
        result.neg = neg
        result.shift = shift
        return result

    def __abs__(self):
        return _TraceInt(self.trace, False, self.shift)

    def __lshift__(self, other):
        if not isinstance(other, int) or isinstance(other, _TraceInt):
            return NotImplemented
        return _TraceInt(self.trace, self.neg, self.shift + other)

    def __format__(self, spec):
        m = re.match(r"^(0?)([0-9]*)([box])$", spec)
        if m is None:
            raise DynamicBranch("format %r of a value" % spec)
        base = {'b': 2, 'o': 8, 'x': 16}[m.group(3)]
        width = int(m.group(2) or 0)
        self.trace.uses.append((base, self.shift))
        n = max(self.trace.digits, width)
        digits = "".join(chr(_DIGIT0 + d) for d in range(n - 1, -1, -1))
        return ("-" if self.neg else "") + digits

    def _static(self, *args):
        raise DynamicBranch("use of the value in a format")

    __int__ = __index__ = __add__ = __radd__ = __sub__ = __rsub__ = _static
    __mul__ = __rmul__ = __and__ = __or__ = __rshift__ = __neg__ = _static


_DIGIT0 = 0xE000


class _Trace:
    def __init__(self, digits):
        self.digits = digits
        self.uses = []


def format_layouts(fmt, spec):
    """How format(x, spec) prints a number x of the format fmt.

    Returns (base, shift, layouts): the digits printed are those of
    magnitude(x, shift) in base; layouts maps (negative, number of
    digits) to the parts of the text: strings, and (high, low) runs of
    digits, high and low included.  Raises DynamicBranch if the text is
    not of that kind."""
    bits = {2: 1, 8: 3, 16: 4}
    width = len(fmt)
    found = None
    layouts = {}
    for neg in (False, True):
        biggest = (1 << (width - 1)) if neg else (1 << (width - 1)) - 1
        n = 1
        while True:
            trace = _Trace(n)
            x = copy(fmt)
            x._val = _TraceInt(trace, neg)
            try:
                text = format(x, spec)
            except DynamicBranch:
                raise
            except Exception as e:  # the library rejects the format
                raise DynamicBranch("format %r: %s" % (spec, e))
            for use in trace.uses:
                if found is None:
                    found = use
                elif use != found:
                    raise DynamicBranch("format %r: several values" % spec)
            parts = []
            for c in text:
                d = ord(c) - _DIGIT0
                if 0 <= d < 0x1000:
                    if parts and isinstance(parts[-1], tuple) and \
                            parts[-1][1] == d + 1:
                        parts[-1] = (parts[-1][0], d)
                    else:
                        parts.append((d, d))
                elif parts and isinstance(parts[-1], str):
                    parts[-1] += c
                else:
                    parts.append(c)
            layouts[neg, n] = parts
            if found is None:
                break  # no digits: a constant text
            base, shift = found
            if (biggest << shift) < base ** n:
                break
            n += 1
    if found is None:
        return None, 0, layouts
    base, shift = found
    return bits[base], shift, layouts


def _live_statements(lines, result):
    """The statements the result depends on."""
    live = set(_re_names.findall(result))
    kept = []
    for line in reversed(lines):
        target, expr = line[:-1].split(" = ", 1)
        if target in live:
            kept.append(line)
            live.update(_re_names.findall(expr))
    kept.reverse()
    return kept


class NumericFunctions:
    """The numeric helper functions of a Verilog module."""

    def __init__(self):
        self.functions = {}
        self.code = []

    def __bool__(self):
        return bool(self.code)

    def text(self):
        return "".join(self.code)

    def call(self, name, func, operands, params=()):
        """Verilog code for func(*operands).

        Operands are Dynamic (Verilog expressions) or plain Python values.
        Returns (verilog, result): result is the format of the value of the
        Verilog code (a numeric object of value 0), bool or int; or
        (None, result) when the result is static, result being the value.
        """
        key = (name, params) + tuple(op.key() if isinstance(op, Dynamic)
                                     else static_key(op) for op in operands)
        dynamics = [op for op in operands if isinstance(op, Dynamic)]
        if not dynamics:
            return None, func(*operands)
        if key in self.functions:
            fname, result = self.functions[key]
        else:
            fname = "myhdl_num_%d_%s" % (len(self.functions), name)
            result = self._build(fname, func, operands)
            self.functions[key] = (fname, result)
        args = ", ".join(op.expr for op in dynamics)
        return "%s(%s)" % (fname, args), result

    def _build(self, fname, func, operands):
        width = 64 + 2 * sum(op.width() for op in operands
                             if isinstance(op, Dynamic))
        for op in operands:
            if _isNumeric(op):
                width += 2 * len(op)
        while True:
            body = _Body(width)
            try:
                return self._build_body(fname, func, operands, body)
            except _WidthOverflow:
                width *= 2

    def _build_body(self, fname, func, operands, body):
        decls = []
        args = []
        with symbolic(body):
            for i, op in enumerate(operands):
                if not isinstance(op, Dynamic):
                    args.append(op)
                    continue
                name = "a%d" % i
                if op.proto is int and op.bits != 32:
                    decls.append("input signed [%d:0] %s;" %
                                 (op.bits - 1, name))
                    args.append(SymInt(body.reg(name)))
                elif op.proto is int:
                    decls.append("input integer %s;" % name)
                    args.append(SymInt(body.reg(name)))
                elif op.proto is float:
                    decls.append("input real %s;" % name)
                    args.append(SymFloat(name))
                elif op.proto is bool:
                    decls.append("input %s;" % name)
                    args.append(SymBool(name))
                else:
                    proto = proto_of(op.proto)
                    sign = "signed " if proto.is_signed else ""
                    decls.append("input %s[%d:0] %s;" %
                                 (sign, len(proto) - 1, name))
                    proto._val = SymInt(body.reg(name))
                    args.append(proto)
            result = func(*args)
            if _isNumeric(result):
                fmt = type(result)(0, result)
                width = len(result)
                sign = "signed " if result.is_signed else ""
                header = "function %s[%d:0] %s;" % (sign, width - 1, fname)
                ret = _bits(result._val, width) if isinstance(
                    result._val, SymInt) else None
                value = ret.v if ret is not None else \
                    "%d'h%x" % (width, result._val & ((1 << width) - 1))
            elif isinstance(result, (SymBool, bool)):
                header = "function %s;" % fname
                value = _cond(result)
                fmt = bool
            elif isinstance(result, int):
                header = "function integer %s;" % fname
                value = _name(result)
                fmt = int
            else:
                raise TypeError("Unexpected result: %r" % (result,))
        statements = _live_statements(body.lines, value)
        targets = set(line.split(" = ", 1)[0] for line in statements)
        regs = [r for r in body.regs if r in targets]
        bits = [b for b in body.bits if b in targets]
        lines = [header]
        lines.extend("    " + d for d in decls)
        if regs:
            lines.append("    reg signed [%d:0] %s;" %
                         (body.width - 1, ", ".join(regs)))
        if bits:
            lines.append("    reg %s;" % ", ".join(bits))
        reals = [r for r in body.reals if r in targets]
        if reals:
            lines.append("    real %s;" % ", ".join(reals))
        lines.append("begin")
        lines.extend("    " + line for line in statements)
        lines.append("    %s = %s;" % (fname, value))
        lines.append("end")
        lines.append("endfunction")
        self.code.append("\n".join(lines) + "\n\n")
        return fmt
