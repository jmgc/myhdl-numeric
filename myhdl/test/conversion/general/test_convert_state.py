""" A conversion leaves no state behind for the next one. """
import pytest

from myhdl import Signal, always, always_comb, block, toVHDL, uintba
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def st_mem(clk, a, d, o):
    mem = [Signal(uintba(0, 8)) for _ in range(4)]

    @always(clk.posedge)
    def logic():
        mem[a].next = d
        o.next = mem[a]

    return logic


@block
def st_inv(a, b):
    @always_comb
    def logic():
        b.next = not a

    return logic


def _mem_inst():
    return st_mem(Signal(bool(0)), Signal(uintba(0, 2)),
                  Signal(uintba(0, 8)), Signal(uintba(0, 8)))


def test_verilog_after_vhdl_declares_memory(tmp_path):
    inst = _mem_inst()
    inst.convert(hdl='VHDL', path=str(tmp_path))
    inst.convert(hdl='Verilog', path=str(tmp_path))
    assert 'reg [7:0] mem [0:4-1];' in (tmp_path / 'st_mem.v').read_text()


def test_vhdl_twice_same_output(tmp_path):
    inst = _mem_inst()
    inst.convert(hdl='VHDL', path=str(tmp_path), name='one')
    inst.convert(hdl='VHDL', path=str(tmp_path), name='two')
    one = (tmp_path / 'one.vhd').read_text().replace('one', 'X')
    two = (tmp_path / 'two.vhd').read_text().replace('two', 'X')
    strip = lambda s: [ln for ln in s.splitlines() if 'Date:' not in ln]
    assert strip(one) == strip(two)


def test_vhdl_name_does_not_stick(tmp_path):
    a, b = Signal(bool(0)), Signal(bool(0))
    st_inv(a, b).convert(hdl='VHDL', path=str(tmp_path), name='first')
    st_inv(a, b).convert(hdl='VHDL', path=str(tmp_path))
    assert (tmp_path / 'st_inv.vhd').exists()
    assert toVHDL.name is None


@pytest.mark.parametrize('attr, value, default', [
    ('header', '-- my header', ''),
    ('std_logic_ports', True, False),
    ('component_declarations', '-- decl', None),
])
def test_vhdl_one_shot_attributes_reset(tmp_path, attr, value, default):
    a, b = Signal(bool(0)), Signal(bool(0))
    st_inv(a, b).convert(hdl='VHDL', path=str(tmp_path), **{attr: value})
    assert getattr(toVHDL, attr) == default
