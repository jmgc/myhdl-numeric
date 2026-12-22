""" Fixed-point and signed ports through cosimulation of vhdl/fixadd.vhd:
y = a + b (sfixed), sy = -sa (signed). The backend supplies fixadd(). """
import random
import unittest

from myhdl import Simulation, Signal, delay, sfixba, sintba, StopSimulation

from fixadd import fixadd

random.seed(3)


class TestFixAdd(unittest.TestCase):

    def test_add_and_negate(self):
        a = Signal(sfixba(0, 4, -4))
        b = Signal(sfixba(0, 4, -4))
        y = Signal(sfixba(0, 5, -4))
        sa = Signal(sintba(0, 8))
        sy = Signal(sintba(0, 8))
        dut = fixadd(a=a, b=b, y=y, sa=sa, sy=sy)

        def stim():
            for _ in range(200):
                ra = random.randrange(-128, 128) / 16
                rb = random.randrange(-128, 128) / 16
                rs = random.randrange(-127, 128)
                a.next = sfixba(ra, 4, -4)
                b.next = sfixba(rb, 4, -4)
                sa.next = sintba(rs, 8)
                yield delay(10)
                self.assertEqual(float(y), ra + rb)
                self.assertEqual(int(sy), -rs)
            raise StopSimulation

        Simulation(dut, stim()).run(quiet=1)


if __name__ == '__main__':
    unittest.main()
