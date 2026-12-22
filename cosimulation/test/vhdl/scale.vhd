-- An existing VHDL unit that a MyHDL design uses through vhdl_instance:
-- the entity has the MyHDL function's name, the architecture is named
-- MyHDL, and the ports are named like the function's arguments.
library ieee;
use ieee.std_logic_1164.all;
use ieee.fixed_float_types.all;
use ieee.fixed_pkg.all;

entity scale is
  port (clk : in  std_logic;
        x   : in  sfixed(4 downto -4);
        y   : out sfixed(3 downto -3));
end entity;

architecture MyHDL of scale is
begin
  process (clk)
  begin
    if rising_edge(clk) then
      -- y <= x * 0.75, saturated and rounded to y's format
      y <= resize(x * to_sfixed(0.75, 0, -2), y'high, y'low,
                  fixed_saturate, fixed_round);
    end if;
  end process;
end architecture;
