""" .signed() and .unsigned() return raw bits (a bitarray) with the bits a
constructor needs to read the right number: a leading 0 whenever the value
must come out non-negative.

  source     .signed()         .unsigned()
  raw bits   the same bits     '0' + bits
  uintba     '0' + bits        '0' + bits
  sintba     the same bits     '0' + bits

Constructors read raw bits by their own signedness (uintba unsigned,
sintba and sfixba two's complement), then extend them to the width they
are given. A sintba of a uintba keeps its value; a uintba of a sintba
reads its bits as unsigned.
"""
import pytest

from myhdl import Signal, bitarray, intbv, sfixba, sintba, uintba, \
    to_signed, to_unsigned

WIDTH = 4


def _signed(raw):
    return raw - (1 << WIDTH) if raw >> (WIDTH - 1) else raw


def _sources():
    for raw in range(1 << WIDTH):
        yield 'bits', bitarray(raw, WIDTH, 0), raw
        yield 'uintba', uintba(raw, WIDTH), raw
        yield 'sintba', sintba(_signed(raw), WIDTH), raw


SOURCES = list(_sources())
IDS = [f'{name}{raw}' for name, _, raw in SOURCES]


def _leading_zero(name, method):
    return method == 'unsigned' or name == 'uintba'


@pytest.mark.parametrize('method', ['signed', 'unsigned'])
@pytest.mark.parametrize('name, x, raw', SOURCES, ids=IDS)
def test_method_returns_raw_bits(name, x, raw, method):
    result = getattr(x, method)()
    assert type(result) is bitarray
    width = WIDTH + 1 if _leading_zero(name, method) else WIDTH
    assert (result.high, result.low) == (width, 0)
    assert int(result) == raw


def _value(name, method, raw):
    """ The number the method's bits stand for. """
    if _leading_zero(name, method):
        return raw
    return _signed(raw)


@pytest.mark.parametrize('ctor', [uintba, sintba, sfixba],
                         ids=lambda c: c.__name__)
@pytest.mark.parametrize('method', ['signed', 'unsigned'])
@pytest.mark.parametrize('name, x, raw', SOURCES, ids=IDS)
def test_method_then_constructor(name, x, raw, method, ctor):
    bits = getattr(x, method)()
    result = ctor(bits)
    value = _value(name, method, raw)
    if ctor is uintba:
        value %= 1 << WIDTH
    got = float(result) if ctor is sfixba else int(result)
    assert got == value
    # no bit more than the method gave
    assert len(result) == len(bits)


@pytest.mark.parametrize('raw', range(1 << WIDTH))
def test_sintba_keeps_uintba_value(raw):
    result = sintba(uintba(raw, WIDTH))
    assert int(result) == raw
    assert len(result) == WIDTH + 1


def test_sintba_of_uintba_given_width_wraps():
    assert int(sintba(uintba(12, 4), 4)) == -4
    assert int(sintba(uintba(12, 4), 5)) == 12


@pytest.mark.parametrize('raw', range(1 << WIDTH))
def test_uintba_reads_sintba_bits(raw):
    s = sintba(_signed(raw), WIDTH)
    assert repr(uintba(s)) == repr(uintba(raw, WIDTH))
    # a wider uintba adds zeros
    assert int(uintba(s, WIDTH + 2)) == raw


@pytest.mark.parametrize('raw', range(1 << WIDTH))
def test_raw_bits_given_width_extend_by_target(raw):
    bits = bitarray(raw, WIDTH, 0)
    assert int(sintba(bits, WIDTH + 2)) == _signed(raw)
    assert int(uintba(bits, WIDTH + 2)) == raw


def _assign(sig, val):
    sig.next = val
    sig._update()
    return int(sig.val)


@pytest.mark.parametrize('raw', range(1 << WIDTH))
def test_signal_reads_raw_bits_by_target(raw):
    bits = bitarray(raw, WIDTH, 0)
    assert _assign(Signal(sintba(0, WIDTH + 2)), bits) == _signed(raw)
    assert _assign(Signal(uintba(0, WIDTH + 2)), bits) == raw
    assert _assign(Signal(intbv(0, min=-32, max=32)), bits) == _signed(raw)
    assert _assign(Signal(intbv(0)[WIDTH + 2:]), bits) == raw


def test_sfixba_methods_unchanged():
    f = sfixba(-1.5, 4, -2)
    assert repr(f.signed()) == repr(f)
    assert float(f.unsigned()) == 1.5


# to_signed() and to_unsigned(): the number directly, functions not methods
@pytest.mark.parametrize('name, x, raw', SOURCES, ids=IDS)
def test_to_signed(name, x, raw):
    result = to_signed(x)
    assert type(result) is sintba
    assert repr(result) == repr(sintba(x.signed()))
    assert int(result) == _value(name, 'signed', raw)


@pytest.mark.parametrize('name, x, raw', SOURCES, ids=IDS)
def test_to_unsigned(name, x, raw):
    result = to_unsigned(x)
    assert type(result) is uintba
    # the bits read as unsigned, in the same width
    assert repr(result) == repr(uintba(raw, WIDTH))


def test_to_functions_are_not_methods():
    assert not hasattr(bitarray, 'to_signed')
    assert not hasattr(bitarray, 'to_unsigned')


@pytest.mark.parametrize('value', [-2.25, -1.5, 0.0, 1.75])
def test_to_signed_sfixba_copy(value):
    f = sfixba(value, 4, -2)
    assert repr(to_signed(f)) == repr(f)


@pytest.mark.parametrize('value', [-2.25, -1.5, 0.0, 1.75])
def test_to_unsigned_sfixba_abs(value):
    f = sfixba(value, 4, -2)
    result = to_unsigned(f)
    assert type(result) is sfixba
    assert repr(result) == repr(f.unsigned())
    assert float(result) == abs(value)
    assert (result.high, result.low) == (5, -2)


def test_to_functions_read_signals():
    s = Signal(sintba(-4, WIDTH))
    assert repr(to_signed(s)) == repr(sintba(-4, WIDTH))
    assert repr(to_unsigned(s)) == repr(uintba(12, WIDTH))


@pytest.mark.parametrize('fn', [to_signed, to_unsigned])
def test_to_functions_reject_others(fn):
    with pytest.raises(TypeError):
        fn(3)
