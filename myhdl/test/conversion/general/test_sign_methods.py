""" .signed()/.unsigned() followed by a constructor give the same value in
simulation, VHDL and Verilog (see test/numeric/test_sign_methods.py). """
import pytest

from myhdl import (Signal, always_comb, bitarray, block, delay, instance,
                   sfixba, sintba, uintba, to_signed, to_unsigned)
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')

WIDTH = 4


def _source(kind):
    return {'bits': Signal(bitarray(0, WIDTH, 0)),
            'uintba': Signal(uintba(0, WIDTH)),
            'sintba': Signal(sintba(0, WIDTH))}[kind]


def _output(ctor):
    return {uintba: Signal(uintba(0, WIDTH + 2)),
            sintba: Signal(sintba(0, WIDTH + 2)),
            sfixba: Signal(sfixba(0, WIDTH + 2, 0))}[ctor]


def _expected(kind, method, ctor, raw):
    signed = raw - (1 << WIDTH) if raw >> (WIDTH - 1) else raw
    if kind == 'uintba':
        value = raw
    elif method == 'signed':
        value = signed
    else:
        value = raw
    return value % (1 << WIDTH) if ctor is uintba else value


# one design per method and constructor: the generator source is the code
@block
def u_signed(x, o):
    @always_comb
    def logic():
        o.next = uintba(x.signed())
    return logic


@block
def u_unsigned(x, o):
    @always_comb
    def logic():
        o.next = uintba(x.unsigned())
    return logic


@block
def s_signed(x, o):
    @always_comb
    def logic():
        o.next = sintba(x.signed())
    return logic


@block
def s_unsigned(x, o):
    @always_comb
    def logic():
        o.next = sintba(x.unsigned())
    return logic


@block
def f_signed(x, o):
    @always_comb
    def logic():
        o.next = sfixba(x.signed())
    return logic


@block
def f_unsigned(x, o):
    @always_comb
    def logic():
        o.next = sfixba(x.unsigned())
    return logic


DESIGNS = {(uintba, 'signed'): u_signed, (uintba, 'unsigned'): u_unsigned,
           (sintba, 'signed'): s_signed, (sintba, 'unsigned'): s_unsigned,
           (sfixba, 'signed'): f_signed, (sfixba, 'unsigned'): f_unsigned}


@block
def bench_sign_method(kind, method, ctor):
    x = _source(kind)
    o = _output(ctor)
    dut = DESIGNS[ctor, method](x, o)
    n = 1 << WIDTH
    # stimulus and expected values as tuples: the bench converts too
    stim = tuple(r - n if r >> (WIDTH - 1) else r for r in range(n)) \
        if kind == 'sintba' else tuple(range(n))
    expected = tuple(_expected(kind, method, ctor, r) for r in range(n))

    if kind == 'bits':
        @instance
        def check():
            for i in range(n):
                x.next = uintba(stim[i], WIDTH)
                yield delay(10)
                print(int(o))
                assert int(o) == expected[i]
    else:
        @instance
        def check():
            for i in range(n):
                x.next = stim[i]
                yield delay(10)
                print(int(o))
                assert int(o) == expected[i]

    return dut, check


@pytest.mark.parametrize('ctor', [uintba, sintba, sfixba],
                         ids=lambda c: c.__name__)
@pytest.mark.parametrize('method', ['signed', 'unsigned'])
@pytest.mark.parametrize('kind', ['bits', 'uintba', 'sintba'])
def test_sign_method_verify(kind, method, ctor):
    assert bench_sign_method(kind, method, ctor).verify_convert() == 0


@block
def assign_signed_to_unsigned(x, o):
    @always_comb
    def logic():
        o.next = x
    return logic


@block
def bench_assign_signed_to_unsigned():
    """ A sintba assigned to a wider uintba: its bits read as unsigned,
    then zero-extended, as in simulation. """
    x = Signal(sintba(0, WIDTH))
    o = Signal(uintba(0, WIDTH + 2))
    dut = assign_signed_to_unsigned(x, o)
    n = 1 << WIDTH
    stim = tuple(r - n if r >> (WIDTH - 1) else r for r in range(n))

    @instance
    def check():
        for i in range(n):
            x.next = stim[i]
            yield delay(10)
            print(int(o))
            assert int(o) == i

    return dut, check


def test_assign_signed_to_unsigned_verify():
    assert bench_assign_signed_to_unsigned().verify_convert() == 0


@block
def variable_form(u, s, o1, o2, o3):
    """ The method result kept in a variable before the constructor. """
    @always_comb
    def logic():
        a = u.signed()
        b = s.unsigned()
        c = s.signed()
        o1.next = sintba(a)
        o2.next = sintba(b)
        o3.next = sfixba(c)
    return logic


