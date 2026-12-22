from _questa import questa_cosim

def dff_clkout(clkout, q, d, clk, reset):
    return questa_cosim('dff_clkout', dict(d=d, clk=clk, reset=reset),
                        dict(clkout=clkout, q=q))
