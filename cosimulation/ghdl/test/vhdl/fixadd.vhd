library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use ieee.fixed_pkg.all;

entity fixadd is
  port (a  : in  sfixed(3 downto -4) := (others => '0');
        b  : in  sfixed(3 downto -4) := (others => '0');
        y  : out sfixed(4 downto -4);
        sa : in  signed(7 downto 0) := (others => '0');
        sy : out signed(7 downto 0));
end entity;

architecture rtl of fixadd is
begin
  y  <= a + b;
  sy <= -sa;
end architecture;
