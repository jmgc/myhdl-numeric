"""Instances that differ only in widths share one entity.

With toVHDL.use_generics, the widths a block computes from its integer
arguments (read from its source) are written as expressions of generics.
"""
import re

import pytest

from myhdl import Signal, intbv, modbv, sfixba, uintba, sintba, bitarray, \
    always_seq, ResetSignal, always, instance, delay, \
    StopSimulation, always_comb, conversion, toVHDL
from myhdl.conversion._verify import _simulators


def acc(dout, din, clk, width):
    total = Signal(modbv(0)[width + 1:])

    @always(clk.posedge)
    def logic():
        total.next = total + din
        dout.next = total[width:]

    return logic


def acc_bench():
    clk = Signal(bool(0))
    d8 = Signal(intbv(0)[8:])
    q8 = Signal(intbv(0)[8:])
    d4 = Signal(intbv(0)[4:])
    q4 = Signal(intbv(0)[4:])
    u8 = acc(q8, d8, clk, 8)
    u4 = acc(q4, d4, clk, 4)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(20):
            d8.next = (i * 37) % 256
            d4.next = i % 16
            yield clk.negedge
            print(int(q8), int(q4))
        raise StopSimulation()

    return u8, u4, clkgen, stimulus


def _vhdl(name):
    with open(name + ".vhd") as f:
        return f.read()


def _verify(bench, use_generics):
    if _simulators[conversion.verify.simulator].hdl != "VHDL":
        pytest.skip("VHDL feature")
    old = toVHDL.use_generics
    try:
        toVHDL.use_generics = use_generics
        assert conversion.verify(bench) == 0
    finally:
        toVHDL.use_generics = old
    return _vhdl(bench.__name__)


def test_two_widths_one_entity():
    text = _verify(acc_bench, True)
    assert re.findall(r'(?m)^entity (acc(?:_\d+)?) is', text) == ["acc"]
    assert re.search(r'WIDTH: integer', text)
    assert "unsigned(WIDTH + 1 - 1 downto 0)" in text or \
        "unsigned(WIDTH downto 0)" in text
    assert len(re.findall(r'WIDTH => [48]\b', text)) == 2


def test_declared_width_is_symbolic():
    text = _verify(acc_bench, True)
    assert re.search(r'signal total: unsigned\(WIDTH', text)


def test_two_widths_without_generics():
    text = _verify(acc_bench, False)
    assert len(re.findall(r'(?m)^entity (acc(?:_\d+)?) is', text)) == 2


def fx(dout, din, clk, ibits, fbits):
    acc = Signal(sfixba(0, ibits, -fbits))

    @always(clk.posedge)
    def logic():
        if din < 0:
            acc.next = 0
        else:
            acc.next = din
        dout.next = acc

    return logic


def fx_bench():
    clk = Signal(bool(0))
    d1 = Signal(sfixba(0, 4, -8))
    q1 = Signal(sfixba(0, 4, -8))
    d2 = Signal(sfixba(0, 6, -10))
    q2 = Signal(sfixba(0, 6, -10))
    u1 = fx(q1, d1, clk, 4, 8)
    u2 = fx(q2, d2, clk, 6, 10)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(20):
            d1.next = sfixba((i - 10) * 0.75, 4, -8)
            d2.next = sfixba((i - 10) * 1.25, 6, -10)
            yield clk.negedge
            print("%s %s" % (q1, q2))
        raise StopSimulation()

    return u1, u2, clkgen, stimulus


def test_fixed_point_negative_bound():
    text = _verify(fx_bench, True)
    assert "FBITS: integer" in text and "IBITS: integer" in text
    assert re.search(r'sfixed\(IBITS - 1 downto -FBITS\)', text)
    assert "to_sfixed(0, IBITS - 1, -FBITS)" in text


def test_zero_literal_is_symbolic():
    text = _verify(acc_bench, True)
    entity = text[text.index("architecture MyHDL of acc is"):]
    entity = entity[:entity.index("end architecture")]
    assert not re.search(r'"0{5,}"', entity)


def mix(dout, din, clk, width):

    @always(clk.posedge)
    def logic():
        tmp = intbv(0)[width:]
        tmp[:] = din
        dout.next = tmp ^ din

    return logic


def mix_bench():
    clk = Signal(bool(0))
    d8 = Signal(intbv(0)[8:])
    q8 = Signal(intbv(0)[8:])
    d4 = Signal(intbv(0)[4:])
    q4 = Signal(intbv(0)[4:])
    u8 = mix(q8, d8, clk, 8)
    u4 = mix(q4, d4, clk, 4)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(20):
            d8.next = (i * 37) % 256
            d4.next = i % 16
            yield clk.negedge
            print(int(q8), int(q4))
        raise StopSimulation()

    return u8, u4, clkgen, stimulus


