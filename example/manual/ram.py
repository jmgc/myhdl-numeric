from myhdl import block, always, always_comb, Signal, uintba


@block
def ram(dout, din, addr, we, clk, depth=128):
    """  Ram model """

    mem = [Signal(uintba(0, 8)) for i in range(depth)]

    @always(clk.posedge)
    def write():
        if we:
            mem[addr].next = din

    @always_comb
    def read():
        dout.next = mem[addr]

    return write, read


def main():
    dout = Signal(uintba(0, 8))
    din = Signal(uintba(0, 8))
    addr = Signal(uintba(0, 7))
    we = Signal(bool(0))
    clk = Signal(bool(0))

    ram_inst = ram(dout, din, addr, we, clk)

    ram_inst.convert(hdl='Verilog', name='ram_1')
    ram_inst.convert(hdl='VHDL')


if __name__ == '__main__':
    main()
