"""convert(hdl='VHDL', version=93) asks for VHDL-93 output, given as an int
or a string: no std.env (VHDL-2008) in the design file or the package."""
import pytest

from myhdl import Signal, block, always_comb, toVHDL
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@pytest.fixture
def restore_version():
    saved = toVHDL.version
    yield
    toVHDL.version = saved


@block
def v93_inv(a, b):
    @always_comb
    def logic():
        b.next = not a
    return logic


@pytest.mark.parametrize('version', [93, "93"])
def test_vhdl_93_has_no_std_env(version, tmp_path, restore_version):
    v93_inv(Signal(bool(0)), Signal(bool(0))).convert(
        hdl='VHDL', path=str(tmp_path), version=version)
    design = (tmp_path / 'v93_inv.vhd').read_text()
    package = "\n".join(p.read_text() for p in tmp_path.glob('pck_*.vhd'))
    assert package
    assert "use IEEE.standard_additions.all;" in design
    assert "std.env" not in design
    assert "std.env" not in package


def test_vhdl_2008_by_default_uses_std_env(tmp_path, restore_version):
    v93_inv(Signal(bool(0)), Signal(bool(0))).convert(
        hdl='VHDL', path=str(tmp_path))
    design = (tmp_path / 'v93_inv.vhd').read_text()
    assert "use std.env.all;" in design
