""" Cosimulate values wider than the old 4096-byte pipe buffers. """

import random
import unittest
from unittest import TestCase

from myhdl import Simulation, Signal, StopSimulation, delay, uintba

from bin2gray import bin2gray

random.seed(3)

# 18000 bits are 4500 hex digits: one value alone used to overflow the
# 4096-byte line the VPI modules and the Python side exchange
WIDTH = 18000


class TestWide(TestCase):

    def testWideValues(self):
        """ A wide value goes to the simulator and comes back whole """
        B = Signal(uintba(0, WIDTH))
        G = Signal(uintba(0, WIDTH))
        seen = []

        def stimulus():
            for i in range(4):
                b = random.getrandbits(WIDTH)
                B.next = uintba(b, WIDTH)
                yield delay(10)
                seen.append((int(G), b ^ (b >> 1)))
            raise StopSimulation

        sim = Simulation(bin2gray(B, G, WIDTH), stimulus())
        sim.run(quiet=1)
        self.assertEqual(len(seen), 4)
        for got, expected in seen:
            self.assertEqual(got, expected)


if __name__ == '__main__':
    unittest.main()
