""" vhdl_instance in hierarchical (block) conversion: the convertor writes
no unit for the block, and the parent instantiates the existing entity. """
import re
import shutil
import subprocess

import pytest

from myhdl import Signal, always, block, uintba


def _unit(clk_label=None):
    @block
    def ext_inc(next_count, count):
        """ Model of an existing VHDL entity. """
        @always(count)
        def logic():
            next_count.next = (count + 1) % 8

        next_count.driven = "wire"
        return logic

    ext_inc.vhdl_instance = "u_inc"
    return ext_inc


def _top(n=1):
    ext_inc = _unit()

    @block
    def inst_top(next_count, count):
        incs = [ext_inc(next_count[i], count[i]) for i in range(n)]
        return incs

    return inst_top([Signal(uintba(0, 3)) for _ in range(n)],
                    [Signal(uintba(0, 3)) for _ in range(n)])


def _convert(top, tmp_path):
    top.convert(hdl='VHDL', path=str(tmp_path))
    return {p.name: p.read_text() for p in tmp_path.glob('*.vhd')}


def test_no_unit_for_vhdl_instance(tmp_path):
    files = _convert(_top(), tmp_path)
    code = "\n".join(files.values())
    assert not re.search(r"entity\s+ext_inc\s+is", code, re.I)
    assert "ext_inc.vhd" not in files


def test_parent_binds_existing_entity(tmp_path):
    code = "\n".join(_convert(_top(), tmp_path).values())
    assert re.search(r"use entity work\.ext_inc\(MyHDL\);", code)
    assert re.search(r"\bu_inc\s*:\s*ext_inc\b", code)


def test_two_instances_get_distinct_labels(tmp_path):
    code = "\n".join(_convert(_top(2), tmp_path).values())
    labels = re.findall(r"^\s*(\w+)\s*:\s*ext_inc\b", code, re.M)
    assert len(labels) == 2 and len(set(labels)) == 2
    assert "u_inc" in labels


EXT_INC = """
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity ext_inc is
  port (next_count : out unsigned(2 downto 0);
        count      : in  unsigned(2 downto 0));
end entity;

architecture MyHDL of ext_inc is
begin
  next_count <= count + 1;
end architecture;
"""


@pytest.mark.skipif(shutil.which('ghdl') is None, reason="needs GHDL")
def test_ghdl_elaborates_with_existing_entity(tmp_path):
    """ The converted parent and the existing entity elaborate and run:
    before the fix the convertor's own unit instantiated itself. """
    files = _convert(_top(), tmp_path)
    (tmp_path / 'ext_inc_src.vhd').write_text(EXT_INC)
    pck = sorted(n for n in files if n.startswith('pck_'))
    others = sorted(n for n in files if not n.startswith('pck_'))
    work = tmp_path / 'work'
    work.mkdir()
    opts = ['--std=08', '--workdir=%s' % work]
    srcs = [str(tmp_path / n) for n in pck + ['ext_inc_src.vhd'] + others]
    subprocess.run(['ghdl', '-a'] + opts + srcs, check=True)
    exe = str(work / 'inst_top')
    subprocess.run(['ghdl', '-e'] + opts + ['-o', exe, 'inst_top'],
                   check=True)
    run = subprocess.run([exe, '--stop-time=10ns'], capture_output=True,
                         text=True, timeout=60)
    assert run.returncode == 0, run.stderr
