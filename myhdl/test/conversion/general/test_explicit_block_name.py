"""A sub-block kept in a local and renamed with ``.name`` is still a
returned instance (upstream test_toplevel_interfaces does this)."""
import pytest

from myhdl import Signal, block, always_comb, ExtractHierarchyError
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def en_inv(a, b):
    @always_comb
    def comb():
        b.next = not a

    return comb


@block
def en_top(a, b):
    m = Signal(bool(0))
    first = en_inv(a, m)
    first.name = 'Inv_First'
    second = en_inv(m, b)
    second.name = 'Inv_Second'
    return first, second


@block
def en_forgotten(a, b):
    first = en_inv(a, b)
    first.name = 'Inv_First'
    unused = en_inv(b, a)  # noqa: F841 -- created, not returned
    unused.name = 'Inv_Unused'
    return first


def test_explicit_name_returned_analyze():
    a, b = Signal(bool(0)), Signal(bool(0))
    assert en_top(a, b).analyze_convert() == 0


def test_explicit_name_not_returned():
    a, b = Signal(bool(0)), Signal(bool(0))
    with pytest.raises(ExtractHierarchyError, match='unused'):
        en_forgotten(a, b).analyze_convert()
