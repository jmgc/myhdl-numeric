library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity inc is
  generic (n : positive := 8);
  port (count  : out unsigned(15 downto 0) := (others => '0');
        enable : in  std_logic := '0';
        clock  : in  std_logic := '0';
        reset  : in  std_logic := '0');
end entity;

architecture rtl of inc is
  signal count_i : unsigned(15 downto 0) := (others => '0');
begin
  count <= count_i;

  process (clock, reset)
  begin
    if reset = '0' then
      count_i <= (others => '0');
    elsif rising_edge(clock) then
      if enable = '1' then
        count_i <= (count_i + 1) mod n;
      end if;
    end if;
  end process;
end architecture;
