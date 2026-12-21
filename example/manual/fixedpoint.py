"""A fixed-point FIR filter with sfixba.

The filter computes y[n] = c0*x[n] + c1*x[n-1] + c2*x[n-2] + c3*x[n-3]
on fixed-point samples. The products and the sum grow as in the VHDL
fixed_pkg, so no intermediate result overflows; only the output is
rounded and saturated to its format, by resize().

Run this file to simulate the filter and convert it to VHDL and Verilog.
"""

from myhdl import (block, always_seq, instance, Signal, ResetSignal, delay,
                   sfixba, StopSimulation)

# Formats: high is the number of integer bits (sign included), low the
# position of the last fraction bit. sfixba(0, 1, -11) holds -1 .. 1-2**-11.
X_FORMAT = sfixba(0, 1, -11)
Y_FORMAT = sfixba(0, 2, -11)
COEF_FORMAT = sfixba(0, 1, -11)


@block
def fir(y, x, clk, reset, coefs):
    """ 4-tap direct-form FIR filter.

    y -- output sample, sfixba signal
    x -- input sample, sfixba signal
    clk -- clock input
    reset -- reset input
    coefs -- four float coefficients

    """
    c0, c1, c2, c3 = [sfixba(c, COEF_FORMAT) for c in coefs]

    x1 = Signal(sfixba(0, x))
    x2 = Signal(sfixba(0, x))
    x3 = Signal(sfixba(0, x))

    @always_seq(clk.posedge, reset=reset)
    def logic():
        x1.next = x
        x2.next = x1
        x3.next = x2
        acc = c0 * x + c1 * x1 + c2 * x2 + c3 * x3
        y.next = acc.resize(y)

    return logic


COEFS = (0.125, 0.375, 0.375, 0.125)
SAMPLES = (0.5, -0.25, 0.999, -1.0, 0.3, 0.0, 0.7071, -0.7071,
           0.125, 0.875, -0.5, 0.25)


@block
def fir_bench(samples=SAMPLES):
    """Drives the filter and prints each output sample."""
    y = Signal(sfixba(0, Y_FORMAT))
    x = Signal(sfixba(0, X_FORMAT))
    clk = Signal(bool(0))
    reset = ResetSignal(1, active=1, isasync=False)

    dut = fir(y, x, clk, reset, COEFS)

    @instance
    def clock():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        yield clk.negedge
        reset.next = 0
        for s in samples:
            x.next = sfixba(s, X_FORMAT)
            yield clk.negedge
            print(y)
        for _ in range(4):
            x.next = sfixba(0, X_FORMAT)
            yield clk.negedge
            print(y)
        raise StopSimulation()

    return dut, clock, stimulus


if __name__ == '__main__':
    fir_bench().run_sim()

    y = Signal(sfixba(0, Y_FORMAT))
    x = Signal(sfixba(0, X_FORMAT))
    clk = Signal(bool(0))
    reset = ResetSignal(1, active=1, isasync=False)
    fir(y, x, clk, reset, COEFS).convert(hdl='VHDL')
    fir(y, x, clk, reset, COEFS).convert(hdl='Verilog')