def test_variable_width_is_symbolic():
    text = _verify(mix_bench, True)
    assert re.search(r'variable tmp: unsigned\(WIDTH - 1 downto 0\)', text)


def test_ports_unconstrained():
    text = _verify(acc_bench, True)
    entity = text[text.index("entity acc is"):text.index("end entity acc;")]
    assert re.search(r'din: in unsigned;', entity)
    assert re.search(r'dout: out unsigned\b(?! *:=)', entity)


def width_of(width):
    return width + 1


def helper(dout, din, clk, width):
    total = Signal(modbv(0)[width_of(width):])   # width from a helper: not read

    @always(clk.posedge)
    def logic():
        total.next = total + din
        dout.next = total[width:]

    return logic


def helper_bench():
    clk = Signal(bool(0))
    d8 = Signal(intbv(0)[8:])
    q8 = Signal(intbv(0)[8:])
    d4 = Signal(intbv(0)[4:])
    q4 = Signal(intbv(0)[4:])
    u8 = helper(q8, d8, clk, 8)
    u4 = helper(q4, d4, clk, 4)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(20):
            d8.next = (i * 37) % 256
            d4.next = i % 16
            yield clk.negedge
            print(int(q8), int(q4))
        raise StopSimulation()

    return u8, u4, clkgen, stimulus


def test_helper_width_stays_fixed():
    text = _verify(helper_bench, True)
    assert len(re.findall(r'(?m)^entity (helper(?:_\d+)?) is', text)) == 2


def acc_single_bench():
    clk = Signal(bool(0))
    d8 = Signal(intbv(0)[8:])
    q8 = Signal(intbv(0)[8:])
    u8 = acc(q8, d8, clk, 8)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(20):
            d8.next = (i * 37) % 256
            yield clk.negedge
            print(int(q8))
        raise StopSimulation()

    return u8, clkgen, stimulus


def test_single_instance_symbolic():
    text = _verify(acc_single_bench, True)
    assert re.findall(r'(?m)^entity (acc(?:_\d+)?) is', text) == ["acc"]
    assert "WIDTH => 8" in text


def arr(dout, din, clk, width):
    regs = [Signal(intbv(0)[width:]) for _ in range(3)]

    @always(clk.posedge)
    def logic():
        regs[0].next = din
        for i in range(1, 3):
            regs[i].next = regs[i - 1]
        dout.next = regs[2]

    return logic


def arr_bench():
    clk = Signal(bool(0))
    d8 = Signal(intbv(0)[8:])
    q8 = Signal(intbv(0)[8:])
    d4 = Signal(intbv(0)[4:])
    q4 = Signal(intbv(0)[4:])
    u8 = arr(q8, d8, clk, 8)
    u4 = arr(q4, d4, clk, 4)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(20):
            d8.next = (i * 37) % 256
            d4.next = i % 16
            yield clk.negedge
            print(int(q8), int(q4))
        raise StopSimulation()

    return u8, u4, clkgen, stimulus


def test_array_open_element():
    text = _verify(arr_bench, True)
    assert re.findall(r'(?m)^entity (arr(?:_\d+)?) is', text) == ["arr"]
    assert re.search(r'array\(0 to 2\) of unsigned;', text)


def outer(dout, din, clk, width):
    u = acc(dout, din, clk, width + 1)
    return u


def outer_bench():
    clk = Signal(bool(0))
    d9 = Signal(intbv(0)[9:])
    q9 = Signal(intbv(0)[9:])
    d5 = Signal(intbv(0)[5:])
    q5 = Signal(intbv(0)[5:])
    u8 = outer(q9, d9, clk, 8)
    u4 = outer(q5, d5, clk, 4)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(20):
            d9.next = (i * 37) % 512
            d5.next = i % 32
            yield clk.negedge
            print(int(q9), int(q5))
        raise StopSimulation()

    return u8, u4, clkgen, stimulus


def test_nested_generic_map():
    text = _verify(outer_bench, True)
    assert re.findall(r'(?m)^entity (outer(?:_\d+)?) is', text) == ["outer"]
    assert "WIDTH => WIDTH + 1" in text


def dbg_acc(dout, dbg, din, clk, width):
    total = Signal(modbv(0)[width + 1:])

    @always(clk.posedge)
    def logic():
        total.next = total + din
        dout.next = total[width:]
        dbg.next = total

    return logic


