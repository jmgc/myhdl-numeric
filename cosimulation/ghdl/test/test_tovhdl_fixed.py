""" A fixed-point design converted with toVHDL and cosimulated in GHDL,
checked against the same design simulated in MyHDL. """
import os
import random
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, 'tovhdl'), HERE]

from myhdl import (Simulation, StopSimulation, delay, instance, sfixba,
                   sintba, toVHDL)

import _ghdl
from fixmac import fixmac, signals

random.seed(5)


class TestToVHDLFixed(unittest.TestCase):

    def test_fixmac(self):
        out = os.path.join(_ghdl.WORK, 'tovhdl', 'fixmac')
        os.makedirs(out, exist_ok=True)
        toVHDL.directory = out
        try:
            toVHDL(fixmac, **signals())
        finally:
            toVHDL.directory = None
        sources = sorted(os.path.join(out, f) for f in os.listdir(out)
                         if f.startswith('pck_')) + \
            [os.path.join(out, 'fixmac.vhd')]

        ref = signals()                       # MyHDL model
        dut = signals()                       # converted VHDL in GHDL
        for name in ('a', 'b', 'k'):          # same inputs for both
            dut[name] = ref[name]
        dut['clk'] = ref['clk']

        model = fixmac(**ref)
        cosim = _ghdl.ghdl_cosim('fixmac', sources=sources, **dut)

        @instance
        def stim():
            clk = ref['clk']
            for _ in range(300):
                ref['a'].next = sfixba(random.randrange(-128, 128) / 16, 4, -4)
                ref['b'].next = sfixba(random.randrange(-128, 128) / 16, 4, -4)
                ref['k'].next = sintba(random.randrange(-127, 128), 8)
                yield delay(5)
                clk.next = 1
                yield delay(5)
                clk.next = 0
                yield delay(1)
                for name in ('s', 'p', 'nk'):
                    self.assertEqual(float(dut[name]), float(ref[name]),
                                     name)
            raise StopSimulation

        Simulation(model, cosim, stim).run(quiet=1)


if __name__ == '__main__':
    unittest.main()
