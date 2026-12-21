from myhdl import block, always, Signal, uintba


@block
def inc_comb(next_count, count, n):

    @always(count)
    def logic():
        # do nothing here
        pass

    next_count.driven = "wire"

    return logic


inc_comb.verilog_code =\
"""
assign $next_count = ($count + 1) % $n;
"""

inc_comb.vhdl_code =\
"""
$next_count <= ($count + 1) mod $n;
"""


def main():
    m = 8
    n = 2 ** m
    next_count = Signal(uintba(0, m))
    count = Signal(uintba(0, m))

    inc_comb_inst = inc_comb(next_count, count, n)

    inc_comb_inst.convert(hdl='Verilog')
    inc_comb_inst.convert(hdl='VHDL')


if __name__ == '__main__':
    main()
