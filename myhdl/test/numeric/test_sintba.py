#  This file is part of the myhdl_numeric library, a Python package for using
#  Python as a Hardware Description Language. It is fully based on the
#  MyHDL test files written by Jan Decaluwe:
#
#  Copyright (C) 2015 Jase M. Gomez
#
#  The myhdl_numeric library is free software; you can redistribute it and/or
#  modify it under the terms of the GNU Lesser General Public License as
#  published by the Free Software Foundation; either version 2.1 of the
#  License, or (at your option) any later version.
#
#  This library is distributed in the hope that it will be useful, but
#  WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
#  Lesser General Public License for more details.

#  You should have received a copy of the GNU Lesser General Public
#  License along with this library; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA 02111-1307 USA

""" Run the sintba unit tests. """



import sys

import unittest
from unittest import TestCase
import random
from random import randrange
random.seed(2)  # random, but deterministic
maxint = sys.maxsize
import operator
from copy import copy, deepcopy

import pytest

from myhdl import Signal, bitarray, sintba, uintba

import warnings

def wrap(val, format):
    high = format.high - format.low - 1
    val = val.__index__()
    lim = 1 << high
    if val & lim:
        tmp = int(-1)
    else:
        tmp = int(0)
    wrap = lim - 1
    val &= wrap
    tmp &= ~wrap
    return tmp | val

def resize(val, format):
    high = format.high - format.low - 1
    val = val.__index__()
    lim = int(1) << high
    if val & lim:
        tmp = int(-1)
    else:
        tmp = int(0)
    wrap = lim - 1
    val &= wrap
    tmp &= ~wrap
    return tmp | val

def divide(l, r):
    neg_quot = False

    if r < 0:
        r = -r
        neg_quot = True
    if l < 0:
        l = -l
        neg_quot = not neg_quot

    division = l // r

    if neg_quot:
        division = -division

    return division


class TestIntBaInit(TestCase):
    def testDefaultValue(self):
        warnings.filterwarnings('error')
        self.assertEqual(sintba(), 0)
        warnings.resetwarnings()

    def testValue(self):
        x = sintba(0, 5)
        y = int(x.max) - 1
        x = sintba(y, x.high)
        self.assertTrue(isinstance(x, sintba))
        self.assertEqual(y, x)
        y += 1
        # an int that does not fit warns, as with uintba, and wraps
        with self.assertWarns(RuntimeWarning):
            x = sintba(y, x.high)
        self.assertTrue(isinstance(x, sintba))
        self.assertNotEqual(x, y)
        y = int(x.min)
        x = sintba(y, x.high)
        self.assertTrue(isinstance(x, sintba))
        self.assertEqual(y, x)
        y -= 1
        with self.assertWarns(RuntimeWarning):
            x = sintba(y, x.high)
        self.assertTrue(isinstance(x, sintba))
        self.assertNotEqual(x, y)


def getItem(s, i):
    ext = '0' * (i - len(s) + 1)
    exts = ext + s
    si = len(exts) - 1 - i
    return exts[si]


def getSlice(s, i, j):
    ext = '0' * (i - len(s) + 1)
    exts = ext + s
    si = len(exts) - i
    sj = len(exts) - j
    return exts[si:sj]


def getSliceLeftOpen(s, j):
    ext = '0' * (j - len(s) + 1)
    exts = ext + s
    if j:
        return exts[:-j]
    else:
        return exts


def setItem(s, i, val):
    ext = '0' * (i - len(s) + 1)
    exts = ext + s
    si = len(exts) - 1 - i
    return exts[:si] + val + exts[si + 1:]


def setSlice(s, i, j, val):
    ext = '0' * (i - len(s) + 1)
    exts = ext + s
    si = len(exts) - i
    sj = len(exts) - j
    return exts[:si] + val[si - sj:] + exts[sj:]


def setSliceLeftOpen(s, j, val):
    return setSlice(s, len(s), j, val)


