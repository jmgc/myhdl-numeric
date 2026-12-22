from myhdl import Signal, intbv
from _questa import converted_cosim

def inc(count, enable, clock, reset, n):
    sigs = [Signal(intbv(0)[16:])] + [Signal(bool(0)) for _ in range(3)]
    return converted_cosim('inc', dict(enable=enable, clock=clock, reset=reset),
                           dict(count=count), sigs, {'n': n},
                           widths={'count': 16})
