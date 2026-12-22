from _ghdl import ghdl_cosim

def dff_clkout(clkout, q, d, clk, reset):
    return ghdl_cosim('dff_clkout', clkout=clkout, q=q, d=d, clk=clk, reset=reset)
