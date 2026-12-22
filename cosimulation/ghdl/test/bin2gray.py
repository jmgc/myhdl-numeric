from _ghdl import ghdl_cosim

def bin2gray(B, G, width):
    return ghdl_cosim('bin2gray', generics={'width': width}, b=B, g=G)
