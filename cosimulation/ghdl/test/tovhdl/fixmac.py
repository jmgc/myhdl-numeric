""" A fixed-point design for the toVHDL cosimulation test. """
from myhdl import always, always_comb, fixmath, sfixba, sintba, Signal

FMATH = fixmath(fixmath.overflows.saturate, fixmath.roundings.round)


def fixmac(clk, a, b, s, p, k, nk):
    """ s = a + b (full width), p <= a * b (saturated, rounded),
    nk = -k (signed integer). """

    @always_comb
    def comb():
        s.next = a + b
        nk.next = -k

    @always(clk.posedge)
    def reg():
        p.next = (a * b).resize(p)

    return comb, reg


def signals():
    return dict(clk=Signal(bool(0)),
                a=Signal(sfixba(0, 4, -4)),
                b=Signal(sfixba(0, 4, -4)),
                s=Signal(sfixba(0, 5, -4)),
                p=Signal(sfixba(0, 4, -3, FMATH)),
                k=Signal(sintba(0, 8)),
                nk=Signal(sintba(0, 8)))
