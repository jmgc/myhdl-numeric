from myhdl import block, Signal, always_comb, uintba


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


def main():
    width = 8

    B = Signal(uintba(0, width))
    G = Signal(uintba(0, width))

    bin2gray_inst = bin2gray(B, G, width)

    bin2gray_inst.convert(hdl='Verilog')
    bin2gray_inst.convert(hdl='VHDL')


if __name__ == '__main__':
    main()