@block
def bench_variable_form():
    u = Signal(uintba(0, WIDTH))
    s = Signal(sintba(0, WIDTH))
    o1, o2 = Signal(sintba(0, WIDTH + 2)), Signal(sintba(0, WIDTH + 2))
    o3 = Signal(sfixba(0, WIDTH + 2, 0))
    dut = variable_form(u, s, o1, o2, o3)
    n = 1 << WIDTH
    stim = tuple(r - n if r >> (WIDTH - 1) else r for r in range(n))

    @instance
    def check():
        for i in range(n):
            u.next = i
            s.next = stim[i]
            yield delay(10)
            print(int(o1), int(o2), int(o3))
            assert int(o1) == i
            assert int(o2) == i
            assert int(o3) == stim[i]

    return dut, check


def test_variable_form_verify():
    assert bench_variable_form().verify_convert() == 0


@block
def assign_signed(x, o):
    @always_comb
    def logic():
        o.next = x.signed()
    return logic


@block
def assign_unsigned(x, o):
    @always_comb
    def logic():
        o.next = x.unsigned()
    return logic


@block
def bench_assign_method(kind, method, target):
    """ The raw bits of .signed()/.unsigned() assigned to a signal: the
    signal reads them as its own type does. """
    x = _source(kind)
    o = Signal(target(0, WIDTH + 2))
    design = assign_signed if method == 'signed' else assign_unsigned
    dut = design(x, o)
    n = 1 << WIDTH
    stim = tuple(r - n if r >> (WIDTH - 1) else r for r in range(n)) \
        if kind == 'sintba' else tuple(range(n))
    leading_zero = method == 'unsigned' or kind == 'uintba'
    expected = tuple(r if leading_zero or target is uintba or
                     not r >> (WIDTH - 1) else r - n for r in range(n))

    if kind == 'bits':
        @instance
        def check():
            for i in range(n):
                x.next = uintba(stim[i], WIDTH)
                yield delay(10)
                print(int(o))
                assert int(o) == expected[i]
    else:
        @instance
        def check():
            for i in range(n):
                x.next = stim[i]
                yield delay(10)
                print(int(o))
                assert int(o) == expected[i]

    return dut, check


@pytest.mark.parametrize('target', [uintba, sintba],
                         ids=lambda c: c.__name__)
@pytest.mark.parametrize('method', ['signed', 'unsigned'])
@pytest.mark.parametrize('kind', ['bits', 'uintba', 'sintba'])
def test_assign_method_verify(kind, method, target):
    assert bench_assign_method(kind, method, target).verify_convert() == 0


@block
def to_methods(x, s, u, neg):
    @always_comb
    def logic():
        s.next = to_signed(x)
        u.next = to_unsigned(x)
        neg.next = to_signed(x) < 0
    return logic


@block
def bench_to_methods(kind):
    """ to_signed() and to_unsigned(): the number directly, as a sintba
    (a uintba keeps its value) or as the bits read unsigned. """
    x = _source(kind)
    s = Signal(sintba(0, WIDTH + 2))
    u = Signal(uintba(0, WIDTH + 2))
    neg = Signal(bool(0))
    dut = to_methods(x, s, u, neg)
    n = 1 << WIDTH
    stim = tuple(r - n if r >> (WIDTH - 1) else r for r in range(n)) \
        if kind == 'sintba' else tuple(range(n))
    signed_val = tuple(r if kind == 'uintba' or not r >> (WIDTH - 1)
                       else r - n for r in range(n))

    if kind == 'bits':
        stim = tuple(uintba(v, WIDTH) for v in stim)

    @instance
    def check():
        for i in range(n):
            x.next = stim[i]
            yield delay(10)
            print(int(s), int(u), int(neg))
            assert int(s) == signed_val[i]
            assert int(u) == i
            assert bool(neg) == (signed_val[i] < 0)

    return dut, check


@pytest.mark.parametrize('kind', ['bits', 'uintba', 'sintba'])
def test_to_methods_verify(kind):
    assert bench_to_methods(kind).verify_convert() == 0


@block
def to_functions_sfixba(x, s, u):
    @always_comb
    def logic():
        s.next = to_signed(x)
        u.next = to_unsigned(x)
    return logic


@block
def bench_to_functions_sfixba():
    """ An sfixba: to_signed() keeps it, and to_unsigned() is its absolute
    value (there is no unsigned fixed-point type). """
    x = Signal(sfixba(0, 4, -2))
    s = Signal(sfixba(0, 6, -2))
    u = Signal(sfixba(0, 6, -2))
    dut = to_functions_sfixba(x, s, u)
    stim = tuple(sfixba((r - 32) / 4, 4, -2) for r in range(64))
    expected = tuple(sfixba(abs(r - 32) / 4, 6, -2) for r in range(64))

    @instance
    def check():
        for i in range(64):
            x.next = stim[i]
            yield delay(10)
            print(s, u)
            assert s == stim[i]
            assert u == expected[i]

    return dut, check


def test_to_functions_sfixba_verify():
    assert bench_to_functions_sfixba().verify_convert() == 0
