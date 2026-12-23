"""Format specifications of the numeric types, as VHDL prints them.

b, o and x give the stored bits, as VHDL-2008's to_bstring, to_ostring
and to_hstring do (hex in lower case); d gives the value of a uintba or
a sintba; f gives the exact decimal value of an sfixba, rounded half to
even to a given precision."""

from decimal import Decimal, ROUND_HALF_EVEN, localcontext
import random

import pytest

from myhdl import uintba, sintba, sfixba, bitarray


# -- the references: VHDL's algorithms, written out on strings -----------

def _vhdl_digits(bits, n, pad):
    """The radix 2**n digits of a string of bits, padded on the left with
    the bit pad to whole digits (to_ostring, to_hstring of a vector)."""
    bits = pad * (-len(bits) % n) + bits
    return ''.join('%x' % int(bits[k:k + n], 2)
                   for k in range(0, len(bits), n))


def _sfixed_bits(x):
    """The bits of x, a dict from the VHDL index (high - 1 to low)."""
    width = x.high - x.low
    raw = x._val & ((1 << width) - 1)
    return {i: (raw >> (i - x.low)) & 1 for i in range(x.low, x.high)}


def _vhdl_sfixed(x, n):
    """TO_STRING (n=1), TO_OSTRING (n=3) or TO_HSTRING (n=4) of an
    sfixed, following fixed_generic_pkg: a value with no integer bits is
    resized to n integer bits (one for TO_STRING), a value with no
    fraction bits to n fraction bits (one for TO_STRING)."""
    bits = _sfixed_bits(x)
    h, l = x.high - 1, x.low
    if h < 0:
        h = n - 1
    if l >= 0:
        l = -n
    sign = bits[x.high - 1]

    def bit(i):
        if i in bits:
            return str(bits[i])
        # sign extension on the left, zeros on the right
        return str(sign) if i > x.high - 1 else '0'

    whole = ''.join(bit(i) for i in range(h, -1, -1))
    fraction = ''.join(bit(i) for i in range(-1, l - 1, -1))
    if n == 1:
        return whole + '.' + fraction
    fraction += '0' * (-len(fraction) % n)
    return _vhdl_digits(whole, n, str(sign)) + '.' + \
        _vhdl_digits(fraction, n, '0')


def _exact_f(x, precision=None):
    """The exact decimal value of x, rounded half to even."""
    places = max(-x.low, 0) if precision is None else precision
    with localcontext() as ctx:
        ctx.prec = 1000
        value = Decimal(x._val) * Decimal(2) ** x.low
        text = format(value.quantize(Decimal(1).scaleb(-places),
                                     rounding=ROUND_HALF_EVEN), 'f')
    if x._val < 0 and not text.startswith('-'):
        text = '-' + text
    return text


def _sfixbas(high, low):
    width = high - low
    if width <= 10:
        raws = range(-(1 << (width - 1)), 1 << (width - 1))
    else:
        rng = random.Random(width * 1000 + low)
        raws = [rng.randrange(-(1 << (width - 1)), 1 << (width - 1))
                for _ in range(200)]
        raws += [-(1 << (width - 1)), (1 << (width - 1)) - 1, -1, 0, 1]
    for raw in raws:
        x = sfixba(0, high, low)
        x._val = raw
        yield x


SFIXBA_FORMATS = [(4, -4), (1, -5), (5, 1), (0, -6), (-2, -7), (6, 0),
                  (9, -2), (2, 0), (1, 0), (3, -3), (4, -1), (7, 3),
                  (-1, -9), (20, -30), (70, -60)]


# -- uintba, sintba, bitarray --------------------------------------------

@pytest.mark.parametrize('value, b, o, x, d', [
    (uintba(10, 8), '00001010', '012', '0a', '10'),
    (sintba(-3, 8), '11111101', '775', 'fd', '-3'),
    (sintba(3, 8), '00000011', '003', '03', '3'),
    (uintba(5, 3), '101', '5', '5', '5'),
    (sintba(-1, 1), '1', '7', 'f', '-1'),
])
def test_vectors(value, b, o, x, d):
    assert (format(value, 'b'), format(value, 'o'), format(value, 'x'),
            format(value, 'd')) == (b, o, x, d)