class TestSIntBaIndexing(TestCase):

    def seqsSetup(self):
        seqs = ["0", "1", "000", "111", "010001", "110010010",
                "011010001110010"]
        seqs.extend(["0101010101", "1010101010", "00000000000",
                     "11111111111111"])
        seqs.append("11100101001001101000101011011101001101")
        seqs.append("00101011101001011111010100010100100101010001001")
        self.seqs = seqs
        seqv = ["0", "1", "10", "101", "1111", "1010"]
        seqv.extend(["11001", "00111010", "100111100"])
        seqv.append("0110101001111010101110011010011")
        seqv.append("1101101010101101010101011001101101001100110011")
        self.seqv = seqv

    def testGetItem(self):
        warnings.filterwarnings('error')
        self.seqsSetup()
        for s in self.seqs:
            n = int(s, 2)
            ba = sintba(n, 128, 0)
            bai = sintba(~n, 128, 0)
            for i in range(len(s) + 20):
                ref = int(getItem(s, i), 2)
                res = ba[i]
                resi = bai[i]
                self.assertEqual(res, ref)
                self.assertEqual(type(res), bool)
                self.assertEqual(resi, ref ^ 1)
                self.assertEqual(type(resi), bool)
        warnings.resetwarnings()

    def testGetSlice(self):
        warnings.filterwarnings('error')
        self.seqsSetup()
        for s in self.seqs:
            n = int(s, 2)
            ba = sintba(n, 128, 0)
            bai = sintba(~n, 128, 0)
            for i in range(1, len(s) + 20):
                for j in range(0, i):
                    try:
                        res = ba[i:j]
                        resi = bai[i:j]
                    except RuntimeWarning:
                        self.assertTrue(i <= j)
                        continue
                    ref = int(getSlice(s, i, j), 2)
                    self.assertEqual(res, wrap(ref, res))
                    self.assertEqual(type(res), sintba)
                    self.assertEqual(resi, wrap(~ref, res))
                    self.assertEqual(type(resi), sintba)
        warnings.resetwarnings()

    def testGetSliceLeftOpen(self):
        warnings.filterwarnings('error')
        self.seqsSetup()
        for s in self.seqs:
            n = int(s, 2)
            ba = sintba(n, len(s) + 1)
            bai = sintba(~n, len(s) + 1)
            for j in range(0, len(s)):
                res = ba[:j]
                resi = bai[:j]
                ref = int(getSliceLeftOpen(s, j), 2)
                self.assertEqual(res, ref)
                self.assertEqual(type(res), sintba)
                self.assertEqual(resi + ref, -1)
                self.assertEqual(type(res), sintba)
        warnings.resetwarnings()

    def testSetItem(self):
        warnings.filterwarnings('error')
        self.seqsSetup()
        for s in self.seqs:
            n = int(s, 2)
            for it in (int, sintba):
                for i in range(len(s) + 20):
                    # print i
                    ba0 = sintba(n, 128)
                    ba1 = sintba(n, 128)
                    ba0i = sintba(~n, 128)
                    ba1i = sintba(~n, 128)
                    ba0[i] = it(0)
                    ba1[i] = it(1)
                    ba0i[i] = it(0)
                    ba1i[i] = it(1)
                    ref0 = int(setItem(s, i, '0'), 2)
                    ref1 = int(setItem(s, i, '1'), 2)
                    ref0i = ~int(setItem(s, i, '1'), 2)
                    ref1i = ~int(setItem(s, i, '0'), 2)
                    self.assertEqual(ba0, ref0)
                    self.assertEqual(ba1, ref1)
                    self.assertEqual(ba0i, ref0i)
                    self.assertEqual(ba1i, ref1i)
        warnings.resetwarnings()

    def testSetSlice(self):
        warnings.filterwarnings('error')
        self.seqsSetup()
        toggle = 0
        for s in self.seqs:
            n = int(s, 2)
            for i in range(1, len(s) + 5):
                for j in range(0, i):
                    for v in self.seqv:
                        ext = '0' * (i - j - len(v))
                        extv = ext + v
                        ba = sintba(n, 128)
                        val = int(v, 2)
                        toggle ^= 1
                        if toggle:
                            val = sintba(val)
                        try:
                            ba[i:j] = val
                        except RuntimeWarning:
                            if isinstance(val, int):
                                self.assertTrue((val.bit_length() > (i - j)) \
                                                or ((-1 - val).bit_length() > \
                                                    (i - j)))
                            else:
                                self.assertTrue((len(val) != (i - j)) or \
                                                (len(-1 - val) != (i - j)))
                            continue
                        else:
                            ref = int(setSlice(s, i, j, extv), 2)
                            self.assertEqual(ba, ref)
        warnings.resetwarnings()

    def testSetSliceLeftOpen(self):
        warnings.filterwarnings('error')
        self.seqsSetup()
        toggle = 0
        for s in self.seqs:
            n = int(s, 2)
            for j in range(0, len(s)):
                for v in self.seqv:
                    ba = sintba(bitarray(n, len(s), 0))
                    bai = ~ba
                    val = int(v, 2)
                    toggle ^= 1
                    if toggle:
                        val = sintba(val)
                    try:
                        ba[:j] = val
                        bai[:j] = -1 - val
                    except RuntimeWarning:
                        if isinstance(val, int):
                            self.assertTrue((val.bit_length() > \
                                             (len(ba) - j)) or \
                                            ((-1-val).bit_length() > \
                                             (len(bai) - j - 1)))
                        else:
                            self.assertTrue((len(val) != (len(ba) - j)) or \
                                            (len(-1-val) != (len(bai) - j)))
                    else:
                        ref = int(setSliceLeftOpen(s, j, v), 2)
                        self.assertEqual(ba, wrap(ref, ba))
                        refi = ~int(setSliceLeftOpen(s, j, v), 2)
                        self.assertEqual(bai, wrap(refi, bai))
        warnings.resetwarnings()


