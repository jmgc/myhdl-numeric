from myhdl import Signal, intbv
from _ghdl import converted_cosim

def bin2gray(B, G, width):
    sigs = [Signal(intbv(0)[width:]), Signal(intbv(0)[width:])]
    # GHDL reports VHDL identifiers in lower case
    return converted_cosim('bin2gray', sigs, {'width': width}, b=B, g=G)
