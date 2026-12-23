#  This file is part of the myhdl library, a Python package for using
#  Python as a Hardware Description Language.
#
#  Copyright (C) 2003-2008 Jan Decaluwe
#
#  The myhdl library is free software; you can redistribute it and/or
#  modify it under the terms of the GNU Lesser General Public License as
#  published by the Free Software Foundation; either version 2.1 of the
#  License, or (at your option) any later version.
#
#  This library is distributed in the hope that it will be useful, but
#  WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
#  Lesser General Public License for more details.

#  You should have received a copy of the GNU Lesser General Public
#  License along with this library; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA 02111-1307 USA

""" Run the unit tests for traceSignals """


import os
import random

import pytest

from myhdl import Signal, Simulation, _simulator, delay, instance, intbv
from myhdl._traceSignals import TraceSignalsError, _error, traceSignals
from myhdl._simulator import _simulator
from myhdl.test.helpers import raises_kind
from myhdl.test.conftest import bug

random.seed(1)  # random, but deterministic
path = os.path


QUIET = 1


def gen(clk):
    @instance
    def logic():
        while 1:
            yield delay(10)
            clk.next = not clk
    return logic


def fun():
    clk = Signal(bool(0))
    inst = gen(clk)
    return inst


def dummy():
    clk = Signal(bool(0))
    inst = gen(clk)
    return 1


def top():
    inst = traceSignals(fun)
    return inst


def top2():
    inst = [{} for i in range(4)]
    j = 3
    inst[j-2]['key'] = traceSignals(fun)
    return inst


def top3():
    inst_1 = traceSignals(fun)
    inst_2 = traceSignals(fun)
    return inst_1, inst_2


def genTristate(clk, x, y, z):
    xd = x.driver()
    yd = y.driver()
    zd = z.driver()

    @instance
    def ckgen():
        while 1:
            yield delay(10)
            clk.next = not clk

    @instance
    def logic():
        for v in [True, False, None, 0, True, None, None, 1]:
            yield clk.posedge
            xd.next = v
            if v is None:
                yd.next = zd.next = None
            elif v:
                yd.next = zd.next = 11
            else:
                yd.next = zd.next = 0
    return ckgen,logic


def tristate():
    from myhdl import TristateSignal
    clk = Signal(bool(0))
    x = TristateSignal(True)            # single bit
    y = TristateSignal(intbv(0))        # intbv with undefined width
    z = TristateSignal(intbv(0)[8:])    # intbv with fixed width

    inst = genTristate(clk, x, y, z)
    return inst


def topTristate():
    inst = traceSignals(tristate)
    return inst


@pytest.yield_fixture
def vcd_dir(tmpdir):
    with tmpdir.as_cwd():
        yield tmpdir
    if _simulator._tracing:
        _simulator._tf.close()
        _simulator._tracing = 0


class TestTraceSigs:

    @bug("Multiple traces not detected.")
    def testMultipleTraces(self, vcd_dir):
        with raises_kind(TraceSignalsError, _error.MultipleTraces):
            dut = top3()

    def testArgType1(self, vcd_dir):
        with raises_kind(TraceSignalsError, _error.ArgType):
            dut = traceSignals([1, 2])

    def testReturnVal(self, vcd_dir):
        from myhdl import ExtractHierarchyError
        from myhdl._extractHierarchy import _error
        kind = _error.InconsistentToplevel % (2, "dummy")
        with raises_kind(ExtractHierarchyError, kind):
            dut = traceSignals(dummy)

    def testHierarchicalTrace1(self, vcd_dir):
        p = "%s.vcd" % fun.__name__
        top()
        assert path.exists(p)

    def testHierarchicalTrace2(self, vcd_dir):
        pdut = "%s.vcd" % top.__name__
        psub = "%s.vcd" % fun.__name__
        dut = traceSignals(top)
        assert path.exists(pdut)
        assert not path.exists(psub)

    def testTristateTrace(self, vcd_dir):
        Simulation(topTristate()).run(100, quiet=QUIET)

    def testBackupOutputFile(self, vcd_dir):
        p = "%s.vcd" % fun.__name__
        dut = traceSignals(fun)
        Simulation(dut).run(1000, quiet=QUIET)
        _simulator._tf.close()
        _simulator._tracing = 0
        size = path.getsize(p)
        pbak = p + '.' + str(path.getmtime(p))
        assert not path.exists(pbak)
        dut = traceSignals(fun)
        _simulator._tf.close()
        _simulator._tracing = 0
        assert path.exists(p)
        assert path.exists(pbak)
        assert path.getsize(pbak) == size
        assert path.getsize(p) < size

    def testSetDirectory(self, vcd_dir):
        traceSignals.directory = 'some_vcd_dir'
        os.mkdir(path.join(str(vcd_dir), traceSignals.directory))
        pdut = "%s.vcd" % top.__name__
        psub = "%s.vcd" % fun.__name__
        pdutd = path.join(traceSignals.directory, "%s.vcd" % top.__name__)
        psubd = path.join(traceSignals.directory, "%s.vcd" % fun.__name__)
        dut = traceSignals(top)
        assert not path.exists(pdut)
        assert not path.exists(psub)
        assert path.exists(pdutd)
        assert not path.exists(psubd)


