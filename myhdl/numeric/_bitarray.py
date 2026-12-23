#  This file is part of the myhdl_numeric library, a Python package for using
#  Python as a Hardware Description Language.
#
#  Copyright (C) 2015 Jase M. Gomez
#
#  The myhdl_numeric library is free software; you can redistribute it and/or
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

""" Module with the bitarray class """

from copy import copy
import warnings


def _isNumeric(obj):
    """True for the numeric types (bitarray, uintba, sintba, sfixba),
    False for intbv and modbv."""
    return isinstance(obj, bitarray) and not obj._intbv_compat  # any bit vector


def _isNumericType(cls):
    """The same test for a class."""
    return issubclass(cls, bitarray) and not cls._intbv_compat  # any bit vector


def _isIntbv(obj):
    """True for intbv and modbv."""
    # looked up on the type, not the object: a Signal forwards attribute
    # lookup to its value, so the instance form would take Signal(intbv)
    # for an intbv
    return bool(getattr(type(obj), '_intbv_compat', False))


def _signedOperand(value):
    """An operand as the numeric operators combine it.

    A plain bitarray gives a copy of its raw bits; any other numeric value
    gives its signed view, value.signed()."""
    if type(value) is bitarray:
        return copy(value)
    if _isIntbv(value):
        return value.signed()
    if value.is_signed is False:
        # a uintba, one bit wider: its value as a signed operand
        return type(value)(value, high=value.high + 1)
    return copy(value)


def _refuseNumberCompare(self, other):
    """Raise TypeError when a plain bitarray is compared with a number.

    Raw bits have no numeric value: comparing them with an int, a bool, an
    intbv or a modbv must say which reading (unsigned or signed) is meant."""
    if type(self) is bitarray and (isinstance(other, int) or _isIntbv(other)):
        raise TypeError("a bitarray (raw bits) does not compare with %s: "
                        "compare uintba(...) or sintba(...) of it"
                        % type(other).__name__)


def _rawBitsOperandError(symbol):
    """The TypeError for an arithmetic or bitwise operation on raw bits."""
    return TypeError("unsupported operand for %s: a bitarray (raw bits) has "
                     "no numeric value: use uintba(...) or sintba(...) of it"
                     % symbol)


def _rawBitsBinary(symbol):
    """A binary operator a plain bitarray does not have.

    Raw bits raise TypeError with the uintba()/sintba() advice; the
    subclasses that inherit the operator return NotImplemented, as
    before. Python has already tried the other operand's reflected
    operator when this one is reached on a plain bitarray, so raising
    hides no supported combination."""
    def method(self, other, *args):
        if type(self) is bitarray:
            raise _rawBitsOperandError(symbol)
        return NotImplemented
    return method


def _rawBitsCompare(symbol):
    """An ordering a plain bitarray does not have (see _rawBitsBinary)."""
    def method(self, other):
        if type(self) is bitarray:
            raise TypeError("'%s': a bitarray (raw bits) has no order: "
                            "compare uintba(...) or sintba(...) of it" % symbol)
        return NotImplemented
    return method


