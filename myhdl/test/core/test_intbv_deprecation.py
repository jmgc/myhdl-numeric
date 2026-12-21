"""intbv and modbv warn on construction (PendingDeprecationWarning), and the
library's own intbv creation never warns."""
import warnings
from copy import copy, deepcopy

import pytest

from myhdl import intbv, modbv


def _deprecations(rec):
    return [w for w in rec if issubclass(w.category, PendingDeprecationWarning)]


def test_intbv_warns():
    with pytest.warns(PendingDeprecationWarning,
                      match=r"^intbv is deprecated: use uintba \(unsigned\) "
                            r"or sintba \(signed\)$"):
        intbv(0, min=-8, max=8)


def test_modbv_warns():
    with pytest.warns(PendingDeprecationWarning,
                      match=r"^modbv is deprecated: use uintba or sintba, "
                            r"which wrap$"):
        modbv(0)[8:]


def test_subclass_warns_with_its_name():
    class mybv(intbv):
        pass
    with pytest.warns(PendingDeprecationWarning, match=r"^mybv is deprecated"):
        mybv(3)


def test_warning_points_at_caller():
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter('always')
        intbv(1)
    assert _deprecations(rec)[0].filename == __file__


def test_slice_idiom_warns_once():
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter('always')
        intbv(0)[8:]
    assert len(_deprecations(rec)) == 1
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter('always')
        modbv(0)[8:]
    assert len(_deprecations(rec)) == 1


def test_internal_ops_do_not_warn():
    a = intbv(5)[8:]
    b = intbv(3, min=-8, max=8)
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter('always')
        a[4:], a[3], a + 1, 1 + a, a - 1, a * 2, a // 2, a % 3
        a & 1, 1 | a, a ^ 1, a << 1, a >> 1, ~a, -b, abs(b)
        copy(a), deepcopy(a)
        a += 1
        a[2:0] = 1
        intbv._internal(7)
    assert _deprecations(rec) == []


def test_modbv_ops_do_not_warn():
    m = modbv(250)[8:]
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter('always')
        m += 10
        m -= 3
        m <<= 1
        n = m[4:]
        deepcopy(m)
    assert _deprecations(rec) == []
    assert int(m) == 2 and type(m) is modbv and m.max == 256
    assert type(n) is modbv and int(n) == 2


def test_internal_preserves_state():
    x = intbv._internal(5, min=0, max=16)
    assert type(x) is intbv and int(x) == 5
    assert x.min == 0 and x.max == 16 and len(x) == 4
    assert type(modbv._internal(0, _nrbits=8)) is modbv


# Simulation and conversion of intbv designs stay silent: only the user's own
# intbv(...) and modbv(...) calls warn, and those happen outside the
# recorded region below.

from myhdl import (block, always, always_comb, instance, delay, Signal,
                   StopSimulation)


@block
def _counter(clk, q, low):
    @always(clk.posedge)
    def count():
        q.next = q + 1

    @always_comb
    def lowbits():
        low.next = q[2:0]

    return count, lowbits


@block
def _counter_bench(clk, q, low, ncycles):
    dut = _counter(clk, q, low)

    @instance
    def clock():
        for _ in range(ncycles):
            yield delay(5)
            clk.next = 1
            yield delay(5)
            clk.next = 0
        raise StopSimulation()

    return dut, clock


def test_simulation_does_not_warn():
    clk = Signal(bool(0))
    q = Signal(modbv(0)[4:])
    low = Signal(intbv(0)[2:])
    tb = _counter_bench(clk, q, low, 40)
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter('always')
        tb.run_sim(quiet=1)
    assert _deprecations(rec) == []
    assert int(q) == 40 % 16 and int(low) == (40 % 16) & 3


@block
def _accumulate(clk, d, q):
    @instance
    def acc():
        v = intbv(0)[4:]
        while True:
            yield clk.posedge
            v[:] = (v + d) % 16
            q.next = v

    return acc


def test_conversion_does_not_warn(tmp_path):
    clk = Signal(bool(0))
    q = Signal(modbv(0)[4:])
    low = Signal(intbv(0)[2:])
    d = Signal(intbv(0)[4:])
    acc_q = Signal(intbv(0)[4:])
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter('always')
        for hdl in ('VHDL', 'Verilog'):
            _counter(clk, q, low).convert(hdl=hdl, path=str(tmp_path))
            _accumulate(clk, d, acc_q).convert(hdl=hdl, path=str(tmp_path))
    assert _deprecations(rec) == []
    assert (tmp_path / '_counter.vhd').exists()
    assert (tmp_path / '_accumulate.v').exists()


class _Tagged(intbv):
    def __init__(self, val=0, min=None, max=None, tag='t'):
        intbv.__init__(self, val, min=min, max=max)
        self.tag = tag


@pytest.mark.filterwarnings("ignore::PendingDeprecationWarning")
def test_subclass_attributes_survive_copy():
    a = _Tagged(3, min=0, max=16, tag='q')
    for c in (copy(a), deepcopy(a)):
        assert type(c) is _Tagged
        assert c.tag == 'q'
        assert (c, c.min, c.max) == (3, 0, 16)
    s = Signal(a)
    s.next = 5
    assert s.next.tag == 'q'
