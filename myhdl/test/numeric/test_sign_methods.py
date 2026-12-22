""" .signed() and .unsigned() give a value the bits it needs, so that a
constructor afterwards reads the right number:

* raw bits: .signed() reads them as two's complement, .unsigned() as an
  unsigned number;
* uintba: both keep the value (.signed() adds the sign bit);
* sintba: .signed() keeps the value, .unsigned() reads its bits as an
  unsigned number.

sintba and sfixba keep the value of what they are given; uintba wraps a
negative value to its width.
"""
import pytest

from myhdl import bitarray, sfixba, sintba, uintba

WIDTH = 4


def _sources():
    for raw in range(1 << WIDTH):
        signed = raw - (1 << WIDTH) if raw >> (WIDTH - 1) else raw
        bits = bitarray(raw, WIDTH, 0)
        yield 'bits', bits, {'signed': signed, 'unsigned': raw}
        yield 'uintba', uintba(raw, WIDTH), {'signed': raw, 'unsigned': raw}
        yield 'sintba', sintba(signed, WIDTH), {'signed': signed,
                                                 'unsigned': raw}


CASES = [(name, x, method, read[method])
         for name, x, read in _sources()
         for method in ('signed', 'unsigned')]


def _expected(ctor, value):
    if ctor is uintba:
        return value % (1 << WIDTH)
    return value


@pytest.mark.parametrize('ctor', [uintba, sintba, sfixba],
                         ids=lambda c: c.__name__)
@pytest.mark.parametrize('name, x, method, value', CASES,
                         ids=[f'{n}{x._val}.{m}' for n, x, m, _ in CASES])
def test_method_then_constructor(ctor, name, x, method, value):
    result = ctor(getattr(x, method)())
    got = float(result) if ctor is sfixba else int(result)
    assert got == _expected(ctor, value)


@pytest.mark.parametrize('raw', range(1 << WIDTH))
def test_sintba_keeps_uintba_value(raw):
    result = sintba(uintba(raw, WIDTH))
    assert int(result) == raw
    # one more bit for the sign
    assert len(result) == WIDTH + 1


def test_sintba_given_width_wraps_uintba_value():
    assert int(sintba(uintba(12, 4), 4)) == -4
    assert int(sintba(uintba(12, 4), 5)) == 12


@pytest.mark.parametrize('v', range(-8, 8))
def test_sintba_unsigned_reads_bits(v):
    result = sintba(v, WIDTH).unsigned()
    assert isinstance(result, uintba)
    assert len(result) == WIDTH
    assert int(result) == v % 16


def test_sintba_of_sintba_unchanged():
    assert int(sintba(sintba(-4, 4))) == -4
    assert len(sintba(sintba(-4, 4))) == 4
