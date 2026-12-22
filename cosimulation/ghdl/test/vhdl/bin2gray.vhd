library ieee;
use ieee.std_logic_1164.all;

entity bin2gray is
  generic (width : positive := 8);
  port (b : in  std_logic_vector(width-1 downto 0) := (others => '0');
        g : out std_logic_vector(width-1 downto 0));
end entity;

architecture rtl of bin2gray is
  signal extb : std_logic_vector(width downto 0);
begin
  extb <= '0' & b;
  gen : for i in 0 to width-1 generate
    g(i) <= extb(i+1) xor extb(i);
  end generate;
end architecture;
