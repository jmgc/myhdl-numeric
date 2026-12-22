library ieee;
use ieee.std_logic_1164.all;

entity dff is
  port (q     : out std_logic := '0';
        d     : in  std_logic := '0';
        clk   : in  std_logic := '0';
        reset : in  std_logic := '0');
end entity;

architecture rtl of dff is
begin
  process (clk, reset)
  begin
    if reset = '0' then
      q <= '0';
    elsif rising_edge(clk) then
      q <= d;
    end if;
  end process;
end architecture;
