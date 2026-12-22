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


def test_parent_instantiates_existing_entity(tmp_path):
    code = "\n".join(_convert(_top(), tmp_path).values())
    assert re.search(r"\bu_inc\s*:\s*entity work\.ext_inc\(MyHDL\)", code)
    assert "component ext_inc" not in code


def test_two_instances_get_distinct_labels(tmp_path):
    code = "\n".join(_convert(_top(2), tmp_path).values())
    labels = re.findall(r"^\s*(\w+)\s*:\s*entity work\.ext_inc\b", code,
                        re.M)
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


# --- vhdl_instance with a VHDL source --------------------------------------

from myhdl import ToVHDLError, sfixba, sintba

FILTER = """
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use ieee.fixed_pkg.all;

entity Filter_IP is
  generic (N : natural := 4;
           GAIN : integer);
  port (clk  : in  std_logic;
        din  : in  std_logic_vector(N-1 downto 0);
        dout : out std_logic_vector(N-1 downto 0);
        acc  : out signed(7 downto 0);
        fx   : in  sfixed(3 downto -4);
        en   : in  std_logic := '1');
end entity;

architecture rtl of filter_ip is
begin
  process (clk) begin
    if rising_edge(clk) then
      dout <= std_logic_vector(unsigned(din) + GAIN);
      acc <= resize(signed(din), 8);
    end if;
  end process;
end architecture;
"""


def _src_top(tmp_path, cfg=None, n=4, gain=3, dout=None, fx=None, acc=None):
    (tmp_path / 'filter_ip.vhd').write_text(FILTER)
    config = dict(label='u_f', source=str(tmp_path / 'filter_ip.vhd'),
                  entity='filter_ip')
    config.update(cfg or {})

    @block
    def filt(clk, din, dout, acc, fx, n, gain):
        """ Model: no driven attributes, the source says what is out. """
        @always(clk.posedge)
        def logic():
            dout.next = (din + gain) % (1 << n)
            acc.next = din
        return logic

    filt.vhdl_instance = config

    @block
    def src_top(clk, din, dout, acc, fx):
        u = filt(clk, din, dout, acc, fx, n, gain)
        return u

    return src_top(Signal(bool(0)), Signal(uintba(0, n)),
                   dout if dout is not None else Signal(uintba(0, n)),
                   acc if acc is not None else Signal(sintba(0, 8)),
                   fx if fx is not None else Signal(sfixba(0, 4, -4)))


def _src_code(tmp_path, **kw):
    out = tmp_path / 'out'
    out.mkdir()
    _src_top(tmp_path, **kw).convert(hdl='VHDL', path=str(out))
    return "\n".join(p.read_text() for p in out.glob('*.vhd'))


def test_source_names_architecture_and_generics(tmp_path):
    code = _src_code(tmp_path)
    assert "u_f : entity work.Filter_IP(rtl)" in code
    assert re.search(r"generic map \(N => 4,\s*GAIN => 3", code)
    assert not re.search(r"entity\s+filter_ip\s+is", code, re.I)


def test_source_converts_vector_ports(tmp_path):
    code = _src_code(tmp_path)
    assert "din => std_logic_vector(din)" in code
    assert "unsigned(dout) => dout" in code
    assert "acc => acc" in code


def test_source_marks_outputs_driven(tmp_path):
    code = _src_code(tmp_path)
    # the top's outputs come only from the instance
    assert re.search(r"dout:\s*out unsigned", code)
    assert re.search(r"acc:\s*out signed", code)


def test_source_library(tmp_path):
    code = _src_code(tmp_path, cfg=dict(library='ip'))
    assert "u_f : entity ip.Filter_IP(rtl)" in code


