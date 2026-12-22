from _ghdl import ghdl_cosim

def dff(q, d, clk, reset):
    return ghdl_cosim('dff', q=q, d=d, clk=clk, reset=reset)
