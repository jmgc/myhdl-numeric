""" The fixmac design converted with toVHDL and cosimulated, checked
cycle by cycle against the same design simulated in MyHDL. The backend
supplies fixmac_vhdl(), which converts fixmac and cosimulates it. """
import random
import unittest

from myhdl import (Simulation, StopSimulation, delay, instance, sfixba,
                   sintba)

from _tovhdl import myhdl_design
from fixmac_vhdl import fixmac_vhdl

random.seed(5)


class TestFixMac(unittest.TestCase):

    def test_fixmac(self):
        signals = myhdl_design('fixmac', 'signals')
        ref = signals()                       # MyHDL model
        dut = signals()                       # converted VHDL
        for name in ('clk', 'a', 'b', 'k'):   # same inputs for both
            dut[name] = ref[name]

        model = myhdl_design('fixmac')(**ref)
        cosim = fixmac_vhdl(**dut)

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
