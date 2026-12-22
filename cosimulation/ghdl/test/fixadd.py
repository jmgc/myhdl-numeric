from _ghdl import ghdl_cosim

def fixadd(**signals):
    return ghdl_cosim('fixadd', **signals)