def dbg_bench():
    clk = Signal(bool(0))
    d8 = Signal(intbv(0)[8:])
    q8 = Signal(intbv(0)[8:])
    g8 = Signal(intbv(0)[9:])
    d4 = Signal(intbv(0)[4:])
    q4 = Signal(intbv(0)[4:])
    g4 = Signal(intbv(0)[5:])
    u8 = dbg_acc(q8, g8, d8, clk, 8)
    u4 = dbg_acc(q4, g4, d4, clk, 4)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(20):
            d8.next = (i * 37) % 256
            d4.next = i % 16
            yield clk.negedge
            print(int(q8), int(q4))
        raise StopSimulation()

    return u8, u4, clkgen, stimulus


def test_unconnected_output_is_not_open():
    # VHDL: an unconstrained port must have an actual (vcom-1036).
    text = _verify(dbg_bench, True)
    assert re.findall(r'(?m)^entity (dbg_acc(?:_\d+)?) is', text) == \
        ["dbg_acc"]
    assert not re.search(r'dbg => open\b', text)


def _verify_slv(bench):
    """_verify with std_logic_ports: numeric ports become _num ports."""
    old = toVHDL.std_logic_ports
    try:
        toVHDL.std_logic_ports = True
        return _verify(bench, True)
    finally:
        toVHDL.std_logic_ports = old


def test_std_logic_ports_two_widths_one_entity():
    # Converted (_num) ports of a sub-entity get their length as a
    # generic: the instances that differ only in widths share one entity.
    text = _verify_slv(acc_bench)
    assert re.findall(r'(?m)^entity (acc(?:_\d+)?) is', text) == ["acc"]
    # the formal stays constrained, as the port map's conversions require
    assert re.search(
        r'din_num: in std_logic_vector\(DIN_NUM_LENGTH - 1 downto 0\);', text)
    assert len(re.findall(r'DIN_NUM_LENGTH => [48]\b', text)) == 2
    assert "din_num'length" in text


def test_std_logic_ports_list_port_one_entity():
    # A list port converted to std_logic_vector elements (sparkle_manager).
    text = _verify_slv(trio_bench)
    assert re.findall(r'(?m)^entity (trio(?:_\d+)?) is', text) == ["trio"]


class Cfg:
    def __init__(self, width=16):
        self.div = Signal(uintba(0, width))
        self.en = Signal(False)


def mgr(reset, clk, cfg, dout, msb, width):
    """spi_manager-like: interface ports, bitarray, local interface, reset."""
    reg = Signal(bitarray(0, width, 0))
    local = Cfg(width)
    fixed = Cfg()       # default width: 16 for every instance
    count = Signal(uintba(0, width + 1))

    @always_seq(clk.posedge, reset=reset)
    def logic():
        v = uintba(reg.val)
        assert (cfg.div & uintba(1, cfg.div.high)) == 0
        msb.next = reg[width - 1]
        fixed.div.next = cfg.div
        if cfg.div[cfg.div.high - 1]:
            msb.next = v[v.high - 1]
        if cfg.en:
            local.div.next = cfg.div
            v[:] = local.div
            reg.next = v
            count.next = count + 1
        dout.next = reg

    return logic


def mgr_bench():
    clk = Signal(bool(0))
    reset = ResetSignal(0, active=1, isasync=True)
    c16 = Cfg(16)
    c8 = Cfg(8)
    q16 = Signal(bitarray(0, 16, 0))
    q8 = Signal(bitarray(0, 8, 0))
    m16 = Signal(bool(0))
    m8 = Signal(bool(0))
    u16 = mgr(reset, clk, c16, q16, m16, 16)
    u8 = mgr(reset, clk, c8, q8, m8, 8)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        reset.next = 1
        yield clk.negedge
        reset.next = 0
        for i in range(20):
            c16.en.next = bool(i % 3)
            c8.en.next = bool(i % 2)
            c16.div.next = (i * 74) % 65536
            c8.div.next = (i * 6) % 256
            yield clk.negedge
            print("%s %s %d %d" % (q16, q8, m16, m8))
        raise StopSimulation()

    return u16, u8, clkgen, stimulus


def test_std_logic_ports_manager_one_entity():
    text = _verify_slv(mgr_bench)
    assert re.findall(r'(?m)^entity (mgr(?:_\d+)?) is', text) == ["mgr"]


def test_manager_patterns_one_entity():
    text = _verify(mgr_bench, True)
    assert re.findall(r'(?m)^entity (mgr(?:_\d+)?) is', text) == ["mgr"]


def low_bit(dout, din, clk):
    @always(clk.posedge)
    def logic():
        dout.next = din[0]

    return logic


def mid_slice(q, bvec, clk):
    loc = Signal(intbv(0)[16:])

    @always_comb
    def cp():
        loc.next = bvec

    u = low_bit(q, loc(12, 8), clk)
    return u, cp


