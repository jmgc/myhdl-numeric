#  This file is part of the myhdl library, a Python package for using
#  Python as a Hardware Description Language.
#
#  Copyright (C) 2003-2008 Jan Decaluwe
#
#  The myhdl library is free software; you can redistribute it and/or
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

""" Run unit tests for Cosimulation """


import gc
import os
import random
import shlex
import sys
import time

if __name__ == '__main__':
    # Run as the fake simulator: import the myhdl this file belongs to,
    # whether or not a myhdl package is installed.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))))

from myhdl import Signal
from myhdl._Cosimulation import Cosimulation, CosimulationError, _error

if __name__ != '__main__':
    from myhdl.test.helpers import raises_kind

random.seed(1)  # random, but deterministic

MAXLINE = 4096


exe = "{0} {1} ".format(shlex.quote(sys.executable),
                        shlex.quote(os.path.abspath(__file__)))

fromSignames = ['a', 'bb', 'ccc']
fromSizes = [1, 11, 63]
fromVals = [0x2, 0x43, 0x24]
fromSigs = {}
for s, v in zip(fromSignames, fromVals):
    fromSigs[s] = Signal(v)
toSignames = ['d', 'ee', 'fff', 'g']
toSizes = [32, 12, 3, 6]
toSigs = {}
for s in toSignames:
    toSigs[s] = Signal(0)
toVals = [0x3, 0x45, 0x14, 0x12]
toXVals = ["X00", "FZ3", "34XZ", "56U"]
allSigs = fromSigs.copy()
allSigs.update(toSigs)


