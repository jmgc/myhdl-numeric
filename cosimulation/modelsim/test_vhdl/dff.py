from _questa import questa_cosim

def dff(q, d, clk, reset):
    return questa_cosim('dff', dict(d=d, clk=clk, reset=reset), dict(q=q))
