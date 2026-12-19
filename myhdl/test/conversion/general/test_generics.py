"""Calls of one block with different parameters.

With toVHDL.use_generics the integer and ROM parameters of a sub-entity are
written as generics, so all the calls share one entity. Without it, calls
with equal parameters still share one entity (the VHDL is the same).
"""
import re

import pytest

from myhdl import Signal, intbv, always, instance, delay, \
    StopSimulation, conversion, toVHDL
from myhdl.conversion._verify import _simulators

ROM_A = (1, 5, 9, 13)
ROM_B = (2, 4, 8, 16)


def scaled(dout, din, clk, gain, offset, table):

    @always(clk.posedge)
    def logic():
        dout.next = din * gain + offset + table[int(din[2:0])]

    return logic


def generics_bench():
    clk = Signal(bool(0))
    din = Signal(intbv(0)[4:])
    d1 = Signal(intbv(0)[10:])
    d2 = Signal(intbv(0)[10:])
    d3 = Signal(intbv(0)[10:])

    u1 = scaled(d1, din, clk, 2, 1, ROM_A)
    u2 = scaled(d2, din, clk, 3, 0, ROM_B)
    u3 = scaled(d3, din, clk, 2, 1, ROM_A)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(16):
            din.next = i
            yield clk.negedge
            yield clk.negedge
            print(int(d1), int(d2), int(d3))
        raise StopSimulation()

    return u1, u2, u3, clkgen, stimulus


def _entities(name):
    with open(name + ".vhd") as f:
        return re.findall(r'(?m)^entity (\w+) is', f.read())


def _check(use_generics, expected):
    if _simulators[conversion.verify.simulator].hdl != "VHDL":
        pytest.skip("VHDL feature (and toVerilog cannot convert a ROM "
                    "argument named 'table')")
    old = toVHDL.use_generics
    try:
        toVHDL.use_generics = use_generics
        assert conversion.verify(generics_bench) == 0
    finally:
        toVHDL.use_generics = old
    entities = [e for e in _entities("generics_bench")
                if e.startswith("scaled")]
    assert len(entities) == expected, entities


def test_generics():
    _check(True, 1)


def test_no_generics_merges_equal_calls():
    _check(False, 2)


@pytest.mark.parametrize("use_generics, entities", [(True, 1), (False, 2)])
def test_instance_entity_lists_merged_calls(tmp_path, monkeypatch,
                                            use_generics, entities):
    """Every call is in toVHDL.instance_entity, also the calls that share
    the entity of an earlier call."""
    monkeypatch.chdir(tmp_path)
    old = toVHDL.use_generics
    try:
        toVHDL.use_generics = use_generics
        toVHDL(generics_bench)
    finally:
        toVHDL.use_generics = old
    scaled_calls = {instance: entity
                    for instance, entity in toVHDL.instance_entity.items()
                    if entity.startswith("scaled")}
    assert len(scaled_calls) == 3, toVHDL.instance_entity
    assert len(set(scaled_calls.values())) == entities, scaled_calls
