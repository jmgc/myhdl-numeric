"""Conversion reads constants as ast.Constant: Python 3.14 no longer has
ast.Str, ast.Num and ast.NameConstant, nor the .s and .n attributes, and
Python 3.12 and 3.13 warn when they are used."""

import warnings

from myhdl import (block, instance, always_comb, delay, Signal, uintba,
                   intbv, concat)
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

import pytest

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def constants(a, b, c, d):
    """Official docstring."""

    @always_comb
    def logic():
        """Docstring of the process."""
        b.next = concat('1010', a[4:])
        c.next = int(3) + a
        "A docstring in an unofficial place."
        if a == ord('a'):
            d.next = True
        elif a == -1 + 2:
            d.next = True
        else:
            d.next = False

    return logic


@block
def bench_constants():
    a = Signal(intbv(0)[8:])
    b = Signal(intbv(0)[8:])
    c = Signal(intbv(0)[9:])
    d = Signal(bool(0))
    dut = constants(a, b, c, d)

    @instance
    def check():
        for v in range(3):
            a.next = v * 97
            yield delay(10)
            print("%d %d %d" % (b, c, d))
            print(int(d), ord('A'))

    return dut, check


def _astDeprecations(record):
    return [str(w.message) for w in record
            if issubclass(w.category, DeprecationWarning) and
            'Python 3.14' in str(w.message)]


@pytest.mark.parametrize('hdl', ['VHDL', 'Verilog'])
def test_no_ast_deprecation_warnings(hdl, tmp_path):
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter('always')
        bench_constants().convert(hdl=hdl, path=str(tmp_path))
        a = Signal(uintba(0, 8))
        b = Signal(uintba(0, 8))
        c = Signal(uintba(0, 9))
        d = Signal(bool(0))
        constants(a, b, c, d).convert(hdl=hdl, path=str(tmp_path))
    assert _astDeprecations(record) == []
