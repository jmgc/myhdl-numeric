""" Locals defined after a sub-block call belong to the block (ROMs, constants). """
from myhdl import (block, always, always_comb, instance, delay, Signal, intbv,
                   StopSimulation)
from myhdl.conversion import verify


@block
def late_inner(x, y):
    @always_comb
    def comb():
        y.next = x + 1
    return comb


@block
def late_bench():
    x = Signal(intbv(0)[5:])
    y = Signal(intbv(0)[5:])
    dut = late_inner(x, y)
    xtable = (1, 2, 3)    # defined after the sub-block call
    offset = 1            # idem

    @instance
    def stim():
        for i in range(3):
            x.next = xtable[i]
            yield delay(10)
            print("x %d y %d" % (x, y))
            assert y == xtable[i] + offset
        raise StopSimulation
    return dut, stim


def test_rom_after_subblock():
    assert verify(late_bench()) == 0