class TestCosimulation:

    def setup_method(self, method):
        gc.collect()

    def testWrongExe(self):
        with raises_kind(CosimulationError, _error.OSError):
            Cosimulation('bla -x 45')

    def testNotUnique(self):
        cosim1 = Cosimulation(exe + "cosimNotUnique", **allSigs)
        with raises_kind(CosimulationError, _error.MultipleCosim):
            Cosimulation(exe + "cosimNotUnique", **allSigs)

    @staticmethod
    def cosimNotUnique():
        wt = int(os.environ['MYHDL_TO_PIPE'])
        rf = int(os.environ['MYHDL_FROM_PIPE'])
        os.write(wt, b"TO 00 a 1\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"FROM 00 d 1\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"START\n")
        os.read(rf, MAXLINE)

    def testFromSignals(self):
        cosim = Cosimulation(exe + "cosimFromSignals", **allSigs)
        assert cosim._fromSignames == fromSignames
        assert cosim._fromSizes == fromSizes

    @staticmethod
    def cosimFromSignals():
        wt = int(os.environ['MYHDL_TO_PIPE'])
        rf = int(os.environ['MYHDL_FROM_PIPE'])
        buf = "FROM 00 "
        for s, w in zip(fromSignames, fromSizes):
            buf += "%s %s " % (s, w)
        os.write(wt, buf.encode() + b"\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"TO 0000 a 1\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"START\n")
        os.read(rf, MAXLINE)

    def testLongSplitMessage(self):
        # a message longer than one read, which the pipe delivers in parts
        cosim = Cosimulation(exe + "cosimLongSplitMessage", **allSigs)
        assert cosim._fromSignames == fromSignames
        assert cosim._fromSizes == fromSizes

    @staticmethod
    def cosimLongSplitMessage():
        wt = int(os.environ['MYHDL_TO_PIPE'])
        rf = int(os.environ['MYHDL_FROM_PIPE'])
        buf = "FROM 00 " + " " * (2 * MAXLINE)
        for s, w in zip(fromSignames, fromSizes):
            buf += "%s %s " % (s, w)
        data = buf.encode() + b"\n"
        half = len(data) // 2
        os.write(wt, data[:half])
        time.sleep(0.2)
        os.write(wt, data[half:])
        os.read(rf, MAXLINE)
        os.write(wt, b"TO 0000 a 1\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"START\n")
        os.read(rf, MAXLINE)

    def testToSignals(self):
        cosim = Cosimulation(exe + "cosimToSignals", **toSigs)
        assert cosim._fromSignames == []
        assert cosim._fromSizes == []
        assert cosim._toSignames == toSignames
        assert cosim._toSizes == toSizes

    @staticmethod
    def cosimToSignals():
        wt = int(os.environ['MYHDL_TO_PIPE'])
        rf = int(os.environ['MYHDL_FROM_PIPE'])
        buf = "TO 00 "
        for s, w in zip(toSignames, toSizes):
            buf += "%s %s " % (s, w)
        os.write(wt, buf.encode() + b"\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"FROM 0000\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"START\n")
        os.read(rf, MAXLINE)

    def testFromToSignals(self):
        cosim = Cosimulation(exe + "cosimFromToSignals", **allSigs)
        assert cosim._fromSignames == fromSignames
        assert cosim._fromSizes == fromSizes
        assert cosim._toSignames == toSignames
        assert cosim._toSizes == toSizes

    @staticmethod
    def cosimFromToSignals():
        wt = int(os.environ['MYHDL_TO_PIPE'])
        rf = int(os.environ['MYHDL_FROM_PIPE'])
        buf = "FROM 00 "
        for s, w in zip(fromSignames, fromSizes):
            buf += "%s %s " % (s, w)
        os.write(wt, buf.encode() + b"\n")
        os.read(rf, MAXLINE)
        buf = "TO 00 "
        for s, w in zip(toSignames, toSizes):
            buf += "%s %s " % (s, w)
        os.write(wt, buf.encode() + b"\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"START\n")
        os.read(rf, MAXLINE)

    def testTimeZero(self):
        with raises_kind(CosimulationError, _error.TimeZero):
            Cosimulation(exe + "cosimTimeZero", **allSigs)

    @staticmethod
    def cosimTimeZero():
        wt = int(os.environ['MYHDL_TO_PIPE'])
        rf = int(os.environ['MYHDL_FROM_PIPE'])
        buf = "TO 01 "
        for s, w in zip(fromSignames, fromSizes):
            buf += "%s %s " % (s, w)
        os.write(wt, buf.encode() + b"\n")

    def testNoComm(self):
        with raises_kind(CosimulationError, _error.NoCommunication):
            Cosimulation(exe + "cosimNoComm", **allSigs)

    @staticmethod
    def cosimNoComm():
        wt = int(os.environ['MYHDL_TO_PIPE'])
        rf = int(os.environ['MYHDL_FROM_PIPE'])
        os.write(wt, b"FROM 0000\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"TO 0000\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"START \n")
        os.read(rf, MAXLINE)

    def testFromSignalsDupl(self):
        with raises_kind(CosimulationError, _error.DuplicateSigNames):
            Cosimulation(exe + "cosimFromSignalsDupl", **allSigs)

    @staticmethod
    def cosimFromSignalsDupl():
        wt = int(os.environ['MYHDL_TO_PIPE'])
        rf = int(os.environ['MYHDL_FROM_PIPE'])
        buf = "FROM 00 "
        for s, w in zip(fromSignames, fromSizes):
            buf += "%s %s " % (s, w)
        buf += "bb 5"
        os.write(wt, buf.encode() + b"\n")

    def testToSignalsDupl(self):
        with raises_kind(CosimulationError, _error.DuplicateSigNames):
            Cosimulation(exe + "cosimToSignalsDupl", **allSigs)

    @staticmethod
    def cosimToSignalsDupl():
        wt = int(os.environ['MYHDL_TO_PIPE'])
        rf = int(os.environ['MYHDL_FROM_PIPE'])
        buf = "TO 00 "
        for s, w in zip(toSignames, toSizes):
            buf += "%s %s " % (s, w)
        buf += "fff 6"
        os.write(wt, buf.encode() + b"\n")

    def testFromSignalVals(self):
        cosim = Cosimulation(exe + "cosimFromSignalVals", **allSigs)
        os.read(cosim._rt, MAXLINE)
        cosim._hasChange = 1
        cosim._put(0)

    @staticmethod
    def cosimFromSignalVals():
        wt = int(os.environ['MYHDL_TO_PIPE'])
        rf = int(os.environ['MYHDL_FROM_PIPE'])
        buf = "FROM 00 "
        for s, w in zip(fromSignames, fromSizes):
            buf += "%s %s " % (s, w)
        os.write(wt, buf.encode() + b"\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"TO 0000 a 1\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"START\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"DUMMY\n")
        s = os.read(rf, MAXLINE)
        vals = [int(e, 16) for e in s.split()[1:]]
        assert vals == fromVals

    def testToSignalVals(self):
        cosim = Cosimulation(exe + "cosimToSignalVals", **allSigs)
        for n in toSignames:
            assert toSigs[n].next == 0
        cosim._get()
        for n, v in zip(toSignames, toVals):
            assert toSigs[n].next == v
        os.write(cosim._wf, b"DUMMY")
        cosim._getMode = 1
        cosim._get()
        for n in toSignames:
            assert toSigs[n].next == 0

    @staticmethod
    def cosimToSignalVals():
        wt = int(os.environ['MYHDL_TO_PIPE'])
        rf = int(os.environ['MYHDL_FROM_PIPE'])
        buf = "FROM 00 "
        for s, w in zip(fromSignames, fromSizes):
            buf += "%s %s " % (s, w)
        os.write(wt, buf.encode() + b"\n")
        os.read(rf, MAXLINE)
        buf = "TO 00 "
        for s, w in zip(toSignames, toSizes):
            buf += "%s %s " % (s, w)
        os.write(wt, buf.encode() + b"\n")
        os.read(rf, MAXLINE)
        os.write(wt, b"START\n")
        os.read(rf, MAXLINE)
        buf = "0 "
        for s, v in zip(toSignames, toVals):
            buf += s
            buf += " "
            buf += hex(v)[2:]
            buf += " "
        os.write(wt, buf.encode() + b"\n")
        os.read(rf, MAXLINE)
        buf = "0 "
        for s, v in zip(toSignames, toXVals):
            buf += s
            buf += " "
            buf += v
            buf += " "
        os.write(wt, buf.encode() + b"\n")


class _RecordingSignal:
    """Stands in for a Signal and records what _get assigns to next."""
    _nrbits = 0
    _min = None
    _init = 0

    def __init__(self):
        self.assigned = []

    @property
    def next(self):
        return self.assigned[-1]

    @next.setter
    def next(self, value):
        self.assigned.append(value)


def test_get_non_hex_value_assigns_plain_zero():
    """A value that is not hexadecimal is assigned as the plain int 0, not
    an intbv. Drives _get with a stub over a pipe, no simulator needed."""
    rd, wr = os.pipe()
    try:
        sig = _RecordingSignal()
        cosim = object.__new__(Cosimulation)
        cosim._rt = rd
        cosim._toSigDict = {'a': sig}
        cosim._getMode = 1
        os.write(wr, b"0 a qq \n")
        cosim._get()
        assert len(sig.assigned) == 1
        v = sig.assigned[0]
        assert v == 0 and type(v) is int
    finally:
        os.close(rd)
        os.close(wr)



if __name__ == "__main__":
    getattr(TestCosimulation, sys.argv[1])()