def slice_actual_bench():
    clk = Signal(bool(0))
    q = Signal(bool(0))
    bvec = Signal(intbv(0)[16:])
    u = mid_slice(q, bvec, clk)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(8):
            bvec.next = i * 256
            yield clk.negedge
            print(int(q))
        raise StopSimulation()

    return u, clkgen, stimulus


def test_slice_actual_indexes_from_zero():
    # A slice loc(12, 8) given to a port: din[0] is loc[8].  The slice is
    # read-only, so the port is an input: as an output it would drive
    # loc(11 downto 8) too (Questa then prints 0 for every value).
    text = _verify(slice_actual_bench, True)
    assert re.search(r'din: in unsigned\(3 downto 0\);', text)


def test_slice_actual_verilog():
    # Flattened, din[0] is loc[8]: a single index on the root signal, not
    # loc[12-1:8][0], which Verilog rejects.
    if _simulators[conversion.verify.simulator].hdl != "Verilog":
        pytest.skip("Verilog feature")
    from myhdl import toVerilog
    old = toVerilog.initial_values
    try:
        toVerilog.initial_values = True  # clk starts at 0, not x
        assert conversion.verify(slice_actual_bench) == 0
    finally:
        toVerilog.initial_values = old
    with open("slice_actual_bench.v") as f:
        text = f.read()
    assert "loc[12-1:8][" not in text


def list_sink(dout, regs, clk):
    @always(clk.posedge)
    def logic():
        dout.next = regs[0] + regs[1]

    return logic


def list_src(dout, din, clk, width):
    regs = [Signal(intbv(0)[width:]) for _ in range(2)]

    @always(clk.posedge)
    def logic():
        regs[0].next = din
        regs[1].next = regs[0]

    s = list_sink(dout, regs, clk)
    return logic, s


def list_port_bench():
    clk = Signal(bool(0))
    d8 = Signal(intbv(0)[8:])
    q8 = Signal(modbv(0)[8:])
    d4 = Signal(intbv(0)[4:])
    q4 = Signal(modbv(0)[4:])
    u8 = list_src(q8, d8, clk, 8)
    u4 = list_src(q4, d4, clk, 4)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(10):
            d8.next = i * 7
            d4.next = i
            yield clk.negedge
            print(int(q8), int(q4))
        raise StopSimulation()

    return u8, u4, clkgen, stimulus


def test_list_of_symbolic_signals_as_port():
    _verify(list_port_bench, True)


class TrioIO:
    def __init__(self, data_size):
        self.input = [Signal(sintba(0, data_size + 1)) for _ in range(3)]
        self.output = Signal(sintba(0, data_size + 1))


def trio(reset, clk, io):
    """No integer argument: every width comes from the ports, through
    copies, list elements and arithmetic of port values."""
    delta = [Signal(io.input[i].val - io.input[i - 1].val) for i in range(3)]
    abs_delta = [Signal(delta[0].val) for _ in range(3)]
    result = [Signal(io.output.val) for _ in range(2)]
    mean_value = Signal(result[0].val + result[1].val)
    delta_abs_0 = Signal(delta[0].val)

    @always_comb
    def arithmetic():
        delta_abs_0.next = delta[0]
        if delta[0] < 0:
            delta_abs_0.next = -delta[0]
        mean_value.next = result[0] + result[1]

    @always_seq(clk.posedge, reset)
    def logic():
        delta[0].next = io.input[1] - io.input[0]
        delta[1].next = io.input[2] - io.input[1]
        delta[2].next = io.input[0] - io.input[2]
        abs_delta[0].next = delta_abs_0
        abs_delta[1].next = delta[1]
        abs_delta[2].next = delta[2]
        if abs_delta[0] > abs_delta[1]:
            result[0].next = io.input[2]
        else:
            result[0].next = io.input[0]
        result[1].next = io.input[1]
        io.output.next = mean_value

    return arithmetic, logic


def trio_bench():
    clk = Signal(bool(0))
    reset = ResetSignal(0, active=1, isasync=False)
    io12 = TrioIO(12)
    io32 = TrioIO(32)
    u12 = trio(reset, clk, io12)
    u32 = trio(reset, clk, io32)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(12):
            for k in range(3):
                io12.input[k].next = (i * 37 + k * 11) % 1000 - 500
                io32.input[k].next = (i * 99991 + k * 7) - 600000
            yield clk.negedge
            print(int(io12.output), int(io32.output))
        raise StopSimulation()

    return u12, u32, clkgen, stimulus


def test_widths_from_ports_one_entity():
    text = _verify(trio_bench, True)
    assert re.findall(r'(?m)^entity (trio(?:_\d+)?) is', text) == ["trio"]
