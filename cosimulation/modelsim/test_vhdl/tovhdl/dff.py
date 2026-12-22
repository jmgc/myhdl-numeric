from myhdl import Signal
from _questa import converted_cosim

def dff(q, d, clk, reset):
    sigs = [Signal(bool(0)) for _ in range(4)]
    return converted_cosim('dff', dict(d=d, clk=clk, reset=reset), dict(q=q),
                           sigs)
