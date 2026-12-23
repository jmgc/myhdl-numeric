"""Names that are legal in Python but clash in VHDL convert to code that
the HDL simulator accepts: VHDL is case-insensitive, has reserved words,
and gives entities, instances and package functions one name space."""

from myhdl import (block, instance, always_comb, delay, Signal, uintba,
                   intbv)
from myhdl.conversion import verify
from myhdl.conversion._toVHDL import ToVHDLError
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

import pytest

pytestmark = pytest.mark.usefixtures('restore_converters')

WIDTH_C = 3


@block
def inc(i, o, step):
    @always_comb
    def logic():
        o.next = i + step
    return logic


@block
def bench_entity_names_and_signals():
    # entities inc_1, inc_2... next to a signal inc_1
    i = Signal(uintba(1, 8))
    inc_1 = Signal(uintba(0, 8))
    o2 = Signal(uintba(0, 8))
    o3 = Signal(uintba(0, 8))
    u1 = inc(i, inc_1, 1)
    u2 = inc(i, o2, 2)
    u3 = inc(i, o3, 3)

    @instance
    def check():
        yield delay(1)
        print(inc_1, o2, o3)
    return u1, u2, u3, check


def test_entity_names_and_signals():
    assert verify(bench_entity_names_and_signals()) == 0


@block
def swap(i, o):
    @always_comb
    def logic():
        o.next = i
    return logic


@block
def bench_block_named_like_a_function():
    i = Signal(uintba(5, 4))
    o = Signal(uintba(0, 4))
    s = Signal(uintba(0, 4))
    t = swap(i, o)

    @instance
    def check():
        yield delay(1)
        s.next = o.swap()
        yield delay(1)
        print(o, s)
    return t, check


def test_block_named_like_a_function():
    assert verify(bench_block_named_like_a_function()) == 0


@block
def bench_instance_label_and_signal():
    i = Signal(uintba(5, 4))
    o = Signal(uintba(0, 4))
    u_t = Signal(uintba(7, 4))
    t = inc(i, o, 1)

    @instance
    def check():
        yield delay(1)
        print(o, u_t)
    return t, check


def test_instance_label_and_signal():
    assert verify(bench_instance_label_and_signal()) == 0


@block
def bench_names_that_differ_in_case():
    a = Signal(uintba(1, 4))
    A = Signal(uintba(2, 4))
    width_c = Signal(intbv(5)[4:])

    @instance
    def check():
        yield delay(1)
        print(a, A, width_c, WIDTH_C)
    return check


def test_names_that_differ_in_case():
    assert verify(bench_names_that_differ_in_case()) == 0


@block
def reserved_ports(buffer, out):
    @always_comb
    def logic():
        out.next = buffer + 1
    return logic


@block
def bench_reserved_port_names():
    i = Signal(uintba(5, 4))
    o = Signal(uintba(0, 4))
    r = reserved_ports(i, o)

    @instance
    def check():
        yield delay(1)
        print(o)
    return r, check


def test_reserved_port_names(tmp_path):
    # VHDL refuses them, as it refuses reserved words as signal names;
    # Verilog takes them
    with pytest.raises(ToVHDLError, match="Reserved word.*buffer"):
        bench_reserved_port_names().convert(hdl='VHDL', path=str(tmp_path))
    bench_reserved_port_names().convert(hdl='Verilog', path=str(tmp_path))