class TestSIntBaAsInt(TestCase):

    def seqSetup(self, imin, imax, jmin=0, jmax=None):
        seqi = [imin, imin, 12, 34]
        seqj = [jmin, 12  , jmin, 34]
        if not imax and not jmax:
            l = 2222222222222222222222222222
            seqi.append(l)
            seqj.append(l)
        # first some smaller ints
        for _ in range(100):
            ifirstmax = jfirstmax = 100000
            if imax:
                ifirstmax = min(imax, ifirstmax)
            if jmax:
                jfirstmax = min(jmax, jfirstmax)
            i = randrange(imin, ifirstmax)
            j = randrange(jmin, jfirstmax)
            seqi.append(i)
            seqj.append(j)
        # then some potentially longs
        for _ in range(100):
            if not imax:
                i = randrange(maxint) + randrange(maxint)
            else:
                i = randrange(imin, imax)
            if not jmax:
                j = randrange(maxint) + randrange(maxint)
            else:
                j = randrange(jmin, jmax)
            seqi.append(i)
            seqj.append(j)
        self.seqi = seqi
        self.seqj = seqj

    def binaryCheck(self, op, imin=0, imax=None, jmin=0, jmax=None):
        warnings.filterwarnings('error')
        self.seqSetup(imin=imin, imax=imax, jmin=jmin, jmax=jmax)
        if op is operator.floordiv:
            op_ = divide
        else:
            op_ = op
        for i, j in zip(self.seqi, self.seqj):
            bi = sintba(int(i), 128)
            bj = sintba(j, 128)
            ref = op_(int(i), j)
            try:
                try:
                    r1 = op(bi, j)
                    r2 = op(int(i), bj)
                    self.assertEqual(type(r1), sintba)
                    self.assertEqual(type(r2), sintba)
                    self.assertEqual(r1, wrap(ref, r1),
                                     "Different results "\
                                     "{0}, {1}, {2}".format(r1, wrap(ref, r1),
                                                         op))
                    self.assertEqual(r2, wrap(ref, r2),
                                     "Different results "\
                                     "{0}, {1}, {2}".format(r2, wrap(ref, r2),
                                                         op))
                except TypeError:
                    self.assertTrue(op in (operator.truediv,
                                           operator.pow,
                                           operator.and_, operator.or_,
                                           operator.xor))
                else:
                    r3 = op(bi, bj)
                    self.assertEqual(type(r3), sintba)
                    self.assertEqual(r3, wrap(ref, r3),
                                     "Different results " \
                                     "{0}, {1}, {2}".format(r3, wrap(ref, r3),
                                                         op))
            except TypeError:
                self.assertTrue(op in (operator.truediv, operator.pow))
        warnings.resetwarnings()

    def augmentedAssignCheck(self, op, imin=0, imax=None, jmin=0, jmax=None):
        warnings.filterwarnings('error')
        self.seqSetup(imin=imin, imax=imax, jmin=jmin, jmax=jmax)
        if op is operator.ifloordiv:
            op_ = divide
        else:
            op_ = op
        for i, j in zip(self.seqi, self.seqj):
            bj = sintba(j, 128)
            ref = int(i)
            ref = op_(ref, j)
            r1 = bi1 = sintba(int(i), 128)
            try:
                try:
                    r1 = op(r1, j)
                    r2 = int(i)
                    r2 = op(r2, bj)
                    self.assertEqual(type(r1), sintba)
                    self.assertEqual(r1, resize(ref, r1))
                    self.assertTrue(r1 is bi1)
                    self.assertEqual(type(r2), sintba)
                    self.assertEqual(r2, resize(ref, r2))
                except TypeError:
                    self.assertTrue(op in (operator.iand, operator.ior,
                                           operator.ixor,
                                           operator.truediv, operator.itruediv,
                                           operator.pow, operator.ipow))
                else:
                    r3 = bi3 = sintba(int(i), 128)
                    r3 = op(r3, bj)
                    self.assertEqual(type(r3), sintba)
                    self.assertEqual(r3, resize(ref, r3))
                    self.assertTrue(r3 is bi3)
            except RuntimeWarning:
                self.assertTrue(len(r3) != len(bj))
            except TypeError:
                self.assertTrue(op in (operator.truediv, operator.itruediv,
                                    operator.pow, operator.ipow))
        warnings.resetwarnings()

    def unaryCheck(self, op, imin=0, imax=None):
        warnings.filterwarnings('error')
        self.seqSetup(imin=imin, imax=imax)
        for i in self.seqi:
            bi = sintba(i)
            ref = op(i)
            r1 = op(bi)
            self.assertEqual(type(r1), sintba)
            self.assertEqual(r1, ref)
        warnings.resetwarnings()

    def conversionCheck(self, op, imin=0, imax=None):
        warnings.filterwarnings('error')
        self.seqSetup(imin=imin, imax=imax)
        for i in self.seqi:
            bi = sintba(i)
            ref = op(int(i))
            r1 = op(bi)
            self.assertEqual(type(r1), type(ref))
            self.assertEqual(r1, ref)
        warnings.resetwarnings()

    def comparisonCheck(self, op, imin=0, imax=None, jmin=0, jmax=None):
        #warnings.filterwarnings('error')
        self.seqSetup(imin=imin, imax=imax, jmin=jmin, jmax=jmax)
        for i, j in zip(self.seqi, self.seqj):
            bi = sintba(i)
            bj = sintba(j)
            r1 = op(bi, j)
            #ref1 = op(bi, wrap(j, bi))
            ref1 = op(bi, j)
            r2 = op(i, bj)
            #ref2 = op(wrap(i, bj), bj)
            ref2 = op(i, bj)
            r3 = op(bi, bj)
            #ref3 = op(i, j)
            ref3 = op(i, j)
            self.assertEqual(r1, ref1)
            self.assertEqual(r2, ref2)
            self.assertEqual(r3, ref3)
        #warnings.resetwarnings()

    def testAdd(self):
        self.binaryCheck(operator.add)

    def testSub(self):
        self.binaryCheck(operator.sub)

    def testMul(self):
        self.binaryCheck(operator.mul)  # XXX doesn't work for long i???

    def testDiv(self):
        self.binaryCheck(operator.truediv, jmin=1)

    def testFloorDiv(self):
        self.binaryCheck(operator.floordiv, imin=-512, imax=512,
                             jmin=1, jmax=512)
        self.binaryCheck(operator.floordiv, imin=-512, imax=512,
                             jmin=-512, jmax=-1)

    def testMod(self):
        self.binaryCheck(operator.mod, imin=-512, imax=512,
                             jmin=1, jmax=512)
        self.binaryCheck(operator.mod, imin=-512, imax=512,
                             jmin=-512, jmax=-1)

    def testPow(self):
        self.binaryCheck(operator.pow, jmax=64)

    def testLShift(self):
        self.binaryCheck(operator.lshift, jmax=256)

    def testRShift(self):
        self.binaryCheck(operator.rshift, jmax=256)

    def testAnd(self):
        self.binaryCheck(operator.and_)

    def testOr(self):
        self.binaryCheck(operator.or_)

    def testXor(self):
        self.binaryCheck(operator.xor)

    def testIAdd(self):
        self.augmentedAssignCheck(operator.iadd)

    def testISub(self):
        self.augmentedAssignCheck(operator.isub)

    def testIMul(self):
        self.augmentedAssignCheck(operator.imul)  # XXX doesn't work for long i???

    def testIFloorDiv(self):
        self.augmentedAssignCheck(operator.ifloordiv, imin=-512, imax=512,
                                      jmin=1, jmax=512)
        self.augmentedAssignCheck(operator.ifloordiv, imin=-512, imax=512,
                                      jmin=-512, jmax=-1)

    def testIMod(self):
        self.augmentedAssignCheck(operator.imod, imin=-512, imax=512,
                                      jmin=1, jmax=512)
        self.augmentedAssignCheck(operator.imod, imin=-512, imax=512,
                                      jmin=-512, jmax=-1)

    def testIPow(self):
        self.augmentedAssignCheck(operator.ipow, jmax=64)

    def testIAnd(self):
        self.augmentedAssignCheck(operator.iand)

    def testIOr(self):
        self.augmentedAssignCheck(operator.ior)

    def testIXor(self):
        self.augmentedAssignCheck(operator.ixor)

    def testILShift(self):
        self.augmentedAssignCheck(operator.ilshift, jmax=64)

    def testIRShift(self):
        self.augmentedAssignCheck(operator.irshift, jmax=64)

    def testNeg(self):
        self.unaryCheck(operator.neg)

    def testPos(self):
        self.unaryCheck(operator.pos)

    def testAbs(self):
        self.unaryCheck(operator.abs)

    def testInvert(self):
        self.unaryCheck(operator.inv)

    def testInt(self):
        self.conversionCheck(int)

    def testFloat(self):
        self.conversionCheck(float)

    # XXX __complex__ seems redundant ??? (complex() works as such?)

    def testOct(self):
        self.conversionCheck(oct)

    def testHex(self):
        self.conversionCheck(hex)

    def testLt(self):
        self.comparisonCheck(operator.lt)

    def testLe(self):
        self.comparisonCheck(operator.le)

    def testGt(self):
        self.comparisonCheck(operator.gt)

    def testGe(self):
        self.comparisonCheck(operator.ge)

    def testEq(self):
        self.comparisonCheck(operator.eq)

    def testNe(self):
        self.comparisonCheck(operator.ne)


