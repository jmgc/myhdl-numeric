""" Reading entity and architecture headers from existing VHDL. """
import pytest

from myhdl.conversion._vhdl_header import read_vhdl, VhdlHeaderError

SRC = r"""
-- entity commented is port (x : in bit); end;
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use ieee.fixed_pkg.all;

entity Scale is
  generic (WIDTH : natural := 8;   -- a comment; with a semicolon
           FRAC  : integer := -4;
           NAME  : string := "a;b(");
  port (clk, rst : in  std_logic;
        x        : in  sfixed(WIDTH/2 downto FRAC);
        bus_i    : in  std_logic_vector (WIDTH - 1 downto 0) := (others => '0');
        n        : in  unsigned(2 ** 3 - 1 downto 0);
        k        : in  integer range 0 to 7;
        q        : out ieee.numeric_std.signed(WIDTH-1 downto 0);
        y        : out sfixed(3 downto -3);
        io       : inout std_logic;
        m        : out unsigned(SOME_PKG_CONST downto 0));
end entity Scale;

architecture rtl of scale is
  signal s : std_logic;
begin
  u: entity work.other port map (a => s);
  q <= (others => '0') when x'high > 0 else (others => '1');
end architecture;

architecture MyHDL of Scale is
begin
end;

entity empty is
end empty;
"""


@pytest.fixture
def ents():
    return read_vhdl(SRC)


def test_entities_and_architectures(ents):
    assert set(ents) == {'scale', 'empty'}
    assert ents['scale'].name == 'Scale'
    assert ents['scale'].architectures == ['rtl', 'MyHDL']
    assert ents['empty'].ports == [] and ents['empty'].architectures == []


def test_generics(ents):
    g = {x.name: x for x in ents['scale'].generics}
    assert list(g) == ['WIDTH', 'FRAC', 'NAME']
    assert g['WIDTH'].type_mark == 'natural' and g['WIDTH'].default == '8'
    assert g['FRAC'].default == '-4'
    assert g['NAME'].default == '"a;b("'


def test_ports(ents):
    p = {x.name: x for x in ents['scale'].ports}
    assert list(p) == ['clk', 'rst', 'x', 'bus_i', 'n', 'k', 'q', 'y', 'io',
                       'm']
    assert p['clk'].direction == 'in' and p['clk'].type_mark == 'std_logic'
    assert p['q'].direction == 'out' and p['q'].type_mark == 'signed'
    assert p['io'].direction == 'inout'
    assert p['bus_i'].type_mark == 'std_logic_vector'
    assert p['k'].type_mark == 'integer'


def test_widths_use_generic_defaults(ents):
    p = {x.name: x for x in ents['scale'].ports}
    assert p['clk'].bounds() == (None, None)
    assert p['x'].bounds() == (4, -4)
    assert p['bus_i'].bounds() == (7, 0)
    assert p['n'].bounds() == (7, 0)
    assert p['y'].bounds() == (3, -3)
    assert p['q'].width() == 8


def test_widths_with_generic_values(ents):
    p = {x.name: x for x in ents['scale'].ports}
    assert p['bus_i'].bounds({'width': 16}) == (15, 0)
    assert p['x'].bounds({'WIDTH': 10, 'frac': -2}) == (5, -2)


def test_unknown_names_give_no_bounds(ents):
    p = {x.name: x for x in ents['scale'].ports}
    assert p['m'].bounds() is None
    assert p['m'].width() is None


def test_unterminated_entity():
    with pytest.raises(VhdlHeaderError):
        read_vhdl("entity e is port (a : in bit;")
