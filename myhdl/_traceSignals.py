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
#
#  You should have received a copy of the GNU Lesser General Public
#  License along with this library; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA 02111-1307 USA

""" myhdl traceSignals module.

"""



import time
import sys
import shutil
from . import __version__
from ._block import _Block
from ._enum import EnumItemType
from ._simulator import _simulator
from ._extractHierarchy import _HierExtr
from . import TraceSignalsError
from ._ShadowSignal import _TristateSignal, _TristateDriver
import os, warnings


path = os.path

_profileFunc = None


class _error:
    pass
_error.TopLevelName = "result of traceSignals call should be assigned to a" \
    " top level name"
_error.ArgType = "traceSignals first argument should be a classic function"
_error.MultipleTraces = "Cannot trace multiple instances simultaneously"


class _TraceSignalsClass:

    __slot__ = ("name",
                "directory",
                "timescale",
                "tracelists",
                "filename",
                )

    def __init__(self):
        self.name = None
        self.directory = None
        self.timescale = "1ns"
        self.tracelists = True
        self.filename = None

    def __call__(self, dut, *args, **kwargs):
        is_block = isinstance(dut, _Block)
        if _simulator._tracing:
            return dut if is_block else dut(*args, **kwargs)  # skip
        else:
            # clean start
            sys.setprofile(None)
        from myhdl.conversion import _toVerilog
        if _toVerilog._converting:
            raise TraceSignalsError("Cannot use traceSignals while"
                                    " converting to Verilog")
        if not is_block and not callable(dut):
            raise TraceSignalsError(_error.ArgType, "got %s" % type(dut))
        if _simulator._tracing:
            raise TraceSignalsError(_error.MultipleTraces)

        _simulator._tracing = 1
        try:
            if self.name is None:
                name = dut.func.__name__ if is_block else dut.__name__
            else:
                name = str(self.name)
            if name is None:
                raise TraceSignalsError(_error.TopLevelName)

            if self.directory is None:
                directory = ''
            else:
                directory = self.directory

            if is_block:
                h = _HierExtr(name, dut)
            else:
                h = _HierExtr(name, dut, *args, **kwargs)
            # filename names the VCD file, by default the top-level name
            filename = name if self.filename is None else str(self.filename)
            vcdpath = os.path.join(directory, filename + ".vcd")
            if path.exists(vcdpath):
                backup = vcdpath + '.' + str(path.getmtime(vcdpath))
                shutil.copyfile(vcdpath, backup)
                os.remove(vcdpath)
            vcdfile = open(vcdpath, 'w')
            _simulator._tracing = 1
            _simulator._tf = vcdfile
            _writeVcdHeader(vcdfile, self.timescale)
            _writeVcdSigs(vcdfile, h.hierarchy, self.tracelists)
        except BaseException:
            _simulator._tracing = 0
            raise

        return dut if is_block else h.top


traceSignals = _TraceSignalsClass()


_codechars = ""
for i in range(33, 127):
    _codechars += chr(i)
_mod = len(_codechars)


def _genNameCode():
    n = 0
    while 1:
        yield _namecode(n)
        n += 1


def _namecode(n):
    q, r = divmod(n, _mod)
    code = _codechars[r]
    while q > 0:
        q, r = divmod(q, _mod)
        code = _codechars[r] + code
    return code


def _writeVcdHeader(f, timescale):
    print("$date", file=f)
    print("    %s" % time.asctime(), file=f)
    print("$end", file=f)
    print("$version", file=f)
    print("    MyHDL %s" % __version__, file=f)
    print("$end", file=f)
    print("$timescale", file=f)
    print("    %s" % timescale, file=f)
    print("$end", file=f)
    print(file=f)


def _getSval(s):
    if isinstance(s, _TristateSignal):
        sval = s._orival
    elif isinstance(s, _TristateDriver):
        sval = s._sig._orival
    else:
        sval = s._val
    return sval


def _writeVcdSigs(f, hierarchy, tracelists):
    curlevel = 0
    namegen = _genNameCode()
    siglist = []
    for inst in hierarchy:
        level = inst.level
        name = inst.name
        sigdict = inst.sigdict
        memdict = inst.memdict
        delta = curlevel - level
        curlevel = level
        assert(delta >= -1)
        if delta >= 0:
            for i in range(delta + 1):
                print("$upscope $end", file=f)
        print("$scope module %s $end" % name, file=f)
        for n, s in sigdict.items():
            sval = _getSval(s)
            if sval is None:
                raise ValueError("%s of module %s has no initial value" %
                                 (n, name))
            if not s._tracing:
                s._tracing = 1
                s._code = next(namegen)
                siglist.append(s)
            w = s._nrbits
            # use real for enum strings
            if w and not isinstance(sval, EnumItemType):
                if w == 1:
                    print("$var reg 1 %s %s $end" % (s._code, n), file=f)
                else:
                    print("$var reg %s %s %s $end" % (w, s._code, n), file=f)
            else:
                print("$var real 1 %s %s $end" % (s._code, n), file=f)
        # Memory dump by Frederik Teichert, http://teichert-ing.de,
        # date: 2011.03.28
        # The Value Change Dump standard doesn't support multidimensional
        # arrays so all memories are flattened and renamed.
        if tracelists:
            for n in memdict.keys():
                print("$scope module {} $end" .format(n), file=f)
                memindex = 0
                for s in memdict[n].mem:
                    sval = _getSval(s)
                    if sval is None:
                        raise ValueError("%s of module %s has no"
                                         " initial value" % (n, name))
                    if not s._tracing:
                        s._tracing = 1
                        s._code = next(namegen)
                        siglist.append(s)
                    w = s._nrbits
                    if w:
                        if w == 1:
                            print("$var reg 1 %s %s(%i) $end" %
                                  (s._code, n, memindex), file=f)
                        else:
                            print("$var reg %s %s %s(%i) $end" %
                                  (w, s._code, n, memindex), file=f)
                    else:
                        print("$var real 1 %s %s(%i) $end" %
                              (s._code, n, memindex), file=f)
                    memindex += 1
                print("$upscope $end", file=f)
    for i in range(curlevel):
        print("$upscope $end", file=f)
    print(file=f)
    print("$enddefinitions $end", file=f)
    print("$dumpvars", file=f)
    for s in siglist:
        s._printVcd()  # initial value
    print("$end", file=f)
