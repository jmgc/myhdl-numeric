from myhdl import block, Signal, delay, always_comb, instance, uintba, bin


@block
def bin2gray(B, G, width):
    """ Gray encoder.

    B -- input uintba signal, binary encoded
    G -- output uintba signal, gray encoded
    width -- bit width
    """

    @always_comb
    def logic():
        for i in range(width-1):
            G.next[i] = B[i+1] ^ B[i]
        G.next[width-1] = B[width-1]

    return logic


@block
def testBench(width):

    B = Signal(uintba(0, width))
    G = Signal(uintba(0, width))

    dut = bin2gray(B, G, width)

    @instance
    def stimulus():
        for i in range(2**width):
            B.next = uintba(i, width)
            yield delay(10)
            print("B: " + bin(B, width) + " | G: " + bin(G, width))

    return dut, stimulus


def main():
    tb = testBench(width=3)
    tb.run_sim()


if __name__ == '__main__':
    main()
