'''
Created on 21 dec. 2024

@author: josy
'''

import pytest

from myhdl import toVHDL, toVerilog
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')

from myhdl import HdlClass, block, Signal, always_comb


class Minimal(HdlClass):
    ''' a minimal class design to exercise/debug the conversion flow '''

    def __init__(self, Sigin, SigOut=None):
        self.Sigin = Sigin
        self.SigOut = SigOut if SigOut is not None else Sigin.duplicate()

    @block(skipname=True)
    def hdl(self):

        @always_comb
        def comb():
            self.SigOut.next = ~self.Sigin

        return self.hdlinstances()




def _entity_ports(filename, entity):
    with open(filename) as f:
        text = f.read()
    start = text.index("entity %s is" % entity)
    return text[start:text.index("end entity %s;" % entity, start)]


def test_minimal_convert():
    Sigin = Signal(bool(0))
    dfc = Minimal(Sigin)
    dfc.convert(hdl='VHDL', name='minimal')
    dfc.convert(hdl='Verilog', name='minimal')
    ports = _entity_ports('minimal.vhd', 'Minimal')
    assert 'Sigin: in std_logic' in ports
    assert 'SigOut: out std_logic' in ports


def test_minimal_analyze():
    Sigin = Signal(bool(0))
    dfc = Minimal(Sigin)
    dfc.convert(hdl='VHDL', name='minimal')
    toVHDL.name = toVerilog.name = 'minimal'
    assert dfc._hdlb.analyze_convert() == 0


if __name__ == '__main__':
    if 0:
        Sigin = Signal(bool(0))
        SigOut = Signal(bool(0))

        # dfc = Minimal(Sigin, SigOut)
        dfc = Minimal(Sigin)
        dfc.convert(hdl='Verilog', name='Minimal')
        dfc.convert(hdl='VHDL', name='Minimal')

    else:

        def convert():
            Sigin = Signal(bool(0))
            SigOut = Signal(bool(0))

            dfc = Minimal(Sigin)
            dfc.convert(hdl='VHDL', name='Minimal')
            dfc.convert(hdl='Verilog', name='Minimal')

        convert()
