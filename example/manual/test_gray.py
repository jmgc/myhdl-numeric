import unittest
from unittest import TestCase

from myhdl import block, instance, Signal, delay, uintba, bin

from bin2gray import bin2gray

MAX_WIDTH = 11

def nextLn(Ln):
    """ Return Gray code Ln+1, given Ln. """
    Ln0 = ['0' + codeword for codeword in Ln]
    Ln1 = ['1' + codeword for codeword in Ln]
    Ln1.reverse()
    return Ln0 + Ln1

## def bin2gray(B, G, width):
##     while 1:
##         yield B
##         G.next = B[0]

class TestOriginalGrayCode(TestCase):

    def testOriginalGrayCode(self):

        """ Check that the code is an original Gray code """

        Rn = []

        @block
        def bench(B, G, n):
            dut = bin2gray(B, G, n)

            @instance
            def stimulus():
                for i in range(2**n):
                    B.next = i
                    yield delay(10)
                    Rn.append(bin(G, width=n))

            return dut, stimulus

        Ln = ['0', '1'] # n == 1
        for n in range(2, MAX_WIDTH):
            Ln = nextLn(Ln)
            del Rn[:]
            B = Signal(uintba(0, n))
            G = Signal(uintba(0, n))
            bench(B, G, n).run_sim(quiet=1)
            self.assertEqual(Ln, Rn)


class TestGrayCodeProperties(TestCase):

    def testSingleBitChange(self):

        """ Check that only one bit changes in successive codewords """

        @block
        def bench(B, G, G_Z, width):
            dut = bin2gray(B, G, width)

            @instance
            def check():
                B.next = 0
                yield delay(10)
                for i in range(1, 2**width):
                    G_Z.next = G
                    B.next = i
                    yield delay(10)
                    diffcode = bin(G ^ G_Z)
                    self.assertEqual(diffcode.count('1'), 1)

            return dut, check

        for width in range(1, MAX_WIDTH):
            B = Signal(uintba(0, width))
            G = Signal(uintba(0, width))
            G_Z = Signal(uintba(0, width))
            bench(B, G, G_Z, width).run_sim(quiet=1)


    def testUniqueCodeWords(self):

        """ Check that all codewords occur exactly once """

        @block
        def bench(B, G, width):
            dut = bin2gray(B, G, width)

            @instance
            def check():
                actual = []
                for i in range(2**width):
                    B.next = i
                    yield delay(10)
                    actual.append(int(G))
                actual.sort()
                expected = list(range(2**width))
                self.assertEqual(actual, expected)

            return dut, check

        for width in range(1, MAX_WIDTH):
            B = Signal(uintba(0, width))
            G = Signal(uintba(0, width))
            bench(B, G, width).run_sim(quiet=1)


if __name__ == '__main__':
    unittest.main()