@pytest.mark.parametrize('kw, msg', [
    (dict(cfg=dict(entity='nope')), "no entity nope"),
    (dict(cfg=dict(architecture='rtl', label='u', bogus=1)), "unknown keys"),
    (dict(acc=Signal(sintba(0, 6))), "has 8 bits in the entity, 6 in"),
    (dict(fx=Signal(sfixba(0, 4, -3))), "sfixed(3 downto -4) in the entity"),
    (dict(dout=Signal(sintba(0, 4))), None),
    (dict(n=5, dout=Signal(uintba(0, 5))), None),   # N follows n
])
def test_source_errors(tmp_path, kw, msg):
    if msg is None:     # signed signal on a std_logic_vector port: fine
        _src_code(tmp_path, **kw)
        return
    with pytest.raises(ToVHDLError, match=re.escape(msg)):
        _src_code(tmp_path, **kw)


def test_source_two_architectures(tmp_path):
    (tmp_path / 'two.vhd').write_text(
        FILTER + "\narchitecture fast of filter_ip is begin end;\n")
    with pytest.raises(ToVHDLError, match="several architectures"):
        _src_code(tmp_path, cfg=dict(source=str(tmp_path / 'two.vhd')))


def test_source_generic_without_default(tmp_path):
    @block
    def filt(clk, din, dout, acc, fx):
        @always(clk.posedge)
        def logic():
            dout.next = din
        return logic
    (tmp_path / 'filter_ip.vhd').write_text(FILTER)
    filt.vhdl_instance = dict(source=str(tmp_path / 'filter_ip.vhd'),
                              entity='filter_ip')

    @block
    def top(clk, din, dout, acc, fx):
        return filt(clk, din, dout, acc, fx)

    with pytest.raises(ToVHDLError, match="generic GAIN"):
        top(Signal(bool(0)), Signal(uintba(0, 4)), Signal(uintba(0, 4)),
            Signal(sintba(0, 8)), Signal(sfixba(0, 4, -4))).convert(
                hdl='VHDL', path=str(tmp_path))


def test_source_model_drives_in_port(tmp_path):
    @block
    def filt(clk, din, dout, acc, fx, n, gain):
        @always(clk.posedge)
        def logic():
            dout.next = din
        din.driven = 'wire'     # wrong: din is an in port of the entity
        return logic
    (tmp_path / 'filter_ip.vhd').write_text(FILTER)
    filt.vhdl_instance = dict(source=str(tmp_path / 'filter_ip.vhd'),
                              entity='filter_ip')

    @block
    def top(clk, din, dout, acc, fx):
        return filt(clk, din, dout, acc, fx, 4, 3)

    with pytest.raises(ToVHDLError, match="the model drives din"):
        top(Signal(bool(0)), Signal(uintba(0, 4)), Signal(uintba(0, 4)),
            Signal(sintba(0, 8)), Signal(sfixba(0, 4, -4))).convert(
                hdl='VHDL', path=str(tmp_path))


@pytest.mark.skipif(shutil.which('ghdl') is None, reason="needs GHDL")
def test_source_ghdl_elaborates(tmp_path):
    """ Generic map, library-free direct instantiation and the
    std_logic_vector conversions analyse, elaborate and run. """
    out = tmp_path / 'out'
    out.mkdir()
    _src_top(tmp_path).convert(hdl='VHDL', path=str(out))
    files = sorted(out.glob('*.vhd'))
    pck = [str(p) for p in files if p.name.startswith('pck_')]
    rest = [str(p) for p in files if not p.name.startswith('pck_')]
    work = tmp_path / 'work'
    work.mkdir()
    opts = ['--std=08', '--workdir=%s' % work]
    subprocess.run(['ghdl', '-a'] + opts + pck +
                   [str(tmp_path / 'filter_ip.vhd')] + rest, check=True)
    exe = str(work / 'src_top')
    subprocess.run(['ghdl', '-e'] + opts + ['-o', exe, 'src_top'], check=True)
    run = subprocess.run([exe, '--stop-time=10ns'], capture_output=True,
                         text=True, timeout=60)
    assert run.returncode == 0, run.stderr
