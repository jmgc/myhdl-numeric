""" @block(skipname=True): the block is flattened into its parent (no entity, no scope). """
import os
import re

from myhdl import (block, always, always_comb, instance, delay, Signal, intbv,
                   StopSimulation, toVHDL, traceSignals)
from myhdl.conversion import verify


@block
def sk_inner(clk, a, b):
    @always(clk.posedge)
    def seq():
        b.next = a
    return seq


@block(skipname=True)
def sk_wrap(clk, a, b):
    t = Signal(intbv(0)[8:])
    u_inner = sk_inner(clk, a, t)

    @always_comb
    def comb_wrap():
        b.next = (t + 1) % 256
    return u_inner, comb_wrap


@block(skipname=True)
def sk_wrap2(clk, a, b):
    w = Signal(intbv(0)[8:])
    u_wrap = sk_wrap(clk, a, w)

    @always_comb
    def comb_wrap2():
        b.next = (w + 2) % 256
    return u_wrap, comb_wrap2


@block
def sk_top(clk, a, b):
    dut = sk_wrap(clk, a, b)
    return dut


@block
def sk_bench(levels):
    clk = Signal(bool(0))
    a = Signal(intbv(0)[8:])
    b = Signal(intbv(0)[8:])
    if levels == 1:
        dut = sk_wrap(clk, a, b)
    else:
        dut = sk_wrap2(clk, a, b)
    offset = 1 if levels == 1 else 3

    @instance
    def stim():
        for i in range(5):
            a.next = 3 * i
            yield delay(10)
            clk.next = 1
            yield delay(10)
            clk.next = 0
            print("a %d b %d" % (a, b))
            assert b == 3 * i + offset
        raise StopSimulation
    return dut, stim


def _entities(filename):
    with open(filename) as f:
        return re.findall(r"^entity\s+(\w+)\s+is", f.read(), re.MULTILINE | re.IGNORECASE)


def test_skipname_no_entity():
    clk = Signal(bool(0))
    a = Signal(intbv(0)[8:])
    b = Signal(intbv(0)[8:])
    toVHDL(sk_top(clk, a, b))
    entities = _entities("sk_top.vhd")
    assert "sk_top" in entities
    assert not any("wrap" in e for e in entities)


def test_skipname_two_levels():
    toVHDL(sk_bench(2))
    entities = _entities("sk_bench.vhd")
    assert not any("wrap" in e for e in entities)
    with open("sk_bench.vhd") as f:
        text = f.read()
    bench = text[text.index("entity sk_bench"):]
    # the generators of both skipped levels are converted in the bench, and
    # an internal signal keeps the name of the outermost skipped level
    assert "w <= ((t + 1) mod (2**8));" in bench
    assert "b <= ((w + 2) mod (2**8));" in bench
    assert verify(sk_bench(2)) == 0


import pytest  # noqa: E402


@pytest.mark.parametrize("levels", [1, 2])
def test_skipname_vcd(tmp_path, monkeypatch, levels):
    monkeypatch.setattr(traceSignals, "directory", None)
    monkeypatch.setattr(traceSignals, "name", None)
    monkeypatch.chdir(tmp_path)
    t = sk_bench(levels)
    t.config_sim(trace=True)
    t.run_sim()
    t.quit_sim()
    with open(os.path.join(tmp_path, "sk_bench.vcd")) as f:
        scopes = [line.split()[2] for line in f if line.startswith("$scope")]
    assert sorted(scopes) == ["sk_bench", "u_inner"]


class _SkObj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


@block(skipname=True)
def sk_attr_inner(o):

    @always_comb
    def comb_inner():
        o.y.next = o.x + o.k

    return comb_inner


@block
def sk_attr_top(a, b):
    # parent and skipped block both call their object 'o'; only the inner
    # one has attribute 'k'
    m = Signal(intbv(0)[8:])
    o = _SkObj(x=a, y=m)
    u_inner = sk_attr_inner(_SkObj(x=m, y=b, k=Signal(intbv(2)[8:])))

    @always_comb
    def comb_top():
        o.y.next = o.x

    return u_inner, comb_top


def test_skipname_own_names():
    a = Signal(intbv(0)[8:])
    b = Signal(intbv(0)[8:])
    toVHDL(sk_attr_top(a, b))
    with open("sk_attr_top.vhd") as f:
        text = f.read()
    assert "entity sk_attr_top is" in text
    assert "b <= (m + o_k);" in text
    assert "m <= a;" in text


@block
def sk_forgotten(clk, a, b, c):
    # u_lost is created but not returned: an error, as for a normal block
    u_lost = sk_wrap(clk, a, b)
    u_kept = sk_wrap(clk, a, c)
    return u_kept


def test_skipname_not_returned():
    import pytest
    from myhdl import ExtractHierarchyError
    clk = Signal(bool(0))
    a, b, c = [Signal(intbv(0)[8:]) for _ in range(3)]
    with pytest.raises(ExtractHierarchyError, match="u_lost"):
        toVHDL(sk_forgotten(clk, a, b, c))
