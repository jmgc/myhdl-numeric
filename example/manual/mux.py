from random import randrange

from myhdl import Signal, Simulation, delay, uintba


def mux(z, a, b, sel):
    """ Multiplexer.

    z -- mux output
    a, b -- data inputs
    sel -- control input: select a if asserted, otherwise b
    """
    while 1:
        yield a, b, sel
        if sel == 1:
            z.next = a
        else:
            z.next = b


def main():
    z, a, b = [Signal(uintba(0, 8)) for i in range(3)]
    sel = Signal(bool(0))

    MUX_1 = mux(z, a, b, sel)

    def test():
        print("z a b sel")
        for i in range(8):
            a.next, b.next, sel.next = randrange(8), randrange(8), randrange(2)
            yield delay(10)
            print("%s %s %s %s" % (int(z), int(a), int(b), int(sel)))

    Simulation(MUX_1, test()).run()


if __name__ == '__main__':
    main()
