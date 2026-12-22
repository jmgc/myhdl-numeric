"""User-defined code (``vhdl_code`` / ``verilog_code``) set on a @block
function replaces the converted code of that block, at the top level and
as a sub-block."""
import pytest

from myhdl import Signal, block, always, uintba
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def uc_inc_comb(next_count, count, n):
    @always(count)
    def logic():
        pass

    next_count.driven = "wire"
    return logic


uc_inc_comb.vhdl_code = "$next_count <= ($count + 1) mod $n; -- uc-marker"
uc_inc_comb.verilog_code = \
    "assign $next_count = ($count + 1) % $n; // uc-marker"


@block
def uc_inc_two(next_count, count, n):
    @always(count)
    def first():
        pass

    @always(count)
    def second():
        pass

    next_count.driven = "wire"
    return first, second


uc_inc_two.vhdl_code = uc_inc_comb.vhdl_code
uc_inc_two.verilog_code = uc_inc_comb.verilog_code


@block
def uc_top(next_count, count):
    inc = uc_inc_comb(next_count, count, 8)
    return inc


def _convert(top, hdl, tmp_path):
    next_count, count = Signal(uintba(0, 3)), Signal(uintba(0, 3))
    args = [8] if top in (uc_inc_comb, uc_inc_two) else []
    top(next_count, count, *args).convert(
        hdl=hdl, path=str(tmp_path))
    return "\n".join(p.read_text() for p in sorted(tmp_path.iterdir())
                     if p.suffix in ('.vhd', '.v'))


TOPS = pytest.mark.parametrize('top', [uc_inc_comb, uc_top, uc_inc_two],
                               ids=['toplevel', 'subblock', 'two_gens'])
@TOPS
def test_block_vhdl_code_is_used(top, tmp_path):
    code = _convert(top, 'VHDL', tmp_path)
    assert code.count("next_count <= (count + 1) mod 8; -- uc-marker") == 1



@TOPS
def test_block_verilog_code_is_used(top, tmp_path):
    code = _convert(top, 'Verilog', tmp_path)
    assert code.count("assign next_count = (count + 1) % 8; // uc-marker") == 1



def _inst_block(**user):
    @block
    def uc_inst_comb(next_count, count):
        @always(count)
        def logic():
            pass

        next_count.driven = "wire"
        return logic

    for k, v in user.items():
        setattr(uc_inst_comb, k, v)

    @block
    def uc_inst_top(next_count, count):
        inc = uc_inst_comb(next_count, count)
        return inc

    return uc_inst_top(Signal(uintba(0, 3)), Signal(uintba(0, 3)))


def test_block_verilog_instance_is_used(tmp_path):
    _inst_block(verilog_instance="u_inc").convert(hdl='Verilog',
                                                  path=str(tmp_path))
    code = (tmp_path / 'uc_inst_top.v').read_text()
    assert "uc_inst_comb u_inc(" in code
    assert ".next_count(next_count)" in code


def test_block_vhdl_instance_is_used(tmp_path):
    _inst_block(vhdl_instance="u_inc").convert(hdl='VHDL', path=str(tmp_path))
    code = "\n".join(p.read_text() for p in tmp_path.glob('*.vhd'))
    # the parent instantiates the existing entity; no unit is written for it
    assert "u_inc : uc_inst_comb" in code
    assert "use entity work.uc_inst_comb(MyHDL);" in code
    assert "entity uc_inst_comb is" not in code
