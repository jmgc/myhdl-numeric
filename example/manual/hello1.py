from myhdl import block, delay, always, now


@block
def HelloWorld():

    interval = delay(10)

    @always(interval)
    def say_hello():
        print("%s Hello World!" % now())

    return say_hello


inst = HelloWorld()
inst.run_sim(30)
