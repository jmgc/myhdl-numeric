from _ghdl import converted_cosim
from _tovhdl import myhdl_design

def fixmac_vhdl(**signals):
    return converted_cosim('fixmac', conv_kwargs=myhdl_design('fixmac', 'signals')(),
                           **signals)
