'''
Created on 19 okt. 2023

@author: josy
'''

import pytest

from myhdl import (block, Signal, intbv, always_comb, always_seq, instances,
                   OpenPort, toVHDL, toVerilog)


@pytest.fixture(autouse=True)
def _restore_converters():
    """convert() leaves its settings on toVHDL/toVerilog: undo them so the
    tests that follow do not write to these file names."""
    attrs = ('name', 'directory', 'no_testbench', 'timescale', 'trace')
    saved = [(c, a, getattr(c, a)) for c in (toVHDL, toVerilog)
             for a in attrs if hasattr(c, a)]
    yield
    for c, a, v in saved:
        setattr(c, a, v)


@block
def contrived_dff(Clk, D, Q, OE):

    @always_seq(Clk.posedge, reset=None)
    def cdff():
        Q.next = D
        OE.next = Q and D

    return instances()


@block
def contrived_dff2(Clk, D, Q, OE):

    @always_seq(Clk.posedge, reset=None)
    def sdff():
        Q.next = D

    @always_comb
    def cdff():
        OE.next = Q and D

    return instances()


@block
def wrapper(Clk, D, Q):
    return contrived_dff(Clk, D, Q, OE=OpenPort())


@block
def wrapper2(Clk, D, Q):
    return contrived_dff2(Clk, D, Q, OE=OpenPort())


@block
def wrapper3(Clk, D, Q):
    oe = OpenPort()
    u_dff = contrived_dff2(Clk, D, Q, oe)
    return u_dff


def test_contrived_dff2():
        Clk = Signal(bool(0))
        D = Signal(bool(0))
        Q = Signal(bool(0))
        OE = Signal(bool(0))

        assert contrived_dff(Clk, D, Q, OE).analyze_convert() == 0


def test_wrapper():
        Clk = Signal(bool(0))
        D = Signal(bool(0))
        Q = Signal(bool(0))

        assert wrapper(Clk, D, Q).analyze_convert() == 0


def test_wrapper2():
        Clk = Signal(bool(0))
        D = Signal(bool(0))
        Q = Signal(bool(0))

        assert wrapper2(Clk, D, Q).analyze_convert() == 0


def _sub_port_map(text, label):
    """Return the port map of instance `label` in VHDL `text`."""
    start = text.index(label + " :")
    return text[start:text.index(");", start) + 2]


def test_openport_vhdl_open():
    Clk = Signal(bool(0))
    D = Signal(bool(0))
    Q = Signal(bool(0))

    wrapper2(Clk, D, Q).convert(hdl='VHDL', name='openport_wrapper2')
    with open('openport_wrapper2.vhd') as f:
        text = f.read()
    port_map = _sub_port_map(text, 'U_CONTRIVED_DFF2')
    assert 'OE => open' in port_map
    assert 'OpenPort' not in text


def test_openport_local_vhdl_open():
    Clk = Signal(bool(0))
    D = Signal(bool(0))
    Q = Signal(bool(0))

    assert wrapper3(Clk, D, Q).analyze_convert() == 0
    wrapper3(Clk, D, Q).convert(hdl='VHDL', name='openport_wrapper3')
    with open('openport_wrapper3.vhd') as f:
        text = f.read()
    port_map = _sub_port_map(text, 'U_DFF')
    assert 'OE => open' in port_map
    assert 'signal oe' not in text.lower()


def test_openport_no_unread_warning():
    import warnings
    Clk = Signal(bool(0))
    D = Signal(bool(0))
    Q = Signal(bool(0))

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        wrapper3(Clk, D, Q).convert(hdl='VHDL', name='openport_wrapper3')
    unread = [str(w.message) for w in caught
              if 'driven but not read' in str(w.message)]
    assert unread == []


def test_openport_verilog_no_decl():
    Clk = Signal(bool(0))
    D = Signal(bool(0))
    Q = Signal(bool(0))

    wrapper2(Clk, D, Q).convert(hdl='Verilog', name='openport_wrapper2')
    with open('openport_wrapper2.v') as f:
        lines = f.read().splitlines()
    decls = [l for l in lines
             if l.lstrip().startswith(('reg', 'wire')) and 'OpenPort' in l]
    assert decls == []


if __name__ == '__main__':

    def convert():
        Clk = Signal(bool(0))
        D = Signal(bool(0))
        Q = Signal(bool(0))
        OE = Signal(bool(0))

        dfc = contrived_dff(Clk, D, Q, OE)
        dfc.convert(hdl='VHDL')
        dfc.convert(hdl='Verilog')

        dfc2 = wrapper(Clk, D, Q)
        dfc2.convert(hdl='VHDL')
        dfc2.convert(hdl='Verilog')

        dfc3 = wrapper2(Clk, D, Q)
        dfc3.convert(hdl='VHDL')
        dfc3.convert(hdl='Verilog')

    convert()

    @block
    def dff(Clk, D, Q, Q_n):

        @always_seq(Clk.posedge, reset=None)
        def sdff():
            Q.next = D
            Q_n.next = not D

        return instances()

    @block
    def wrapper_dff(Clk, D, Q):
        return dff(Clk, D, Q, Q_n=OpenPort())

    Clk = Signal(bool(0))
    D = Signal(bool(0))
    Q = Signal(bool(0))

    dfc = wrapper_dff(Clk, D, Q)
    dfc.convert(hdl='Verilog')
    dfc.convert(hdl='VHDL')

