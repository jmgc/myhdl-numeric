from _ghdl import ghdl_cosim

def bin2gray(B, G, width):
    # GHDL reports VHDL identifiers in lower case
    return ghdl_cosim('bin2gray', {'width': width}, b=B, g=G)
