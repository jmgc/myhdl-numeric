from myhdl import Signal
from _ghdl import converted_cosim

def dff_clkout(clkout, q, d, clk, reset):
    sigs = [Signal(bool(0)) for _ in range(5)]
    return converted_cosim('dff_clkout', sigs,
                           clkout=clkout, q=q, d=d, clk=clk, reset=reset)