class bitarray:

    # True only for intbv, which becomes a subclass of bitarray (see
    # _isNumeric).
    _intbv_compat = False

    def __init__(self, *args, **kwargs):
        value, high, low = self._get_arguments(*args, **kwargs)

        if (high is not None) and (low is not None) and (high == low):
            raise TypeError(type(self).__name__ + " must have a size.")

        if isinstance(value, bool):
            if high is None:
                value = int(value)
            elif high - low != 1:
                raise TypeError("Initialisation with a bool must have a size of 1")

        # intbv and modbv; looked up on the type, so that a Signal (which
        # delegates attribute lookup to its value) is not taken for one
        if _isIntbv(value):
            self._from_int(int(value), len(value), 0)
        elif isinstance(value, int):
            if value == 0:
                self._zero(value, high, low)
            else:
                self._from_int(value, high, low)
        elif isinstance(value, str):
            if ('1' in value) or ('-' in value):
                self._from_string(value, high, low)
            else:
                self._zero(value, high, low)
        elif _isNumeric(value):
            explicit = len(args) > 1 or 'high' in kwargs
            if (value.is_signed is True) and (self.is_signed is False):
                if _isNumeric(value) and type(value).__name__ == 'sfixba':
                    value = value.unsigned()
                else:
                    # a signed value read as unsigned: its bits
                    value = value.signed()
            elif (value.is_signed is False) and (self.is_signed is True):
                # an unsigned value keeps its value: a sign bit is added
                value = value.signed()
                if not explicit:
                    high = value.high
            if type(value) is bitarray and self.is_signed is True and \
                    explicit:
                # raw bits are read as two's complement at their own
                # width, then extended to the width given
                value = type(self)(value)
            if value._val == 0:
                self._zero(value, high, low)
            else:
                self._from_bitarray(value, high, low)
        else:
            raise TypeError("bitarray constructor val should be int, string "
                            "or bitarray child: {}".format(type(value)))

    _signed = None

    @property
    def is_signed(self):
        return self._signed

    @staticmethod
    def _get_arguments(*args, **kwargs):
        value = 0
        high = None
        low = None
        value_format = None

        i = -1
        for i, arg in enumerate(args):
            if i > 0 and _isNumeric(arg):
                value_format = arg
                break
            if i == 0:
                value = arg
            elif i == 1:
                high = arg
            elif i == 2:
                low = arg
            else:
                raise TypeError("Too much positional arguments")
        else:
            if value_format is None:
                if _isNumeric(value):
                    value_format = value
        length = len(args)
        if length != (i + 1):
            raise TypeError("No positional arguments allowed after "
                            "value_format object")
        if (length == 0) and ('value' in kwargs):
            value = kwargs['value']

        if high is None:
            if ('high' in kwargs):
                high = kwargs['high']
            elif value_format is not None:
                high = value_format.high

        if low is None:
            if ('low' in kwargs):
                low = kwargs['low']
            elif value_format is not None:
                low = value_format.low
        return (value, high, low)

    def _zero(self, val, high, low):
        if _isNumeric(val):
            if (high is None) and (low is None):
                self._high = val.high
                self._low = val.low
            else:
                self._handle_limits(high, low, len(val))
        elif isinstance(val, str):
            self._handle_limits(high, low, len(val))
        else:
            self._handle_limits(high, low, 1)
        self._val = int(0)

    def _convert_string(self, value):
        if '__' in value:
            warnings.warn("At least two join underscores in the string: " +
                          value, RuntimeWarning)

        if value[0] in ('+', '-', '_'):
            warnings.warn("Only 0 or 1 allowed in the leftmost character: " +
                          value, RuntimeWarning)

        value = value.replace('_', '')

        self._val = int(value, 2)

        return len(value)

    def _from_string(self, value, high, low):
        length = self._convert_string(value)

        self._handle_limits(high, low, length)

        ba_length = self._high - self._low
        if (length != ba_length):
            warnings.warn("String has different length than vector: "
                          "{0}, {1}".format(length, ba_length),
                          RuntimeWarning)

        self._wrap()

    def _from_int(self, value, high, low):
        val = int(value)

        length = val.bit_length()

        if length == 0:
            self._val = int(0)
            length = 1
        else:
            self._val = val

        if self._signed:
            length += 1  # Add the sign bit

        self._handle_limits(high, low, length)

        self_length = self._high - self._low

        if self._signed is True:
            # two's complement: -2**(n-1) <= val < 2**(n-1)
            if self_length > 0:
                fits = (self._val >> (self_length - 1)) in (0, -1)
            else:
                fits = self._val == 0
        else:
            fits = abs(self._val) >> self_length == 0
        if not fits:
            warnings.warn("Vector truncated: "
                          "{0}, {1}".format(length, self_length),
                          RuntimeWarning)

        self._wrap()

    def _from_bitarray(self, value, high, low):
        ba_length = len(value)

        if high is None and low is None:
            self._high = value.high
            self._low = value.low
        else:
            self._handle_limits(high, low, ba_length)

        if (self._high != value.high) or (self._low != value.low):
            if type(self) == type(value):
                self._resize(value)
            else:
                if value.is_signed and not self.is_signed:
                    high = self._high + 1
                else:
                    high = self._high
                origin = type(value)(0, high, value.low)
                origin._resize(value)
                destination = type(self)(0, self)
                destination._resize(origin)
                self._val = destination._val
        else:
            self._val = value._val
        self._wrap()

    def _resize(self, value):
        """Just truncate and/or zeropadding"""
        tmp = value._val
        dlow = self._low - value._low
        if dlow < 0:
            tmp &= ((1 << (self._high - self._low)) - 1) >> -dlow
            self._val = tmp << -dlow
        elif dlow >= 0:
            tmp &= ((1 << (self._high - self._low)) - 1) << dlow
            self._val = tmp >> dlow

    def _handle_limits(self, high, low, length):
        if (high is None) and (low is None):
            self._low = 0
            self._high = length
        elif (high is None):
            self._low = int(low)
            self._high = length + self._low
        elif (low is None):
            # an intbv has high and low too, but is taken as int(high)
            if hasattr(high, 'high') and hasattr(high, 'low') and \
                    not _isIntbv(high):
                self._high = high.high
                self._low = high.low
            else:
                # downto 0, whatever the value; a value with a fraction
                # (sfixba) passes its own low
                self._high = int(high)
                self._low = 0
        else:
            self._high = int(high)
            self._low = int(low)

        if self._high <= self._low:
            warnings.warn("High must be greater than low: "
                          "{0}, {1}".format(self._high, self._low),
                          RuntimeWarning)

    def _wrap(self):
        length = self._high - self._low
        mask = (1 << length) - 1
        self._val &= mask

    @property
    def _nrbits(self):
        return self._high - self._low

    # support for the 'val' attribute
    @property
    def val(self):
        return copy(self)

    # support for the 'high' and 'low' attributes
    @property
    def high(self):
        return self._high

    @property
    def low(self):
        return self._low

    def _get_max(self):
        raise TypeError(type(self).__name__ + " does not have a max value")

    max = property(lambda self: self._get_max(), None)

    def _get_min(self):
        raise TypeError(type(self).__name__ + " does not have a min value")

    min = property(lambda self: self._get_min(), None)

    # math utility functions
    @staticmethod
    def _divide(l, r):
        neg_quot = False

        if r < 0:
            r = -r
            neg_quot = True
        if l < 0:
            l = -l
            neg_quot = not neg_quot

        division = l // r

        if neg_quot:
            division = -division

        return division

    @staticmethod
    def _module(l, r):
        xnum = abs(l)

        if r < 0:
            xdenom = -r
            rneg = True
        else:
            xdenom = r
            rneg = False
        module = xnum % xdenom
        if rneg and (l < 0):
            module = -module
        elif rneg and (module != 0):
            module -= xdenom
        elif (l < 0) and (module != 0):
            module = xdenom - module
        return module

    # copy methods
    def __copy__(self):
        result = type(self)(self)
        return result

    def __deepcopy__(self, visit):
        result = type(self)(self)
        return result

    # iterator method
    def __iter__(self):
        return iter([self[i]
                     for i in range(self._high - 1, self._low - 1, -1)])

    # logical testing
    def __bool__(self):
        return bool(self._val)

    __nonzero__ = __bool__

    # length
    def __len__(self):
        return self._high - self._low

    # indexing and slicing methods

    def __getitem__(self, key):
        if isinstance(key, slice):
            if key.step is not None and key.step.__index__() != 1:
                raise TypeError(f"Step {key.step} not supported")
            i, j = key.start, key.stop
            if j is None:  # default
                j = self._low
            else:
                j = j.__index__()
            if i is None:  # default
                i = self._high
            else:
                i = i.__index__()
            if i <= j:
                warnings.warn("bitarray[i:j] requires i > j: "
                              "i, j = {0}, {1}".format(i, j),
                              RuntimeWarning)
            if (i > self._high) or (j < self._low):
                raise IndexError("bitarray[i:j] requires i and j between "
                                 "the margins: high, i, j, low = "
                                 "{0}, {1}, {2}, {3}".format(self._high,
                                                             i, j, self._low))

            res = type(self)(high=i - j, low=0)

            disp = j - self._low

            if disp > 0:
                val = self._val >> disp
            else:
                val = self._val << -disp
            res._val = val
            res._wrap()

            return res
        else:
            i = key.__index__()
            if (i >= self._high) or (i < self._low):
                raise IndexError("bitarray[i] requires i between "
                                 "the margins: high, i, low = "
                                 "{0}, {1}, {2}".format(self._high,
                                                        i, self._low))
            i -= self._low
            res = bool((self._val >> i) & 0x1)

            return res

    def __setitem__(self, key, val):
        # convert val to int to avoid confusion with bitarray or Signals

        if isinstance(key, slice):
            i, j = key.start, key.stop
            if j is None:  # default
                j = self._low
            else:
                j = j.__index__()
            if i is None:  # default
                i = self._high
            else:
                i = i.__index__()
            if i <= j:
                raise IndexError("bitarray[i:j] = v requires i > j: "
                                 "i, j, v = {0}, {1}, {2}".format(i, j, val))
            if (i > self._high) or (j < self._low):
                raise IndexError("bitarray[i:j] = v requires i and j "
                                 "between the margins: high, i, j, low = "
                                 "{0}, {1}, {2}, {3}".format(self._high,
                                                             i, j, self._low))

            if not _isNumeric(val):
                if hasattr(val, 'val'):
                    tmp = val.val
                    if _isNumeric(tmp):
                        data = tmp
                    else:
                        data = bitarray(tmp, i - j, 0)
                else:
                    data = bitarray(val, i - j, 0)
            else:
                data = val

            length = len(data)
            ba_length = i - j
            if length != ba_length:
                warnings.warn("Argument does not fit inside the range: "
                              "{0}, {1}".format(length, ba_length),
                              RuntimeWarning)

            value = data._val

            mask = (1 << (i - j)) - 1
            self._val &= ~(mask << (j - self._low))
            self._val |= ((value & mask) << (j - self._low))
        else:
            i = key.__index__()
            # a plain bitarray refuses to compare with an int
            if (type(val) is not bitarray) and \
                    ((val in (0, 1)) or (val is bool)):
                val = bool(val)
            elif _isNumeric(val) and (len(val) == 1):
                val = bool(val)
            else:
                warnings.warn("bitarray[i] = v requires v in (0, 1), "
                              "i: {0}, v: {1}".format(i, val),
                              RuntimeWarning)
            if (i >= self._high) or (i < self._low):
                raise IndexError("bitarray[i] = v requires i between "
                                 "the margins: high, i, low = "
                                 "{0}, {1}, {2}".format(self._high,
                                                        i, self._low))
            if val:
                self._val |= (1 << (i - self._low))
            else:
                self._val &= ~(1 << (i - self._low))

        self._wrap()

    def _not_implemented_binary(self, arg):
        return NotImplemented

    # integer-like methods: raw bits have none
    __add__ = __radd__ = _rawBitsBinary('+')
    __sub__ = __rsub__ = _rawBitsBinary('-')
    __mul__ = __rmul__ = _rawBitsBinary('*')
    __div__ = __rdiv__ = __truediv__ = __rtruediv__ = _rawBitsBinary('/')
    __floordiv__ = __rfloordiv__ = _rawBitsBinary('//')
    __mod__ = __rmod__ = _rawBitsBinary('%')
    __pow__ = __rpow__ = _rawBitsBinary('**')
    __rlshift__ = _rawBitsBinary('<<')
    __rrshift__ = _rawBitsBinary('>>')

    def __lshift__(self, other):
        if isinstance(other, int):
            result = copy(self)
            result._val = self._val << other
            result._wrap()
            return result
        else:
            return NotImplemented

    def __rshift__(self, other):
        if isinstance(other, int):
            result = copy(self)
            result._val = self._val >> other
            result._wrap()
            return result
        else:
            return NotImplemented

    def __and__(self, other):
        if _isNumeric(other):
            high = max(self._high, other.high)
            low = min(self._low, other.low)
            try:
                left = _signedOperand(self).resize(high + 1, low)
                result = type(self)(0, high, low)
                right = type(self)(_signedOperand(other), high + 1, low)
            except:
                return NotImplemented
            result._val = left._val & right._val
            result._wrap()
            return result
        elif type(self) is bitarray and \
                (isinstance(other, int) or _isIntbv(other)):
            raise _rawBitsOperandError('&')
        else:
            return NotImplemented

    __rand__ = __and__

    def __or__(self, other):
        if _isNumeric(other):
            high = max(self._high, other.high)
            low = min(self._low, other.low)
            try:
                left = _signedOperand(self).resize(high + 1, low)
                result = type(self)(0, high, low)
                right = type(self)(_signedOperand(other), high + 1, low)
            except:
                return NotImplemented
            result._val = left._val | right._val
            result._wrap()
            return result
        elif type(self) is bitarray and \
                (isinstance(other, int) or _isIntbv(other)):
            raise _rawBitsOperandError('|')
        else:
            return NotImplemented

    __ror__ = __or__

    def __xor__(self, other):
        if _isNumeric(other):
            high = max(self._high, other.high)
            low = min(self._low, other.low)
            try:
                left = _signedOperand(self).resize(high + 1, low)
                result = type(self)(0, high, low)
                right = type(self)(_signedOperand(other), high + 1, low)
            except:
                return NotImplemented
            result._val = left._val ^ right._val
            result._wrap()
            return result
        elif type(self) is bitarray and \
                (isinstance(other, int) or _isIntbv(other)):
            raise _rawBitsOperandError('^')
        else:
            return NotImplemented

    __rxor__ = __xor__

    def _not_implemented_in_place(self, arg):
        return NotImplemented

    __iadd__ = __isub__ = __imul__ = __ifloordiv__ = \
        __itruediv__ = __idiv__ = __imod__ = __ipow__ = \
        _not_implemented_in_place

    def __iand__(self, other):
        value = self & other
        value = value[self._high:self._low]
        self._val = value._val
        self._wrap()
        return self

    def __ior__(self, other):
        value = self | other
        value = value[self._high:self._low]
        self._val = value._val
        self._wrap()
        return self

    def __ixor__(self, other):
        value = self ^ other
        value = value[self._high:self._low]
        self._val = value._val
        self._wrap()
        return self

    def __ilshift__(self, other):
        if isinstance(other, int):
            value = other
        elif _isNumeric(other) and (other.low == 0):
            value = other
        else:
            return NotImplemented
        self._val <<= int(value)
        self._wrap()
        return self

    def __irshift__(self, other):
        if isinstance(other, int):
            value = other
        elif _isNumeric(other) and (other.low == 0):
            value = other
        else:
            return NotImplemented
        self._val >>= int(value)
        self._wrap()
        return self

    def _not_implemented_unary(self):
        return NotImplemented

    __neg__ = __pos__ = __abs__ = __float__ = _not_implemented_unary

    def __int__(self):
        return int(self._val)

    def __invert__(self):
        result = type(self)(0, self._high, self._low)
        result._val = ~self._val
        result._wrap()
        return result

    def __index__(self):
        return self._val

    # comparisons
    def __eq__(self, other):
        _refuseNumberCompare(self, other)
        if _isNumeric(other):
            if (self._high == other.high) and \
                    (self._low == other.low):
                return (self._val == other._val)
            else:
                return NotImplemented
        else:
            return NotImplemented

    def __ne__(self, other):
        _refuseNumberCompare(self, other)
        if _isNumeric(other):
            return (self._high != other.high) or \
                (self._low != other.low) or \
                (self._val != other._val)
        else:
            return NotImplemented

    __lt__ = _rawBitsCompare('<')
    __le__ = _rawBitsCompare('<=')
    __gt__ = _rawBitsCompare('>')
    __ge__ = _rawBitsCompare('>=')

    # representation
    def __str__(self):
        length = self._high - self._low
        format_str = '{{0:0{0}b}}'.format(length)
        result_str = format_str.format(self._val & ((1 << length) - 1))
        return result_str

    def __repr__(self):
        return "bitarray('%s', high=%d, low=%d)" % \
            (self.__str__(), self._high, self._low)

    def __format__(self, format_spec):
        # b, o and x give the bits, as VHDL's to_bstring, to_ostring and
        # to_hstring do: padded to whole digits with the sign bit of a
        # sintba, with zeros otherwise (the stored value of a sintba is
        # negative, so masking it extends the sign)
        if format_spec in ('', 's', 'b'):
            return self.__str__()
        elif format_spec == 'd':
            if type(self) is bitarray:
                raise ValueError("Unknown format code 'd' for raw bits "
                                 "(bitarray): they have no numeric value; "
                                 "use uintba(...) or sintba(...) of them")
            return str(self.__index__())
        elif format_spec in ('o', 'x'):
            n = 3 if format_spec == 'o' else 4
            width = self._high - self._low
            digits = -(-width // n)
            mask = (1 << (digits * n)) - 1
            return f"{self._val & mask:0{digits}{format_spec}}"
        else:
            return format(self.__index__(), format_spec)

    def _rawBits(self, extra):
        width = self._high - self._low
        return bitarray(self._val & ((1 << width) - 1), width + extra, 0)

    def unsigned(self):
        """ The bits as raw bits, with a leading 0: every constructor
        reads them as the unsigned number they stand for. """
        return self._rawBits(1)

    def signed(self):
        """ The bits as raw bits that every constructor reads as the
        signed value: the same bits, with a leading 0 for an unsigned
        number (a uintba). Raw bits are read as two's complement. """
        return self._rawBits(1 if self.is_signed is False else 0)

    def _bits(self):
        """ The bits as a non-negative int: two's complement for a
        negative value. """
        return self._val & ((1 << (self._high - self._low)) - 1)

    def and_reduce(self):
        """ True if every bit is 1 (VHDL and_reduce). """
        return self._bits() == (1 << (self._high - self._low)) - 1

    def or_reduce(self):
        """ True if any bit is 1 (VHDL or_reduce). """
        return self._bits() != 0

    def xor_reduce(self):
        """ True if an odd number of bits are 1 (VHDL xor_reduce). """
        return bin(self._bits()).count('1') % 2 == 1

    def resize(self, *args):
        length = len(args)
        value = self
        if length == 1:
            value_format = args[0]
            if _isIntbv(value_format):
                raise TypeError("resize: an intbv is not a format: "
                                "use uintba or sintba")
            if _isNumeric(value_format):
                high = value_format.high
                low = value_format.low
            else:
                raise TypeError("If only one arguments is given, "
                                "it must be the format.")
        elif length == 2:
            high = args[0]
            low = args[1]
        else:
            raise TypeError("Incorrect number of arguments")
        result = type(value)(0, high, low)
        result._resize(value)
        result._wrap()
        return result

    def swap(self):
        result = type(self)(0, self._high, self._low)
        if self._val != 0:
            value = self._val
            reverse_buffer = 0
            for _ in range(self._high-self._low):
                reverse_buffer <<= 1
                reverse_buffer |= value & 1
                value >>= 1
            result._val = reverse_buffer
            result._wrap()
        return result

    @property
    def internal(self):
        return self._val

    def __hash__(self):
        # equal objects hash equal: raw bits are equal with the same bits
        # in the same format, a number (uintba) with the same value
        if type(self) is bitarray:
            return hash((self._val, self._high, self._low))
        return hash(self._val)
