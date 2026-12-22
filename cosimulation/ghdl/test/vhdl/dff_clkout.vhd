library ieee;
use ieee.std_logic_1164.all;

entity dff_clkout is
  port (clkout : out std_logic := '0';
        q      : out std_logic := '0';
        d      : in  std_logic := '0';
        clk    : in  std_logic := '0';
        reset  : in  std_logic := '0');
end entity;

architecture rtl of dff_clkout is
  signal clk_i : std_logic := '0';
begin
  clk_i  <= clk;
  clkout <= clk_i;

  process (clk_i, reset)
  begin
    if reset = '0' then
      q <= '0';
    elsif rising_edge(clk_i) then
      q <= d;
    end if;
  end process;
end architecture;