class TestSIntBaBounds(TestCase):

    def testConstructor(self):
        warnings.filterwarnings('error')
        self.assertEqual(sintba(40, high=54), 40)
        self.assertEqual(sintba(-25, high=16), -25)
        try:
            self.assertTrue(sintba(40, high=3) != 40)
        except RuntimeWarning:
            pass
        else:
            self.fail()
        try:
            self.assertTrue(sintba(-25, high=3) != -25)
        except RuntimeWarning:
            pass
        else:
            self.fail()
        warnings.resetwarnings()

    def testSliceAssign(self):
        warnings.filterwarnings('error')
        a = sintba(high=10)
        for i in (0, 2, 13, 31):
            for k in (6, 9, 10):
                a[:] = 0
                a[k:] = i
                self.assertEqual(a, i & ((1 << len(a)) - 1))
        for i in (32, 63, 74, 116, 229):
            for k in (11, 12, 13):
                try:
                    a[k:] = i
                except IndexError:
                    pass
                else:
                    self.fail()
        a = sintba(5, 8)
        for v in (0, 2 ** 8 - 1, 100, -1000, 4096):
            try:
                a[:] = v
            except RuntimeWarning:
                self.assertTrue((v.bit_length() > len(a)) or (v < 0))
        warnings.resetwarnings()

    def checkBounds(self, i, j, op):
        warnings.filterwarnings('error')
        a = sintba(i)
        self.assertEqual(a, i) # just to be sure
        try:
            op(a, int(j))
        except (ZeroDivisionError, RuntimeWarning):
            return # prune
        except TypeError:
            self.assertTrue(op in (operator.iand, operator.ior,
                                   operator.ixor, operator.ipow,
                                   operator.itruediv))
        if not isinstance(a._val, int):
            return # prune
        if abs(i) > maxint * maxint:
            return # keep it reasonable
        if a > i:
            b = sintba(i)
            for _ in (i+1, a):
                b = sintba(i)
                b = op(b, int(j))
                self.assertEqual(b, resize(op(i, j), b))
        elif a < i :
            b = sintba(i)
            b = op(b, int(j)) # should be ok
            for _ in (a+1, i):
                b = sintba(i)
                b = op(b, int(j))
                if b != resize(op(i, j), b):
                    b = sintba(i)
                    b = op(b, int(j))
                    resize(op(i, j), b)
                self.assertEqual(b, resize(op(i, j), b))
        else: # a == i
            b = sintba(i)
            try:
                op(b, int(j))
            except TypeError:
                self.assertTrue(op in (operator.iand, operator.ior,
                                       operator.ixor, operator.ipow,
                                       operator.itruediv))
        warnings.resetwarnings()

    def checkOp(self, op):
        warnings.filterwarnings('error')
        for i in (0, 1, 2, 16, 129, 1025):
            for j in (0, 1, 2, 9, 123, 2340):
                self.checkBounds(i, j, op)
        warnings.resetwarnings()

    def testIAdd(self):
        self.checkOp(operator.iadd)

    def testISub(self):
        self.checkOp(operator.isub)

    def testIMul(self):
        self.checkOp(operator.imul)

    def testIFloorDiv(self):
        self.checkOp(operator.ifloordiv)

    def testIMod(self):
        self.checkOp(operator.imod)

    def testIPow(self):
        self.checkOp(operator.ipow)

    def testIAnd(self):
        self.checkOp(operator.iand)

    def testIOr(self):
        self.checkOp(operator.ior)

    def testIXor(self):
        self.checkOp(operator.ixor)

    def testILShift(self):
        self.checkOp(operator.ilshift)

    def testIRShift(self):
        self.checkOp(operator.irshift)


