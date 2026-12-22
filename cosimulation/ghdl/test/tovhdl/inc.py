from myhdl import Signal, intbv
from _ghdl import converted_cosim

def inc(count, enable, clock, reset, n):
    sigs = [Signal(intbv(0)[16:])] + [Signal(bool(0)) for _ in range(3)]
    return converted_cosim('inc', sigs, {'n': n}, count=count,
                           enable=enable, clock=clock, reset=reset)
