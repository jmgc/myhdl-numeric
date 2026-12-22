import os

from _ghdl import WORK, ghdl_cosim
from _tovhdl import convert, myhdl_design, vhdl

def scaled_sum_vhdl(**signals):
    sources = convert('scaled_sum', os.path.join(WORK, 'tovhdl', 'scaled_sum'),
                      existing=[vhdl('scale')],
                      **myhdl_design('scaled_sum', 'signals')())
    return ghdl_cosim('scaled_sum', sources=sources, **signals)