class TestSIntBaCopy(TestCase):

    def testCopy(self):
        warnings.filterwarnings('error')
        for n in (sintba(), sintba(34), sintba(12), sintba(45),
                  sintba(23), sintba(35, 7)):
            a = sintba(n)
            b = copy(n)
            c = deepcopy(n)
            for m in (a, b, c):
                self.assertEqual(n, m)
                self.assertEqual(n._val, m._val)
                self.assertEqual(n.high, m.high)
                self.assertEqual(n.low, m.low)
                self.assertEqual(len(n), len(m))
        warnings.resetwarnings()


if __name__ == "__main__":
    unittest.main()


# An int that does not fit warns, as with uintba; it still wraps.
@pytest.mark.parametrize('value, wrapped', [(8, -8), (10, -6), (15, -1),
                                            (-9, 7), (-16, 0)])
def test_int_too_wide_warns(value, wrapped):
    with pytest.warns(RuntimeWarning, match='Vector truncated'):
        result = sintba(value, 4)
    assert int(result) == wrapped


@pytest.mark.parametrize('value', [-8, -1, 0, 1, 7])
def test_int_that_fits_does_not_warn(value):
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        assert int(sintba(value, 4)) == value


def test_wrap_on_purpose_does_not_warn():
    """ Raw bits and resize are the deliberate ways to wrap. """
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        assert int(sintba(bitarray(10, 4, 0))) == -6
        assert int(sintba(10, 5).resize(4)) == -6
        assert int(sintba(uintba(10, 4), 4)) == -6


