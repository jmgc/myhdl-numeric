""" A design that uses an existing VHDL unit through vhdl_instance:
scaled_sum is converted with toVHDL, its scale block becomes an instance of
the hand-written vhdl/scale.vhd, and the result is cosimulated against the
MyHDL model (in which scale runs as a MyHDL block). The backend supplies
scaled_sum_vhdl(). """
import random
import unittest

from myhdl import Simulation, StopSimulation, delay, instance, sfixba

from _tovhdl import myhdl_design
from scaled_sum_vhdl import scaled_sum_vhdl

random.seed(7)


class TestScaledSum(unittest.TestCase):

    def test_scaled_sum(self):
        signals = myhdl_design('scaled_sum', 'signals')
        ref = signals()                       # MyHDL model
        dut = signals()                       # converted VHDL + scale.vhd
        for name in ('clk', 'a', 'b'):        # same inputs for both
            dut[name] = ref[name]

        model = myhdl_design('scaled_sum')(**ref)
        cosim = scaled_sum_vhdl(**dut)
        seen = set()

        @instance
        def stim():
            clk = ref['clk']
            for _ in range(500):
                ref['a'].next = sfixba(random.randrange(-128, 128) / 16, 4, -4)
                ref['b'].next = sfixba(random.randrange(-128, 128) / 16, 4, -4)
                yield delay(5)
                clk.next = 1
                yield delay(5)
                clk.next = 0
                yield delay(1)
                self.assertEqual(float(dut['y']), float(ref['y']))
                seen.add(float(ref['y']))
            raise StopSimulation

        Simulation(model, cosim, stim).run(quiet=1)
        # the comparison covered both saturation limits and many values
        self.assertIn(-8.0, seen)
        self.assertIn(7.875, seen)
        self.assertGreater(len(seen), 50)


if __name__ == '__main__':
    unittest.main()
