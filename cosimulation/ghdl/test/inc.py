from _ghdl import ghdl_cosim

def inc(count, enable, clock, reset, n):
    return ghdl_cosim('inc', generics={'n': n}, count=count, enable=enable,
                      clock=clock, reset=reset)
