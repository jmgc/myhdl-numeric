from random import randrange

from myhdl import (block, always, always_seq, instance, delay, Signal,
                   ResetSignal, StopSimulation, uintba)

ACTIVE_LOW, INACTIVE_HIGH = 0, 1


@block
def inc(count, enable, clock, reset):

    """ Incrementer with enable.

    count -- output
    enable -- control input, increment when 1
    clock -- clock input
    reset -- asynchronous reset input

    """

    @always_seq(clock.posedge, reset=reset)
    def logic():
        if enable:
            count.next = count + 1

    return logic


@block
def testbench():
    m = 3
    count = Signal(uintba(0, m))
    enable = Signal(bool(0))
    clock = Signal(bool(0))
    reset = ResetSignal(0, active=0, isasync=True)

    inc_1 = inc(count, enable, clock, reset)

    HALF_PERIOD = delay(10)

    @always(HALF_PERIOD)
    def clockGen():
        clock.next = not clock

    @instance
    def stimulus():
        reset.next = ACTIVE_LOW
        yield clock.negedge
        reset.next = INACTIVE_HIGH
        for i in range(20):
            enable.next = min(1, randrange(3))
            yield clock.negedge
        raise StopSimulation

    @instance
    def monitor():
        print("enable  count")
        yield reset.posedge
        while 1:
            yield clock.posedge
            yield delay(1)
            print("   %s      %s" % (int(enable), int(count)))

    return clockGen, stimulus, inc_1, monitor


def main():
    tb = testbench()
    tb.run_sim()

    # conversion
    m = 8

    count = Signal(uintba(0, m))
    enable = Signal(bool(0))
    clock = Signal(bool(0))
    reset = ResetSignal(0, active=0, isasync=True)

    inc_inst = inc(count, enable, clock, reset)
    inc_inst.convert(hdl='Verilog')
    inc_inst.convert(hdl='VHDL')


if __name__ == '__main__':
    main()
