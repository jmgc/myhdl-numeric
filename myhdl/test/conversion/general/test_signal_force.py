"""Signal.force/release in a test bench convert to a VHDL-2008 external-name
force/release (and a Verilog force/release) of a signal inside the design.
"""
import re

import pytest

from myhdl import Signal, intbv, uintba, block, always_comb, always, \
    instance, delay, StopSimulation, conversion, toVHDL
from myhdl.conversion._verify import _simulators


@block
def fc_inc(a, b):
    t = Signal(intbv(0)[8:])

    @always_comb
    def add():
        t.next = (a + 1) % 256

    @always_comb
    def out():
        b.next = t

    return add, out


@block
def fc_mid(a, b):
    u = fc_inc(a, b)
    return u


@block
def bench_force():
    a = Signal(intbv(0)[8:])
    b = Signal(intbv(0)[8:])
    u = fc_mid(a, b)
    # the signal t of fc_inc, two levels down
    t = u.subs[0][1].symdict['t']

    @instance
    def stimulus():
        a.next = 1
        yield delay(10)
        print(int(b))
        t.force(50)
        yield delay(10)
        print(int(b))
        a.next = 7
        yield delay(10)
        print(int(b))
        t.release()
        yield delay(10)
        print(int(b))
        raise StopSimulation()

    return u, stimulus


EXPECTED = "2\n50\n50\n8\n"


def test_force_simulation(capsys):
    bench_force().run_sim(quiet=True)
    assert capsys.readouterr().out == EXPECTED


def test_force_verify():
    assert conversion.verify(bench_force()) == 0


def test_force_external_name():
    if _simulators[conversion.verify.simulator].hdl != "VHDL":
        pytest.skip("VHDL text")
    assert conversion.verify(bench_force()) == 0
    with open("bench_force.vhd") as f:
        text = f.read()
    assert "<< signal .bench_force.U_" in text
    assert "<= force" in text
    assert "<= release;" in text
    # only fc_inc declares t: the bench reaches it by its external name
    bench = text[text.index("architecture MyHDL of bench_force"):]
    assert "signal t:" not in bench


# The ArielICUsim campaign style: plain functions (no @block), std_logic_ports
# and width generics; the forced signal is reached through a registry.
FORCE_TARGETS = {}


def fc_word(clk, din, dout, width):
    word = Signal(uintba(0, width))
    FORCE_TARGETS[width] = word

    @always(clk.posedge)
    def reg():
        word.next = din

    @always_comb
    def out():
        dout.next = word

    return reg, out


def fc_two(clk, d8, q8, d4, q4):
    u8 = fc_word(clk, d8, q8, 8)
    u4 = fc_word(clk, d4, q4, 4)
    return u8, u4


def bench_force_functions():
    clk = Signal(False)
    d8 = Signal(uintba(0, 8))
    q8 = Signal(uintba(0, 8))
    d4 = Signal(uintba(0, 4))
    q4 = Signal(uintba(0, 4))
    FORCE_TARGETS.clear()
    u = fc_two(clk, d8, q8, d4, q4)
    w4 = FORCE_TARGETS[4]

    @instance
    def clkgen():
        while True:
            yield delay(5)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(6):
            d8.next = 10 + i
            d4.next = i
            if i == 2:
                w4.force(9)
            if i == 4:
                w4.release()
            yield clk.negedge
            print(int(q8), int(q4))
        raise StopSimulation()

    return u, clkgen, stimulus


def test_force_functions_std_logic_ports():
    if _simulators[conversion.verify.simulator].hdl != "VHDL":
        pytest.skip("VHDL settings")
    old = toVHDL.std_logic_ports, toVHDL.use_generics
    try:
        toVHDL.std_logic_ports = True
        toVHDL.use_generics = True
        assert conversion.verify(bench_force_functions) == 0
    finally:
        toVHDL.std_logic_ports, toVHDL.use_generics = old
    with open("bench_force_functions.vhd") as f:
        text = f.read()
    # one fc_word entity for both widths; the force names the 4-bit instance
    assert len(re.findall(r'(?m)^entity fc_word(?:_\d+)? is', text)) == 1
    assert re.search(r'<< signal \.bench_force_functions\.U_U\.U_U4\.word'
                     r' : unsigned\(3 downto 0\) >> <= force', text)


def test_force_functions_verilog():
    if _simulators[conversion.verify.simulator].hdl != "Verilog":
        pytest.skip("Verilog")
    from myhdl import toVerilog
    # the clock reg needs its initial value to toggle
    old = toVerilog.initial_values
    try:
        toVerilog.initial_values = True
        assert conversion.verify(bench_force_functions) == 0
    finally:
        toVerilog.initial_values = old


def test_force_root_is_top_entity():
    # toVHDL.name names the files; the top entity keeps its function's name,
    # so the external name starts there.
    if _simulators[conversion.verify.simulator].hdl != "VHDL":
        pytest.skip("VHDL")
    old = toVHDL.name
    try:
        toVHDL.name = "renamed_force"
        toVHDL(bench_force_functions)
    finally:
        toVHDL.name = old
    with open("renamed_force.vhd") as f:
        text = f.read()
    assert re.search(r'(?m)^entity bench_force_functions is', text)
    assert "<< signal .bench_force_functions.U_U.U_U4.word" in text


FORCE_PORT = {}


def fp_src(clk, dout, din):
    @always(clk.posedge)
    def reg():
        dout.next = din

    return reg


def fp_mem(clk, din, dout):
    # word is declared here and driven through the output port of fp_src
    word = Signal(uintba(0, 4))
    FORCE_PORT['word'] = word
    u = fp_src(clk, word, din)

    @always_comb
    def out():
        dout.next = word

    return u, out


def bench_force_port():
    clk = Signal(False)
    din = Signal(uintba(0, 4))
    dout = Signal(uintba(0, 4))
    FORCE_PORT.clear()
    u = fp_mem(clk, din, dout)
    w = FORCE_PORT['word']

    @instance
    def clkgen():
        while True:
            yield delay(5)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(6):
            din.next = i
            if i == 2:
                w.force(9)
            if i == 4:
                w.release()
            yield clk.negedge
            print(int(dout))
        raise StopSimulation()

    return u, clkgen, stimulus


def test_force_declaring_entity():
    # With std_logic_ports, fp_src also has an internal signal for its
    # converted output port; the force names the signal where it is
    # declared, in fp_mem, not that port copy.
    if _simulators[conversion.verify.simulator].hdl != "VHDL":
        pytest.skip("VHDL settings")
    old = toVHDL.std_logic_ports
    try:
        toVHDL.std_logic_ports = True
        assert conversion.verify(bench_force_port) == 0
    finally:
        toVHDL.std_logic_ports = old
    with open("bench_force_port.vhd") as f:
        text = f.read()
    assert re.search(r'<< signal \.bench_force_port\.U_U\.word'
                     r' : unsigned\(3 downto 0\) >> <= force', text)
