from myhdl import Signal
from _questa import converted_cosim

def dff_clkout(clkout, q, d, clk, reset):
    sigs = [Signal(bool(0)) for _ in range(5)]
    return converted_cosim('dff_clkout', dict(d=d, clk=clk, reset=reset),
                           dict(clkout=clkout, q=q), sigs)