# @block designs (upstream API: config_sim(trace=True))

from myhdl import block, always, always_comb, StopSimulation


@block
def blk_inv(a, b):
    @always_comb
    def comb():
        b.next = not a
    return comb


class BlkObj:
    @block
    def hdl(self, a, b):
        @always_comb
        def comb():
            b.next = a
        return comb


@block
def blk_top():
    a = Signal(bool(0))
    b = Signal(bool(0))
    c = Signal(bool(0))
    u_inv = blk_inv(a, b)
    obj = BlkObj()
    u_o = obj.hdl(b, c)

    @instance
    def stim():
        for v in (0, 1, 0):
            a.next = v
            yield delay(10)
        raise StopSimulation
    return u_inv, u_o, stim


def _scopes(vcd):
    with open(vcd) as f:
        return [line.split()[2] for line in f if line.startswith("$scope")]


def test_trace_block(vcd_dir, monkeypatch):
    monkeypatch.setattr(traceSignals, "directory", None)
    t = blk_top()
    t.config_sim(trace=True)
    t.run_sim()
    t.quit_sim()
    assert sorted(_scopes("blk_top.vcd")) == ["blk_top", "u_inv", "u_o"]
    with open("blk_top.vcd") as f:
        times = [l for l in f if l.startswith("#")]
    # value changes are dumped after time 0, so tracing stayed on
    assert len(times) > 1


def test_trace_method_block_signals(vcd_dir, monkeypatch):
    monkeypatch.setattr(traceSignals, "directory", None)
    t = blk_top()
    t.config_sim(trace=True)
    t.run_sim()
    t.quit_sim()
    with open("blk_top.vcd") as f:
        text = f.read()
    u_o = text[text.index("$scope module u_o"):]
    assert " a $end" in u_o and " b $end" in u_o


def test_trace_filename_names_the_vcd(vcd_dir, monkeypatch):
    for attr in ("directory", "name", "filename"):
        monkeypatch.setattr(traceSignals, attr, None)
    t = blk_top()
    t.config_sim(trace=True, filename="waves")
    t.run_sim()
    t.quit_sim()
    assert os.path.exists("waves.vcd")
    assert not os.path.exists("blk_top.vcd")


def test_config_sim_options_apply_to_one_trace(vcd_dir, monkeypatch):
    for attr in ("directory", "name", "filename"):
        monkeypatch.setattr(traceSignals, attr, None)
    first = blk_top()
    first.config_sim(trace=True, name="first")
    first.run_sim()
    first.quit_sim()
    assert os.path.exists("first.vcd")
    assert traceSignals.name is None
    second = blk_top()
    second.config_sim(trace=True)
    second.run_sim()
    second.quit_sim()
    assert os.path.exists("blk_top.vcd")


from myhdl import sfixba, sintba, uintba


@block
def blk_numeric():
    f = Signal(sfixba(0.5, 4, -4))
    s = Signal(sintba(-3, 4))
    u = Signal(uintba(5, 4))

    @instance
    def stim():
        yield delay(10)
        f.next = sfixba(-1.25, 4, -4)
        s.next = sintba(6, 4)
        u.next = uintba(12, 4)
        yield delay(10)
        raise StopSimulation
    return stim


def test_trace_numeric_bits(vcd_dir, monkeypatch):
    # a numeric signal is dumped as its bits, the fraction of an sfixba
    # included: 0.5 at (4, -4) is 0000.1000, -1.25 is 1110.1100
    for attr in ("directory", "name", "filename"):
        monkeypatch.setattr(traceSignals, attr, None)
    t = blk_numeric()
    t.config_sim(trace=True)
    t.run_sim()
    t.quit_sim()
    with open("blk_numeric.vcd") as f:
        text = f.read()
    codes = {}
    for line in text.splitlines():
        if line.startswith("$var"):
            _, _, width, code, name, _ = line.split()
            codes[code] = (name, int(width))
    assert sorted(codes.values()) == [("f", 8), ("s", 4), ("u", 4)]
    changes = {}
    for line in text.splitlines():
        if line.startswith("b"):
            bits, code = line[1:].split()
            changes.setdefault(codes[code][0], []).append(bits)
    assert changes == {"f": ["00001000", "11101100"],
                       "s": ["1101", "0110"],
                       "u": ["0101", "1100"]}
