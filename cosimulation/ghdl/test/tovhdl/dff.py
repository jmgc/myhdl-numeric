from myhdl import Signal
from _ghdl import converted_cosim

def dff(q, d, clk, reset):
    sigs = [Signal(bool(0)) for _ in range(4)]
    return converted_cosim('dff', sigs, q=q, d=d, clk=clk, reset=reset)
