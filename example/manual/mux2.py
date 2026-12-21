from random import randrange

from myhdl import block, Signal, delay, always_comb, instance, uintba


@block
def Mux(z, a, b, sel):

    """ Multiplexer.

    z -- mux output
    a, b -- data inputs
    sel -- control input: select a if asserted, otherwise b

    """

    @always_comb
    def muxLogic():
        if sel == 1:
            z.next = a
        else:
            z.next = b

    return muxLogic


@block
def test():

    # Once we've created some signals...
    z, a, b = [Signal(uintba(0, 8)) for i in range(3)]
    sel = Signal(bool(0))

    # ...the multiplexer can be instantiated as follows
    mux_1 = Mux(z, a, b, sel)

    @instance
    def stimulus():
        print("z a b sel")
        for i in range(8):
            a.next, b.next, sel.next = randrange(8), randrange(8), randrange(2)
            yield delay(10)
            print("%s %s %s %s" % (int(z), int(a), int(b), int(sel)))

    return mux_1, stimulus


def main():
    test_1 = test()
    test_1.run_sim()


if __name__ == '__main__':
    main()
