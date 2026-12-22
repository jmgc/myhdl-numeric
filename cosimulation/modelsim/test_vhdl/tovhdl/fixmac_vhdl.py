from _questa import converted_cosim
from _tovhdl import myhdl_design

def fixmac_vhdl(clk, a, b, k, s, p, nk):
    return converted_cosim('fixmac', dict(clk=clk, a=a, b=b, k=k),
                           dict(s=s, p=p, nk=nk),
                           conv_kwargs=myhdl_design('fixmac', 'signals')())
