""" A MyHDL design that uses an existing VHDL unit through vhdl_instance:
the scale block is a MyHDL model of vhdl/scale.vhd. In simulation the
model runs; in conversion the convertor instantiates the VHDL entity. """
from myhdl import always, block, fixmath, sfixba, Signal

FMATH = fixmath(fixmath.overflows.saturate, fixmath.roundings.round)


@block
def scale(clk, x, y):
    """ y <= x * 0.75, saturated and rounded to y's format. """

    @always(clk.posedge)
    def logic():
        y.next = (x * sfixba(0.75, 1, -2)).resize(y)

    return logic


# the convertor reads the entity header: names, and y is an out port
scale.vhdl_instance = dict(label='u_scale', source='vhdl/scale.vhd')


@block
def scaled_sum(clk, a, b, y):
    """ y <= (a + b) * 0.75, a register stage in MyHDL, then scale. """
    s = Signal(sfixba(0, 5, -4))

    @always(clk.posedge)
    def add():
        s.next = a + b

    u = scale(clk, s, y)
    return add, u


def signals():
    return dict(clk=Signal(bool(0)),
                a=Signal(sfixba(0, 4, -4)),
                b=Signal(sfixba(0, 4, -4)),
                y=Signal(sfixba(0, 4, -3, FMATH)))