def test_vectors_follow_vhdl():
    for width in range(1, 14):
        for v in range(-(1 << (width - 1)), 1 << (width - 1)):
            s = sintba(v, width)
            bits = format(v & ((1 << width) - 1), '0%db' % width)
            assert format(s, 'b') == bits
            assert format(s, 'o') == _vhdl_digits(bits, 3, bits[0])
            assert format(s, 'x') == _vhdl_digits(bits, 4, bits[0])
        for v in range(1 << width):
            u = uintba(v, width)
            r = bitarray(v, width)
            bits = format(v, '0%db' % width)
            for value in (u, r):
                assert format(value, 'b') == bits
                assert format(value, 'o') == _vhdl_digits(bits, 3, '0')
                assert format(value, 'x') == _vhdl_digits(bits, 4, '0')


def test_raw_bits_have_no_decimal_value():
    with pytest.raises(ValueError):
        format(bitarray(10, 8), 'd')
    with pytest.raises(ValueError):
        f"{bitarray(10, 8):d}"


# -- sfixba: b, o, x -------------------------------------------------------

@pytest.mark.parametrize('value, b, o, x', [
    (sfixba(-1.25, 4, -4), '1110.1100', '76.60', 'e.c'),
    (sfixba(1.25, 4, -4), '0001.0100', '01.20', '1.4'),
    (sfixba(6, 5, 1), '00110.0', '06.0', '06.0'),
    (sfixba(-0.25, 0, -6), '1.110000', '7.60', 'f.c0'),
])
def test_sfixba_bits(value, b, o, x):
    assert (format(value, 'b'), format(value, 'o'),
            format(value, 'x')) == (b, o, x)


@pytest.mark.parametrize('high, low', SFIXBA_FORMATS)
def test_sfixba_bits_follow_vhdl(high, low):
    for x in _sfixbas(high, low):
        assert format(x, 'b') == _vhdl_sfixed(x, 1), (high, low, x._val)
        assert format(x, 'o') == _vhdl_sfixed(x, 3), (high, low, x._val)
        assert format(x, 'x') == _vhdl_sfixed(x, 4), (high, low, x._val)


# -- sfixba: f -------------------------------------------------------------

@pytest.mark.parametrize('value, spec, text', [
    (sfixba(-1.25, 4, -4), 'f', '-1.2500'),
    (sfixba(1.25, 4, -4), 'f', '1.2500'),
    (sfixba(0.1, 1, -20), 'f', '0.10000038146972656250'),
    (sfixba(-3, 4, 0), 'f', '-3'),
    (sfixba(6, 5, 1), 'f', '6'),
    (sfixba(-1.25, 4, -4), '.1f', '-1.2'),
    (sfixba(-1.75, 4, -4), '.1f', '-1.8'),
    (sfixba(-1.25, 4, -4), '.0f', '-1'),
    (sfixba(2.5, 4, -4), '.0f', '2'),
    (sfixba(3.5, 4, -4), '.0f', '4'),
    (sfixba(-0.0625, 4, -4), '.1f', '-0.1'),
    (sfixba(-0.03125, 4, -5), '.1f', '-0.0'),
    (sfixba(1.25, 4, -4), '.6f', '1.250000'),
    (sfixba(6, 5, 1), '.2f', '6.00'),
    (sfixba(-1.25, 4, -4), '9f', '  -1.2500'),
    (sfixba(-1.25, 4, -4), '7.2f', '  -1.25'),
    (sfixba(-1.25, 4, -4), '3f', '-1.2500'),
])
def test_sfixba_f(value, spec, text):
    assert format(value, spec) == text


@pytest.mark.parametrize('high, low', SFIXBA_FORMATS)
def test_sfixba_f_is_exact(high, low):
    for x in _sfixbas(high, low):
        assert format(x, 'f') == _exact_f(x), (high, low, x._val)
        for p in (0, 1, 2, 3, 7, 12):
            assert format(x, '.%df' % p) == _exact_f(x, p), \
                (high, low, x._val, p)


@pytest.mark.parametrize('high, low', [f for f in SFIXBA_FORMATS
                                       if f[0] - f[1] <= 53])
def test_sfixba_f_matches_float(high, low):
    """Up to 53 bits a float holds the value: Python's float formatting,
    which rounds half to even, gives the same text."""
    for x in _sfixbas(high, low):
        for p in (0, 1, 2, 3, 5, 9):
            spec = '.%df' % p
            assert format(x, spec) == format(float(x), spec), \
                (high, low, x._val, spec)


@pytest.mark.parametrize('spec', ['d', 'e', 'g', '+f', '<9f', 'z'])
def test_sfixba_refused_formats(spec):
    with pytest.raises(ValueError):
        format(sfixba(-1.25, 4, -4), spec)
