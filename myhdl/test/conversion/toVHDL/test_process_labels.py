"""A process is labelled with its generator's name. VHDL ignores case, and a
label hides any subprogram of the same name made visible by a use clause, so
a generator called write would hide std.textio's write, which the converted
print calls (issue 122). Such labels get a _PROC suffix."""

import os

from myhdl import block, instance, delay, Signal, uintba, toVHDL
from myhdl.conversion import verify


@block
def clashing_names(count):

    @instance
    def write():
        count.next = 3
        yield delay(10)
        print(int(count))

    @instance
    def resize():
        yield delay(20)
        print(int(count) + 1)

    @instance
    def now():
        yield delay(30)
        print(int(count) + 2)

    return write, resize, now


@block
def tb_clashing_names():
    count = Signal(uintba(0, 4))
    return clashing_names(count)


def test_labels_do_not_hide_library_names():
    count = Signal(uintba(0, 4))
    inst = clashing_names(count)
    inst.convert(hdl='VHDL', name='clashing_names_labels')
    with open('clashing_names_labels.vhd') as f:
        text = f.read()
    os.remove('clashing_names_labels.vhd')
    for name in ('WRITE', 'RESIZE', 'NOW'):
        assert '%s: process' % name not in text
        assert '%s_PROC: process' % name in text


def test_clashing_names_simulate():
    assert verify(tb_clashing_names()) == 0
