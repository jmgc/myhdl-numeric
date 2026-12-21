from myhdl import block, Signal, delay, always, now


@block
def ClkDriver(clk):

    halfPeriod = delay(10)

    @always(halfPeriod)
    def drive_clk():
        clk.next = not clk

    return drive_clk


@block
def HelloWorld(clk):

    @always(clk.posedge)
    def say_hello():
        print("%s Hello World!" % now())

    return say_hello


@block
def Greeting():

    clk = Signal(0)

    clkdriver_inst = ClkDriver(clk)
    hello_inst = HelloWorld(clk)

    return clkdriver_inst, hello_inst


inst = Greeting()
inst.run_sim(50)
