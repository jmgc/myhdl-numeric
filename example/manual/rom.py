from myhdl import block, always_comb, Signal, uintba

CONTENT = (17, 134, 52, 9)


@block
def rom(dout, addr, CONTENT):
    """ ROM model """

    @always_comb
    def read():
        dout.next = CONTENT[int(addr)]

    return read


def main():
    dout = Signal(uintba(0, 8))
    addr = Signal(uintba(0, 4))

    rom_inst = rom(dout, addr, CONTENT)

    rom_inst.convert(hdl='Verilog')
    rom_inst.convert(hdl='VHDL')


if __name__ == '__main__':
    main()
