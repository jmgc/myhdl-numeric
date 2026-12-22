from _questa import questa_cosim

def inc(count, enable, clock, reset, n):
    return questa_cosim('inc', dict(enable=enable, clock=clock, reset=reset),
                        dict(count=count), generics={'n': n},
                        widths={'count': 16})
