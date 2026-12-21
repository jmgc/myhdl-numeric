from myhdl import block, Signal, always, ResetSignal, uintba

from bin2gray2 import bin2gray
from inc import inc


@block
def gray_inc(graycnt, enable, clock, reset, width):

    bincnt = Signal(uintba(0, width))

    inc_1 = inc(bincnt, enable, clock, reset)
    bin2gray_1 = bin2gray(B=bincnt, G=graycnt, width=width)

    return inc_1, bin2gray_1


@block
def gray_inc_reg(graycnt, enable, clock, reset, width):

    graycnt_comb = Signal(uintba(0, width))

    gray_inc_1 = gray_inc(graycnt_comb, enable, clock, reset, width)

    @always(clock.posedge)
    def reg_1():
        graycnt.next = graycnt_comb

    return gray_inc_1, reg_1


def main():
    width = 8
    graycnt = Signal(uintba(0, width))
    enable = Signal(bool())
    clock = Signal(bool())
    reset = ResetSignal(0, active=0, isasync=True)

    gray_inc_reg_inst = gray_inc_reg(graycnt, enable, clock, reset, width)

    gray_inc_reg_inst.convert(hdl='Verilog')
    gray_inc_reg_inst.convert(hdl='VHDL')


if __name__ == '__main__':
    main()
