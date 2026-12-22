import os

from _questa import WORK, questa_cosim
from _tovhdl import convert, myhdl_design, vhdl

def scaled_sum_vhdl(clk, a, b, y):
    sources = convert('scaled_sum', os.path.join(WORK, 'tovhdl', 'scaled_sum'),
                      existing=[vhdl('scale')],
                      **myhdl_design('scaled_sum', 'signals')())
    return questa_cosim('scaled_sum', dict(clk=clk, a=a, b=b), dict(y=y),
                        sources=sources)