def test_hardware_wrap_does_not_warn():
    """ Arithmetic, negation and abs wrap silently, and so does a signal
    assigned their results. """
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        assert int(sintba(7, 4) + 3) == -6
        assert int(sintba(-8, 4) - 1) == 7
        assert int(-sintba(-8, 4)) == -8
        assert int(abs(sintba(-8, 4))) == -8
        assert int(sintba(-8, 4) * sintba(-8, 4)) == 64
        s = Signal(sintba(0, 4))
        s.next = sintba(7, 4) + 3
        s._update()
        assert int(s) == -6


@pytest.mark.parametrize('typ, value', [(sintba, 10), (uintba, 26)])
def test_signal_int_too_wide_warns(typ, value):
    """ An int assigned to a signal is read by the constructor: one that
    does not fit warns, for sintba as for uintba. """
    s = Signal(typ(0, 4))
    with pytest.warns(RuntimeWarning, match='Vector truncated'):
        s.next = value
    s._update()
    assert int(s) == (-6 if typ is sintba else 10)


MIXED_OPS = [operator.add, operator.sub, operator.mul, operator.floordiv,
             operator.mod, operator.and_, operator.or_, operator.xor]


@pytest.mark.parametrize('op', MIXED_OPS, ids=lambda op: op.__name__)
def test_uintba_with_sintba_gives_sintba(op):
    # either operand order: the uintba is read as the sintba of its value
    for uw in range(1, 6):
        for sw in range(1, 6):
            for uv in range(1 << uw):
                for sv in range(-(1 << (sw - 1)), 1 << (sw - 1)):
                    u = uintba(uv, uw)
                    s = sintba(sv, sw)
                    su = sintba(u)
                    if op in (operator.floordiv, operator.mod) and sv == 0:
                        continue
                    left = op(u, s)
                    assert type(left) is sintba, (op, u, s)
                    assert repr(left) == repr(op(su, s)), (op, u, s)
                    if uv == 0:
                        continue
                    right = op(s, u)
                    assert type(right) is sintba, (op, s, u)
                    assert repr(right) == repr(op(s, su)), (op, s, u)


def test_uintba_with_sintba_example():
    u = uintba(15, 4)
    s = sintba(-1, 4)
    assert repr(u * s) == repr(s * u) == 'sintba(-0xf, high=9)'
    assert int(u + s) == int(s + u) == 14


@pytest.mark.parametrize('op', [operator.iadd, operator.isub, operator.imul],
                         ids=lambda op: op.__name__)
def test_uintba_in_place_with_sintba_keeps_uintba(op):
    u = uintba(5, 4)
    result = op(u, sintba(-3, 4))
    assert type(result) is uintba
    assert int(result) == {'iadd': 2, 'isub': 8, 'imul': 1}[op.__name__]
