#  This file is part of the myhdl library, a Python package for using
#  Python as a Hardware Description Language.
#
#  Copyright (C) 2003-2012 Jan Decaluwe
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

""" myhdl toVerilog conversion module.

"""
import sys
import math
import os
import textwrap

import inspect
from datetime import datetime
import ast
import string
from io import StringIO

from types import GeneratorType
import warnings

import myhdl
from .. import ToVerilogError, ToVerilogWarning
from .._block import _Block
from .._misc import isboundmethod
from .._concat import concat
from .._intbv import intbv
from .._modbv import modbv
from .._delay import delay
from .._enum import EnumItemType, EnumType
from .._simulator import now, _simulator
from .._extractHierarchy import (_HierExtr, _isMem, _getMemInfo, _MemInfo,
                                 _UserVerilogCode)
from .._instance import _Instantiator
from .._Signal import _Signal, posedge, negedge
from .._ShadowSignal import _TristateSignal, _TristateDriver, _SliceSignal
from ..conversion._misc import (_error, _kind, _context,
                                _ConversionMixin, _Label, _genUniqueSuffix, _isConstant,
                                _isStr, _isNum)
from ..conversion._analyze import (_analyzeSigs, _analyzeGens, _analyzeTopFunc,
                                   _Ram, _Rom, _PyInt, _signedBits)
from ..conversion._verilogNumeric import (NumericFunctions, Dynamic,
                                          DynamicBranch, is_numeric,
                                          proto_of, raw_literal, raw_value,
                                          SymBool, ite, bool_and, bool_or)
from ..numeric._bitarray import bitarray, _isNumeric, _isNumericType
from ..numeric._sfixba import sfixba, fixmath, _F_SPEC
from ..numeric._uintba import uintba
from ..numeric._sintba import sintba
from ..numeric._conversion import numeric_functions_dict, raw_bits_methods, \
    to_signed_methods, to_unsigned_methods
from collections.abc import Callable
import operator

_converting = 0
_profileFunc = None
# the numeric helper functions of the module being converted
_numeric = None


class _CheckCorrectIdentifier:
    _reserved_words = ["always", "and", "assign", "automatic",
                       "begin", "buf", "bufif0", "bufif1", "case",
                       "casex", "casez", "cell", "cmos", "config",
                       "deassign", "default", "defparam", "design",
                       "disable", "edge", "else", "end", "endcase",
                       "endconfig", "endfunction", "endgenerate",
                       "endmodule", "endprimitive", "endspecify",
                       "endtable", "endtask", "event", "for", "force",
                       "forever", "fork", "function", "generate",
                       "genvar", "highz0", "highz1", "if", "ifnone",
                       "incdir", "include", "initial", "inout", "input",
                       "instance", "integer", "join", "large", "liblist",
                       "library", "localparam", "macromodule", "medium",
                       "module", "nand", "negedge", "nmos", "nor",
                       "not", "notif0", "notif1", "or", "output",
                       "parameter", "pmos", "posedge", "primitive",
                       "pull0", "pull1", "pullup", "pulldown",
                       "pulsestyle_ondetect", "pulsestyle_onevent",
                       "rcmos", "real", "realtime", "reg", "release",
                       "repeat", "rnmos", "rpmos", "rtran", "rtranif0",
                       "rtranif1", "scalared", "signed", "small",
                       "specify", "specpa", "strong0", "strong1",
                       "supply0", "supply1", "table", "task", "time",
                       "tran", "tranif0", "tranif1", "tri", "tri0",
                       "tri1", "triand", "trior", "trireg", "vectored",
                       "wait", "wand", "weak0", "weak1", "while",
                       "wire", "wor", "xnor", "xor"]

    def __call__(self, name: str):
        if name in self._reserved_words:
            return False
        if name[0] not in '_' + string.ascii_letters:
            return False
        for c in name[1:]:
            if c not in '_' + string.ascii_letters + string.digits + "$":
                return False
        return True


check_correct_identifier = _CheckCorrectIdentifier()


def _checkArgs(arglist):
    for arg in arglist:
        if not isinstance(arg, (GeneratorType, _Instantiator, _UserVerilogCode)):
            raise ToVerilogError(_error.ArgType, arg)


def _makeDoc(doc, indent=''):
    if doc is None:
        return ''
    doc = inspect.cleandoc(doc)
    pre = '\n' + indent + '// '
    doc = '// ' + doc
    doc = doc.replace('\n', pre)
    return doc


class _ToVerilogConvertor:
    __slots__ = ("name",
                 "directory",
                 "timescale",
                 "standard",
                 "prefer_blocking_assignments",
                 "radix",
                 "header",
                 "no_myhdl_header",
                 "no_testbench",
                 "portmap",
                 "trace",
                 "userCodeMap",
                 "initial_values"
                 )

    def __init__(self):
        self.name = None
        self.directory = None
        self.timescale = "1ns/10ps"
        self.standard = '2001'
        self.prefer_blocking_assignments = True
        self.radix = ''
        self.header = ''
        self.no_myhdl_header = False
        self.no_testbench = False
        self.trace = False
        self.initial_values = True
        self.userCodeMap = {'verilog': {},
                            'vhdl': {}
                            }

    def _flatten(self, *args):
        arglist = []
        for arg in args:
            if id(arg) in self.userCodeMap['verilog']:
                arglist.append(self.userCodeMap['verilog'][id(arg)])
            elif isinstance(arg, _Block):
                # through what the block returns, which user code is keyed on
                arglist.extend(self._flatten(arg.obj))
            elif isinstance(arg, (list, tuple, set)):
                for item in arg:
                    arglist.extend(self._flatten(item))
            else:
                arglist.append(arg)
        return arglist

    def __call__(self, func, *args, **kwargs):
        global _converting
        if _converting:
            return func(*args, **kwargs)  # skip
        else:
            # clean start
            sys.setprofile(None)
        if _simulator._tracing:
            raise ToVerilogError("Cannot use toVerilog while tracing signals")
        is_block = isinstance(func, _Block)
        if not is_block and not callable(func):
            raise ToVerilogError(_error.FirstArgType, "got %s" % type(func))

        _converting = 1
        if self.name is None:
            name = func.func.__name__ if is_block else func.__name__
        else:
            name = str(self.name)
        try:
            if is_block:
                h = _HierExtr(name, func)
            else:
                h = _HierExtr(name, func, *args, **kwargs)
        finally:
            _converting = 0

        if self.directory is None:
            directory = ''
        else:
            directory = self.directory

        self.userCodeMap = h.userCodeMap

        vfilename = name + ".v"
        vpath = os.path.join(directory, vfilename)
        vfile = open(vpath, 'w')

        ### initialize properly ###
        _genUniqueSuffix.reset()

        if is_block:
            arglist = self._flatten(func)
        else:
            arglist = self._flatten(h.top)
        # print h.top
        _checkArgs(arglist)
        genlist = _analyzeGens(arglist, h.absnames)
        siglist, memlist, romlist = _analyzeSigs(h.hierarchy)
        _annotateTypes(genlist)

        if is_block:
            # _analyzeTopFunc expects the arguments of the call frame, which
            # include self for a method
            top_args = func.args
            if isboundmethod(func.func):
                top_args = (func.func.__self__,) + tuple(top_args)
            intf = _analyzeTopFunc(func.func, *top_args, **func.kwargs)
            doc = _makeDoc(inspect.getdoc(func.func))
        else:
            intf = _analyzeTopFunc(func, *args, **kwargs)
            doc = _makeDoc(inspect.getdoc(func))
        intf.name = name

        self._convert_filter(h, intf, siglist, memlist, genlist)

        _writeFileHeader(vfile, vpath, self.timescale)
        _writeModuleHeader(vfile, intf, doc)
        _writeSigDecls(vfile, intf, siglist, memlist, romlist)
        _convertGens(genlist, vfile)
        _writeModuleFooter(vfile)

        vfile.close()

        # don't write testbench if module has no ports
        if len(intf.argnames) > 0 and not toVerilog.no_testbench:
            tbpath = os.path.join(directory, "tb_" + vfilename)
            tbfile = open(tbpath, 'w')
            _writeTestBench(tbfile, intf, self.trace)
            tbfile.close()

        # build portmap for cosimulation
        portmap = {}
        for n, s in intf.argdict.items():
            if hasattr(s, 'driver'):
                portmap[n] = s.driver()
            else:
                portmap[n] = s
        self.portmap = portmap

        ### clean-up properly ###
        self._cleanup(siglist, memlist)

        return func if is_block else h.top

    def _cleanup(self, siglist, memlist):
        # clean up signals
        for sig in siglist:
            sig._clear()
        for mem in memlist:
            mem.name = None
            for s in mem.mem:
                s._clear()

        # clean up attributes
        self.name = None
        self.standard = '2001'
        self.prefer_blocking_assignments = True
        self.radix = ''
        self.header = ""
        self.no_myhdl_header = False
        self.no_testbench = False
        self.trace = False

    def _convert_filter(self, h, intf, siglist, memlist, genlist):
        # intended to be a entry point for other uses:
        #  code checking, optimizations, etc
        pass


toVerilog = _ToVerilogConvertor()

myhdl_header = """\
// File: $filename
// Generated by MyHDL $version
// Date: $date
"""


def _writeFileHeader(f, fn, ts):
    vars = dict(filename=fn,
                version=myhdl.__version__,
                date=datetime.today().ctime()
                )
    if not toVerilog.no_myhdl_header:
        print(string.Template(myhdl_header).substitute(vars), file=f)
    if toVerilog.header:
        print(string.Template(toVerilog.header).substitute(vars), file=f)
    print(file=f)
    print("`timescale %s" % ts, file=f)
    print(file=f)


def _memDriven(m):
    """How a list of signals is driven: by its elements."""
    if m._driven:
        return m._driven
    for s in m.mem:
        if s._driven:
            return s._driven
    return None


def _portMems(intf):
    """The lists of signals that are ports: each element is a port."""
    return [intf.argdict[n] for n in intf.argnames
            if isinstance(intf.argdict[n], _MemInfo)]


def _portNames(intf):
    """The Verilog ports: one for each element of a list of signals."""
    names = []
    for portname in intf.argnames:
        s = intf.argdict[portname]
        if isinstance(s, _MemInfo):
            names.extend("%s_%d" % (portname, i) for i in range(s.depth))
        else:
            names.append(portname)
    return names


def _writeModuleHeader(f, intf, doc):
    print("module %s (" % intf.name, file=f)
    b = StringIO()
    for portname in _portNames(intf):
        print("    %s," % portname, file=b)
    print(b.getvalue()[:-2], file=f)
    b.close()
    print(");", file=f)
    print(doc, file=f)
    print(file=f)
    for portname in intf.argnames:
        s = intf.argdict[portname]
        if not check_correct_identifier(portname):
            raise ToVerilogError(_error.ReservedWord, portname)
        if isinstance(s, _MemInfo):
            # a port for each element, connected to the list
            s.name = portname
            r = _getRangeString(s.elObj)
            p = _getSignString(s.elObj)
            for i in range(s.depth):
                name = "%s_%d" % (portname, i)
                if not check_correct_identifier(name):
                    raise ToVerilogError(_error.ReservedWord, name)
                if _memDriven(s):
                    print("output %s%s%s;" % (p, r, name), file=f)
                    print("wire %s%s%s;" % (p, r, name), file=f)
                else:
                    print("input %s%s%s;" % (p, r, name), file=f)
            continue
        if s._name is None:
            raise ToVerilogError(_error.ShadowingSignal, portname)
        if s._inList:
            raise ToVerilogError(_error.PortInList, portname)
        # make sure signal name is equal to its port name
        s._name = portname
        r = _getRangeString(s)
        p = _getSignString(s)
        if s._driven:
            if isinstance(s, _TristateSignal):
                print("inout %s%s%s;" % (p, r, portname), file=f)
            else:
                print("output %s%s%s;" % (p, r, portname), file=f)
            if s._driven == 'reg':
                print("reg %s%s%s;" % (p, r, portname), file=f)
            else:
                print("wire %s%s%s;" % (p, r, portname), file=f)
        else:
            if not s._read:
                warnings.warn("%s: %s" % (_error.UnusedPort, portname),
                              category=ToVerilogWarning
                              )
            print("input %s%s%s;" % (p, r, portname), file=f)
    print(file=f)


def _writeSigDecls(f, intf, siglist, memlist, romlist):
    constwires = []
    portmems = _portMems(intf)
    for s in siglist:
        if not s._used:
            continue

        if s._name.startswith('-- OpenPort'):
            # do not write a signal declaration
            continue

        if not check_correct_identifier(s._name):
            raise ToVerilogError(_error.ReservedWord, s._name)

        if s._name in intf.argnames:
            continue

        r = _getRangeString(s)
        p = _getSignString(s)
        if s._driven:
            if not s._read and not isinstance(s, _TristateDriver):
                warnings.warn("%s: %s" % (_error.UnreadSignal, s._name),
                              category=ToVerilogWarning
                              )
            k = 'wire'
            if s._driven == 'reg':
                k = 'reg'
            # the following line implements initial value assignments
            # don't initial value "wire", inital assignment to a wire
            # equates to a continuous assignment [reference]
            if not toVerilog.initial_values or k == 'wire' or \
                    s._init is None:
                print("%s %s%s%s;" % (k, p, r, s._name), file=f)
            else:
                if isinstance(s._init, myhdl._enum.EnumItemType):
                    print("%s %s%s%s = %s;" %
                          (k, p, r, s._name, s._init._toVerilog()), file=f)
                else:
                    print("%s %s%s%s = %s;" %
                          (k, p, r, s._name, _intRepr(s._init)), file=f)
        elif s._read:
            # the original exception
            # raise ToVerilogError(_error.UndrivenSignal, s._name)
            # changed to a warning and a continuous assignment to a wire
            warnings.warn("%s: %s" % (_error.UndrivenSignal, s._name),
                          category=ToVerilogWarning
                          )
            constwires.append(s)
            if not _isNumericType(s._type):
                p = ''
            print("wire %s%s%s;" % (p, r, s._name), file=f)
    # print(file=f)
    for m in memlist:
        if not m._used:
            continue
        if not check_correct_identifier(m.name):
            raise ToVerilogError(_error.ReservedWord, m.name)
        # infer attributes for the case of named signals in a list
        for i, s in enumerate(m.mem):
            if not m._driven and s._driven:
                m._driven = s._driven
            if not m._read and s._read:
                m._read = s._read
        isport = any(m is pm for pm in portmems)
        if not m._driven and not m._read and not isport:
            continue
        r = _getRangeString(m.elObj)
        p = _getSignString(m.elObj)
        k = 'wire'
        initial_assignments = None
        if isport and not m._driven:
            # an input list: its elements are the ports
            print("wire %s%s%s [0:%s-1];" % (p, r, m.name, m.depth), file=f)
            for i in range(m.depth):
                print("assign %s[%d] = %s_%d;" % (m.name, i, m.name, i),
                      file=f)
            continue
        if m._driven:
            k = m._driven

            if toVerilog.initial_values and not k == 'wire':
                if m.mem[0]._init is not None and \
                        all([each._init == m.mem[0]._init for each in m.mem]):

                    initialize_block_name = ('INITIALIZE_' + m.name).upper()
                    _initial_assignments = (
                            '''
                            initial begin: %s
                                integer i;
                                for(i=0; i<%d; i=i+1) begin
                                    %s[i] = %s;
                                end
                            end
                            ''' % (initialize_block_name, len(m.mem), m.name,
                                   _intRepr(m.mem[0]._init)))

                    initial_assignments = (
                        textwrap.dedent(_initial_assignments))

                else:
                    val_assignments = '\n'.join(
                        ['    %s[%d] <= %s;' %
                         (m.name, n, _intRepr(each._init))
                         for n, each in enumerate(m.mem)
                         if each._init is not None])
                    initial_assignments = (
                            'initial begin\n' + val_assignments + '\nend')
            print("%s %s%s%s [0:%s-1];" % (k, p, r, m.name, m.depth), file=f)
        else:
            # remember for SystemVerilog, later
            # # can assume it is a localparam array
            # # build the initial values list
            # vals = []
            # w = m.mem[0]._nrbits
            # for s in m.mem:
            #     vals.append('{}\'d{}'.format(w, _intRepr(s._init)))
            #
            # print('localparam {} {} {} [0:{}-1] = \'{{{}}};'.format(p, r, m.name, m.depth, ', '.join(vals)), file=f)
            print('reg {}{} {} [0:{}-1];'.format(p, r, m.name, m.depth), file=f)
            val_assignments = '\n'.join(
                ['    %s[%d] <= %s;' %
                 (m.name, n, _intRepr(each._init))
                 for n, each in enumerate(m.mem)])
            initial_assignments = (
                    'initial begin\n' + val_assignments + '\nend')

        if initial_assignments is not None:
            print(initial_assignments, file=f)
        if isport:
            for i in range(m.depth):
                print("assign %s_%d = %s[%d];" % (m.name, i, m.name, i),
                      file=f)

    print(file=f)
    for s in constwires:
        if _isNumericType(s._type):
            print("assign %s = %s;" % (s._name, _intRepr(s.val)), file=f)
            continue
        if s._type in (bool, intbv):
            c = int(s.val)
        else:
            raise ToVerilogError("Unexpected type for constant signal", s._name)
        if not check_correct_identifier(s._name):
            raise ToVerilogError(_error.ReservedWord, s._name)
        c_len = s._nrbits
        c_str = "%s" % c
        print("assign %s = %s'd%s;" % (s._name, c_len, c_str), file=f)
    # print(file=f)
    for r in romlist:
        if r.used:
            if not check_correct_identifier(r.name):
                raise ToVerilogError(_error.ReservedWord, r.name)
            tipe = type(r.elObj)
            if tipe is bool:
                print(f"logic {r.name}[0:{r.depth - 1:d}];", file=f)
                print(f"initial begin", file=f)
                for i, v in enumerate(r.mem):
                    print(f"    {r.name}[{i:d}] = {namespace_const[v]};", file=f)
                print(f"end", file=f)
            elif tipe is int and \
                    max(int(v).bit_length() for v in r.mem) + 1 > 32:
                bits = max(int(v).bit_length() for v in r.mem) + 1
                print(f"reg signed [{bits - 1:d}:0] "
                      f"{r.name}[0:{r.depth - 1:d}];", file=f)
                print(f"initial begin", file=f)
                for i, v in enumerate(r.mem):
                    print(f"    {r.name}[{i:d}] = {_intRepr(v)};", file=f)
                print(f"end", file=f)
            elif tipe is int:
                print(f"integer {r.name}[0:{r.depth - 1:d}];", file=f)
                print(f"initial begin", file=f)
                for i, v in enumerate(r.mem):
                    print(f"    {r.name}[{i:d}] = {_intRepr(v)};", file=f)
                print(f"end", file=f)
            elif _isNumeric(r.elObj) and \
                    all(_isNumeric(v) and type(v) is tipe and
                        (v.high, v.low) == (r.elObj.high, r.elObj.low)
                        for v in r.mem):
                p = _getSignString(r.elObj)
                print(f"reg {p}[{len(r.elObj) - 1:d}:0] "
                      f"{r.name}[0:{r.depth - 1:d}];", file=f)
                print(f"initial begin", file=f)
                for i, v in enumerate(r.mem):
                    print(f"    {r.name}[{i:d}] = {raw_literal(v)};", file=f)
                print(f"end", file=f)
            else:
                raise ToVerilogError(_error.UnsupportedType, repr(r.elObj))
    # shadow signal assignments
    for s in siglist:
        if hasattr(s, 'toVerilog') and s._driven:
            print(s.toVerilog(), file=f)
    print(file=f)


def _writeModuleFooter(f):
    print("endmodule", file=f)


def _writeTestBench(f, intf, trace=False):
    print("module tb_%s;" % intf.name, file=f)
    print(file=f)
    fr = StringIO()
    to = StringIO()
    pm = StringIO()
    for argname in intf.argnames:
        s = intf.argdict[argname]
        if isinstance(s, _MemInfo):
            ports = ["%s_%d" % (argname, i) for i in range(s.depth)]
            r = _getRangeString(s.elObj)
            driven = _memDriven(s)
        else:
            ports = [argname]
            r = _getRangeString(s)
            driven = s._driven
        for portname in ports:
            if driven:
                print("wire %s%s;" % (r, portname), file=f)
                print("        %s," % portname, file=to)
            else:
                print("reg %s%s;" % (r, portname), file=f)
                print("        %s," % portname, file=fr)
            print("    %s," % portname, file=pm)
    print(file=f)
    print("initial begin", file=f)
    if trace:
        print('    $dumpfile("%s.vcd");' % intf.name, file=f)
        print('    $dumpvars(0, dut);', file=f)
    if fr.getvalue():
        print("    $from_myhdl(", file=f)
        print(fr.getvalue()[:-2], file=f)
        print("    );", file=f)
    if to.getvalue():
        print("    $to_myhdl(", file=f)
        print(to.getvalue()[:-2], file=f)
        print("    );", file=f)
    print("end", file=f)
    print(file=f)
    print("%s dut(" % intf.name, file=f)
    print(pm.getvalue()[:-2], file=f)
    print(");", file=f)
    print(file=f)
    print("endmodule", file=f)


def _getRangeString(s):
    if s._type is bool:
        return ''
    elif s._nrbits is not None:
        nrbits = s._nrbits
        return "[%s:0] " % (nrbits - 1)
    else:
        raise AssertionError


def _getSignString(s):
    if _isNumeric(s):
        return "signed " if s.is_signed else ''
    if s._min is not None and s._min < 0:
        return "signed "
    else:
        return ''


def _intRepr(n, radix=''):
    # write size for large integers (beyond 32 bits signed)
    # with some safety margin
    # XXX signed indication 's' ???
    if isinstance(n, EnumItemType):
        return n._toVerilog()
    elif _isNumeric(n):
        width = len(n)
        return "%d'h%x" % (width, n._val & ((1 << width) - 1))
    else:
        p = abs(n)
        size = ''
        num = str(p).rstrip('L')
        if radix == "hex" or p >= 2 ** 30:
            radix = "'h"
            num = hex(p)[2:].rstrip('L')
        if p >= 2 ** 30:
            size = int(math.ceil(math.log(p + 1, 2))) + 1  # sign bit!
        #            if not radix:
        #                radix = "'d"
        r = "%s%s%s" % (size, radix, num)
        if n < 0:  # add brackets and sign on negative numbers
            r = "(-%s)" % r
        return r


def _convertGens(genlist, vfile):
    global _numeric
    _numeric = NumericFunctions()
    try:
        _convertGenTrees(genlist, vfile)
    finally:
        _numeric = None


def _romOf(node):
    """The tuple of constants that node indexes, or None."""
    if isinstance(node, ast.Subscript) and \
            not isinstance(node.slice, ast.Slice) and \
            isinstance(getattr(node.value, 'obj', None), _Rom):
        return node.value.obj.rom
    return None


def _romIntBits(node):
    """The width of an element of a tuple of integers, if wider than a
    Verilog integer, or None."""
    rom = _romOf(node)
    if rom is None or not all(isinstance(v, int) and
                              not isinstance(v, bool) for v in rom):
        return None
    bits = max(v.bit_length() for v in rom) + 1
    return bits if bits > 32 else None


def _romNumeric(rom):
    """The element of a tuple of numeric constants of one format, or
    None."""
    first = rom[0]
    if _isNumeric(first) and \
            all(type(v) is type(first) and
                (v.high, v.low) == (first.high, first.low) for v in rom):
        return first
    return None


def _typeRoms(tree):
    """Give the numeric type of their elements to the indexes of tuples of
    numeric constants: the analyzer types them as integers."""
    for node in ast.walk(tree):
        rom = _romOf(node)
        if rom is not None and _romNumeric(rom) is not None:
            node.obj = _romNumeric(rom)


def _convertGenTrees(genlist, vfile):
    blockBuf = StringIO()
    funcBuf = StringIO()
    for tree in genlist:
        if isinstance(tree, _UserVerilogCode):
            blockBuf.write(str(tree))
            continue
        if tree.kind == _kind.ALWAYS:
            Visitor = _ConvertAlwaysVisitor
        elif tree.kind == _kind.INITIAL:
            Visitor = _ConvertInitialVisitor
        elif tree.kind == _kind.SIMPLE_ALWAYS_COMB:
            Visitor = _ConvertSimpleAlwaysCombVisitor
        elif tree.kind == _kind.ALWAYS_DECO:
            Visitor = _ConvertAlwaysDecoVisitor
        elif tree.kind == _kind.ALWAYS_SEQ:
            Visitor = _ConvertAlwaysSeqVisitor
        else:  # ALWAYS_COMB
            Visitor = _ConvertAlwaysCombVisitor
        _typeRoms(tree)
        v = Visitor(tree, blockBuf, funcBuf)
        v.visit(tree)
    vfile.write(_numeric.text())
    vfile.write(funcBuf.getvalue())
    funcBuf.close()
    vfile.write(blockBuf.getvalue())
    blockBuf.close()


opmap = {
    ast.Add: '+',
    ast.Sub: '-',
    ast.Mult: '*',
    ast.Div: '/',
    ast.Mod: '%',
    ast.Pow: '**',
    ast.LShift: '<<',
    ast.RShift: '>>>',
    ast.BitOr: '|',
    ast.BitAnd: '&',
    ast.BitXor: '^',
    ast.FloorDiv: '/',
    ast.Invert: '~',
    ast.Not: '!',
    ast.UAdd: '+',
    ast.USub: '-',
    ast.Eq: '==',
    ast.Gt: '>',
    ast.GtE: '>=',
    ast.Lt: '<',
    ast.LtE: '<=',
    ast.NotEq: '!=',
    ast.And: '&&',
    ast.Or: '||',
}

nameconstant_map = {
    True: "1'b1",
    False: "1'b0",
    None: "'bz"
}



def _rangedSlice(node):
    """(root name, left, right) when node names a ranged slice signal
    (sig(left, right)), whose Verilog name is a part-select that cannot be
    indexed again; None otherwise."""
    obj = getattr(node, 'obj', None)
    if not isinstance(node, ast.Name) or not isinstance(obj, _SliceSignal) \
            or obj._right is None:
        return None
    root, left, right = obj._root()
    if root._name is None:
        return None
    return root._name, left, right



_num_binops = {
    ast.Add: ('add', operator.add),
    ast.Sub: ('sub', operator.sub),
    ast.Mult: ('mul', operator.mul),
    ast.Div: ('div', operator.truediv),
    ast.FloorDiv: ('floordiv', operator.floordiv),
    ast.Mod: ('mod', operator.mod),
    ast.Pow: ('pow', operator.pow),
    ast.LShift: ('lshift', operator.lshift),
    ast.RShift: ('rshift', operator.rshift),
    ast.BitAnd: ('and', operator.and_),
    ast.BitOr: ('or', operator.or_),
    ast.BitXor: ('xor', operator.xor),
}

_num_augops = {
    ast.Add: ('iadd', operator.iadd),
    ast.Sub: ('isub', operator.isub),
    ast.Mult: ('imul', operator.imul),
    ast.Div: ('idiv', operator.itruediv),
    ast.FloorDiv: ('ifloordiv', operator.ifloordiv),
    ast.Mod: ('imod', operator.imod),
    ast.Pow: ('ipow', operator.ipow),
    ast.LShift: ('ilshift', operator.ilshift),
    ast.RShift: ('irshift', operator.irshift),
    ast.BitAnd: ('iand', operator.iand),
    ast.BitOr: ('ior', operator.ior),
    ast.BitXor: ('ixor', operator.ixor),
}

_num_cmpops = {
    ast.Eq: ('eq', operator.eq),
    ast.NotEq: ('ne', operator.ne),
    ast.Lt: ('lt', operator.lt),
    ast.LtE: ('le', operator.le),
    ast.Gt: ('gt', operator.gt),
    ast.GtE: ('ge', operator.ge),
}

_num_unops = {
    ast.Invert: ('invert', operator.invert),
    ast.USub: ('neg', operator.neg),
    ast.UAdd: ('pos', operator.pos),
}

_num_attrs = ('high', 'low', 'max', 'min', 'is_signed')


def _num_int(value):
    """int() of a numeric value."""
    if isinstance(value, sfixba):
        return value.resize(value.high, 0)._val
    return value._val


def _num_cast(value, fmt):
    """The conversion of a value to the type of fmt: type(fmt)(value, fmt).
    A bool is the bit it stands for, as the constructors read it."""
    if isinstance(value, SymBool):
        value = ite(value, 1, 0)
    return type(fmt)(value, fmt)


def _num_masked(value, width):
    """The bits of a numeric value, sign extended or cut to width."""
    result = bitarray(0, width, 0)
    result._val = value._val & ((1 << width) - 1)
    return result


def _num_fixed_part(x, n, whole):
    """The integer (whole) or fraction bits of an sfixba, as format(x,
    'b', 'o' or 'x') prints them: radix 2**n digits, the integer part
    sign extended and the fraction zero filled to whole digits."""
    high = max(x.high, n)
    low = min(x.low, -n)
    int_bits = -(-high // n) * n
    frac_bits = -(-(-low) // n) * n
    raw = x._val << (x.low + frac_bits)
    if whole:
        return raw_value(uintba(0, int_bits), raw >> frac_bits)
    return raw_value(uintba(0, frac_bits), raw)


def _num_fixed_decimal(x, places, precision):
    """The magnitude of an sfixba times 10**precision, rounded half to
    even (precision <= places, the fraction bits of x)."""
    if x.low < 0:
        scaled = abs(x._val) * 5 ** places
    else:
        scaled = abs(x._val) << x.low
    if precision == places:
        return scaled
    unit = 10 ** (places - precision)
    digits = scaled // unit
    rest = scaled % unit
    up = bool_or(rest * 2 > unit,
                 bool_and(rest * 2 == unit, (digits & 1) == 1))
    return digits + ite(up, 1, 0)


def _num_same_format(a, b):
    return type(a) is type(b) and a.high == b.high and a.low == b.low


def _verilog_string(s):
    """A Python string as the text of a Verilog $write format."""
    s = s.replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%')
    return s.replace('\n', '\\n').replace('\t', '\\t')


class _NumericVisitorMixin:
    """Conversion of the numeric types (bitarray, uintba, sintba, sfixba)."""

    def capture(self, node):
        """The Verilog code of an expression node."""
        buf, context = self.buf, self.context
        self.buf = StringIO()
        self.context = None
        try:
            self.visit(node)
            return self.buf.getvalue()
        finally:
            self.buf, self.context = buf, context

    @staticmethod
    def isNumeric(node):
        return is_numeric(getattr(node, 'obj', None))

    def numConstants(self):
        """The numeric objects of the enclosing scope that the block reads
        only: constants.  The analyzer puts them in the variables."""
        tree = self.tree
        if not hasattr(tree, 'numconstants'):
            stored = set()
            for n in ast.walk(tree):
                if isinstance(n, (ast.AugAssign, ast.Assign)):
                    targets = [n.target] if isinstance(n, ast.AugAssign) \
                        else n.targets
                    for t in targets:
                        while isinstance(t, (ast.Subscript, ast.Attribute)):
                            t = t.value
                        if isinstance(t, ast.Name):
                            stored.add(t.id)
                elif isinstance(n, ast.Name) and \
                        isinstance(n.ctx, ast.Store):
                    stored.add(n.id)
            nonlocals = getattr(tree, 'nonlocaldict', {})
            tree.numconstants = dict(
                (n, obj) for n, obj in nonlocals.items()
                if _isNumeric(obj) and n not in stored)
        return tree.numconstants

    def numStatic(self, node):
        """(True, value) for a value known at conversion time."""
        if isinstance(node, ast.Constant):
            return True, node.value
        if isinstance(node, ast.UnaryOp) and \
                isinstance(node.op, (ast.USub, ast.UAdd)):
            static, value = self.numStatic(node.operand)
            if static and isinstance(value, (int, float)) and \
                    not isinstance(value, bool):
                return True, -value if isinstance(node.op, ast.USub) \
                    else value
            return False, None
        if isinstance(node, ast.Name):
            n = node.id
            if n in self.numConstants():
                return True, self.numConstants()[n]
            if n in self.tree.vardict or n in self.tree.argnames or \
                    n not in self.tree.symdict:
                return False, None
            obj = self.tree.symdict[n]
            if isinstance(obj, (bool, int, float, fixmath)) or _isNumeric(obj):
                return True, obj
            return False, None
        if isinstance(node, ast.Attribute) and node.attr in _num_attrs and \
                isinstance(getattr(node, 'obj', None), (bool, int)):
            return True, node.obj
        obj = getattr(node, 'obj', None)
        if isinstance(obj, int) and not isinstance(node, ast.Call) and \
                _isConstant(node, self.tree.symdict):
            names = [n.id for n in ast.walk(node) if isinstance(n, ast.Name)]
            if not any(n in self.tree.vardict or n in self.tree.argnames
                       for n in names):
                return True, self.getVal(node)
        return False, None

    def numFormatArg(self, node):
        """A static argument of a numeric function: a format, a fixmath,
        a size..."""
        if isinstance(node, ast.Name):
            n = node.id
            if n in self.tree.vardict:
                return proto_of(self.tree.vardict[n])
            if n in self.tree.symdict and n not in self.tree.argnames:
                return self.tree.symdict[n]
        static, value = self.numStatic(node)
        if static:
            return value
        obj = getattr(node, 'obj', None)
        if isinstance(obj, (_Signal, fixmath)) or _isNumeric(obj):
            return obj
        return self.numOperand(node)

    def numOperand(self, node):
        """A Python value, or a Dynamic one, for an operand."""
        static, value = self.numStatic(node)
        if static:
            return value
        bits = _romIntBits(node)
        if bits is not None:
            return Dynamic(self.capture(node), int, bits)
        obj = getattr(node, 'obj', None)
        if is_numeric(obj):
            expr = self.numExpr(node)
            return Dynamic(expr, getattr(node, 'numfmt', obj))
        if isinstance(obj, bool) or \
                (isinstance(obj, _Signal) and obj._type is bool):
            return Dynamic(self.capture(node), bool)
        if isinstance(obj, _PyInt):
            # a Python int wider than a Verilog integer
            return Dynamic(self.capture(node), int, len(obj))
        if isinstance(obj, int) or \
                (isinstance(obj, _Signal) and obj._type in (int, intbv)) or \
                isinstance(obj, intbv):
            return Dynamic(self.capture(node), int)
        if isinstance(obj, float):
            return Dynamic(self.capture(node), float)
        self.raiseError(node, _error.NotSupported,
                        "operand of a numeric operation: %s" % type(obj))

    def numExpr(self, node):
        """The Verilog code of a numeric expression: its bits, with the
        sign of its type."""
        return self.capture(node)

    def numLiteral(self, value):
        if _isNumeric(value):
            return raw_literal(value)
        if isinstance(value, bool):
            return nameconstant_map[value]
        if isinstance(value, int):
            return self.IntRepr(value)
        raise ToVerilogError(_error.NotSupported,
                             "numeric constant: %r" % (value,))

    def numCall(self, node, name, func, operands, params=()):
        """The Verilog code of func(*operands), and its Python result.

        params are the static values func depends on, besides the
        operands."""
        try:
            code, result = _numeric.call(name, func, operands, params)
        except DynamicBranch as e:
            self.raiseError(node, _error.NotSupported,
                            "numeric operation %s: %s" % (name, e))
        except (TypeError, ValueError, IndexError, ZeroDivisionError) as e:
            self.raiseError(node, _error.NotSupported,
                            "numeric operation %s: %s" % (name, e))
        if code is None:
            code = self.numLiteral(result)
        if is_numeric(result):
            # the format of the code, which may differ from the
            # analyzer's object if it depends on a value
            node.numfmt = result
        return code, result

    def numConvert(self, node, target):
        """The Verilog code of the value of node, converted to the type and
        format of target, as a signal assignment does."""
        fmt = proto_of(target)
        if isinstance(node, ast.IfExp):
            return "(%s ? %s : %s)" % (self.capture(node.test),
                                       self.numConvert(node.body, target),
                                       self.numConvert(node.orelse, target))
        op = self.numOperand(node)
        if isinstance(op, Dynamic) and is_numeric(op.proto) and \
                _num_same_format(proto_of(op.proto), fmt):
            return op.expr
        fmt = type(fmt)(0, fmt)
        code, _ = self.numCall(node, 'cast', _num_cast, [op, fmt])
        return code

    def numTarget(self, node):
        """The numeric object assigned by a target node, or None."""
        if isinstance(node, ast.Subscript):
            node = node.value
        if isinstance(node, ast.Attribute) and node.attr == 'next':
            node = node.value
        if isinstance(node, ast.Name):
            n = node.id
            if n in self.tree.vardict:
                obj = self.tree.vardict[n]
            else:
                obj = self.tree.symdict.get(n)
            if is_numeric(obj):
                return obj
        return None

    def numBinOp(self, node):
        name, func = _num_binops[type(node.op)]
        operands = [self.numOperand(node.left), self.numOperand(node.right)]
        code, _ = self.numCall(node, name, func, operands)
        self.write(code)

    def numCompare(self, node):
        codes = []
        left = node.left
        for op, right in zip(node.ops, node.comparators):
            if type(op) not in _num_cmpops:
                self.raiseError(node, _error.NotSupported,
                                "numeric comparison %s" % type(op).__name__)
            name, func = _num_cmpops[type(op)]
            operands = [self.numOperand(left), self.numOperand(right)]
            code, _ = self.numCall(node, name, func, operands)
            codes.append(code)
            left = right
        self.write("(%s)" % " && ".join(codes))

    def numUnaryOp(self, node):
        name, func = _num_unops[type(node.op)]
        code, _ = self.numCall(node, name, func,
                               [self.numOperand(node.operand)])
        self.write(code)

    def numCallNode(self, node, f):
        """Numeric calls: constructors, methods and some builtins.
        Returns False for other calls."""
        args = node.args
        if inspect.isclass(f) and _isNumericType(f):
            if not args:
                self.write(self.numLiteral(node.obj))
                return True
            operands = [self.numOperand(args[0])]
            operands += [self.numFormatArg(a) for a in args[1:]]
            keywords = {}
            for kw in node.keywords:
                keywords[kw.arg] = self.numFormatArg(kw.value)
            operands.append(keywords)

            def construct(*values):
                return f(*values[:-1], **values[-1])

            code, _ = self.numCall(node, f.__name__, construct, operands)
            self.write(code)
            return True
        if f in numeric_functions_dict and isinstance(node.func,
                                                      ast.Attribute):
            attr = node.func.attr
            operands = [self.numOperand(args[0])]
            operands += [self.numFormatArg(a) for a in args[1:]]

            def method(obj, *values):
                return getattr(obj, attr)(*values)

            code, _ = self.numCall(node, attr, method, operands)
            self.write(code)
            return True
        if f is int and len(args) == 1 and getattr(node, 'wideInt', False):
            # wider than a Verilog integer: a signed value of its width
            code = self.numWideInt(args[0], len(node.obj))
            self.write(code)
            return True
        if f in (int, abs) and len(args) == 1 and self.isNumeric(args[0]):
            if f is int:
                name, func = 'int', _num_int
            else:
                name, func = 'abs', operator.abs
            code, _ = self.numCall(node, name, func,
                                   [self.numOperand(args[0])])
            self.write(code)
            return True
        return False

    def numAssign(self, node, target, value):
        """Assignment to a numeric target."""
        obj = self.numTarget(target)
        if isinstance(target, ast.Subscript):
            code = self.numSubscriptStoreValue(target, obj, value)
        else:
            code = self.numConvert(value, obj)
        self.visit(target)
        if self.isSigAss:
            self.write(' <= ')
            self.isSigAss = False
        else:
            self.write(' = ')
        self.write(code)
        self.write(';')

    def numAugAssign(self, node):
        target = node.target
        obj = self.numTarget(target)
        if isinstance(target, ast.Subscript) or obj is None:
            self.raiseError(node, _error.NotSupported,
                            "augmented assignment of a numeric slice")
        name, func = _num_augops[type(node.op)]
        fmt = proto_of(obj)

        def augmented(value, other):
            result = func(value, other)
            if not _isNumeric(result) or \
                    not _num_same_format(result, fmt):
                result = type(fmt)(result, fmt)
            return result

        name_code = self.capture(target)
        operands = [Dynamic(name_code, obj), self.numOperand(node.value)]
        code, _ = self.numCall(node, name, augmented, operands)
        self.write("%s = %s;" % (name_code, code))

    def numIndexBits(self, node, obj):
        """Static (high, low) bit offsets of a slice, in the Verilog
        vector, or None."""
        fmt = proto_of(obj)
        lower, upper = node.slice.lower, node.slice.upper
        if lower is None:
            i = fmt.high
        else:
            static, i = self.numStatic(lower)
            if not static:
                return None
        if upper is None:
            j = fmt.low
        else:
            static, j = self.numStatic(upper)
            if not static:
                return None
        return i - fmt.low, j - fmt.low

    def numSubscriptStoreValue(self, target, obj, value):
        """The Verilog value of an assignment to an index or a slice of a
        numeric target."""
        fmt = proto_of(obj)
        static, val = self.numStatic(value)
        if not isinstance(target.slice, ast.Slice):
            if static:
                if _isNumeric(val):
                    val = bool(val)
                return nameconstant_map[bool(val)]
            if self.isNumeric(value):
                return "(%s != 0)" % self.numExpr(value)
            return self.capture(value)
        bits = self.numIndexBits(target, obj)
        if bits is None:
            width = None
        else:
            width = bits[0] - bits[1]
        if static:
            if width is None:
                return self.numLiteral(val) if not isinstance(val, bool) \
                    else nameconstant_map[val]
            data = val if _isNumeric(val) else \
                bitarray(val, width, 0)
            return "%d'h%x" % (width, data._val & ((1 << width) - 1))
        if self.isNumeric(value):
            return self.numExpr(value)
        return self.capture(value)

    def numIsName(self, node):
        """True for a signal or variable name, that Verilog can index."""
        if isinstance(node, ast.Attribute) and node.attr in ('val', 'next'):
            node = node.value
        return isinstance(node, ast.Name) and not self.numStatic(node)[0]

    def numSliceFormat(self, node):
        """The format of a static slice of a numeric value, or None."""
        obj = getattr(node.value, 'numfmt', node.value.obj)
        bits = self.numIndexBits(node, obj)
        if bits is None:
            return None
        fmt = proto_of(obj)
        return fmt[bits[0] + fmt.low:bits[1] + fmt.low]

    def numDifference(self, a, b):
        """The static value of a - b, for bounds as j + 4 and j, or
        None."""
        if ast.dump(a) == ast.dump(b):
            return 0
        static_a, va = self.numStatic(a)
        static_b, vb = self.numStatic(b)
        if static_a and static_b:
            try:
                return int(va) - int(vb)
            except (TypeError, ValueError):
                return None
        for node, sign in ((a, 1), (b, -1)):
            if not isinstance(node, ast.BinOp) or \
                    not isinstance(node.op, (ast.Add, ast.Sub)):
                continue
            static_l, vl = self.numStatic(node.left)
            static_r, vr = self.numStatic(node.right)
            add = isinstance(node.op, ast.Add)
            if static_r and isinstance(vr, int):
                # (x + c) - b or a - (x + c)
                rest = (node.left, b) if sign > 0 else (a, node.left)
                c = vr if add else -vr
            elif static_l and isinstance(vl, int) and add:
                rest = (node.right, b) if sign > 0 else (a, node.right)
                c = vl
            else:
                continue
            d = self.numDifference(*rest)
            if d is not None:
                return d + sign * c
        return None

    def numVariableSlice(self, node, obj, fmt, simple):
        """A read of a slice with variable bounds, and a static width."""
        lower, upper = node.slice.lower, node.slice.upper
        width = None
        if lower is not None and upper is not None:
            width = self.numDifference(lower, upper)
        if width is None or not 0 < width <= len(fmt):
            self.raiseError(node, _error.NotSupported,
                            "numeric slice with a variable width")
        sliced = fmt[fmt.low + width:fmt.low]
        node.numfmt = sliced
        low = fmt.low
        if not simple:
            code, _ = self.numCall(
                node, 'vslice',
                lambda x, j: raw_value(sliced, x._val >> (j - low)),
                [self.numOperand(node.value), self.numOperand(upper)],
                (width,))
            self.write(code)
            return
        signed = sliced.is_signed
        if signed:
            self.write("$signed(")
        self.visit(node.value)
        if low:
            self.write("[(%s) - (%s) +: %d]" % (self.capture(upper), low,
                                                width))
        else:
            self.write("[%s +: %d]" % (self.capture(upper), width))
        if signed:
            self.write(")")

    def numSubscript(self, node):
        """Index or slice of a numeric value."""
        obj = getattr(node.value, 'numfmt', node.value.obj)
        fmt = proto_of(obj)
        simple = self.numIsName(node.value)
        load = isinstance(node.ctx, ast.Load)
        if load and isinstance(node.slice, ast.Slice):
            sliced = self.numSliceFormat(node)
            if sliced is not None:
                node.numfmt = sliced
        if not isinstance(node.slice, ast.Slice):
            index = node.slice
            static, i = self.numStatic(index)
            if not simple:
                code, _ = self.numCall(node, 'index',
                                       lambda x, k: x[k],
                                       [self.numOperand(node.value),
                                        self.numOperand(index)])
                self.write(code)
                return
            self.visit(node.value)
            if static:
                self.write("[%s]" % (int(i) - fmt.low))
            elif fmt.low:
                self.write("[(%s) - (%s)]" % (self.capture(index), fmt.low))
            else:
                self.write("[%s]" % self.capture(index))
            return
        bits = self.numIndexBits(node, obj)
        if bits is None:
            if load:
                self.numVariableSlice(node, obj, fmt, simple)
                return
            # an assignment to a slice: the slice of the Verilog vector
            self.visit(node.value)
            lower, upper = node.slice.lower, node.slice.upper
            high = "%s" % len(fmt) if lower is None else \
                "(%s) - (%s)" % (self.capture(lower), fmt.low)
            low = "0" if upper is None else \
                "(%s) - (%s)" % (self.capture(upper), fmt.low)
            self.write("[%s-1:%s]" % (high, low))
            return
        high, low = bits
        if not simple:
            i, j = high + fmt.low, low + fmt.low
            code, _ = self.numCall(node, 'slice', lambda x: x[i:j],
                                   [self.numOperand(node.value)], (i, j))
            self.write(code)
            return
        whole = (high, low) == (len(fmt), 0)
        signed = load and not whole and node.numfmt.is_signed
        if signed:
            self.write("$signed(")
        self.visit(node.value)
        if not whole:
            self.write("[%s:%s]" % (high - 1, low))
        if signed:
            self.write(")")

    def numStaticTests(self, tests, else_):
        """The tests and else suite of an if, without the branches that a
        static numeric test (as x.is_signed) excludes: their code may be
        impossible to convert, as the negation of an unsigned value."""
        result = []
        for test, suite in tests:
            attrs = [n for n in ast.walk(test) if
                     isinstance(n, ast.Attribute) and n.attr in _num_attrs]
            static, value = self.numStatic(test) if attrs else (False, None)
            if not static:
                result.append((test, suite))
            elif value:
                return result, suite
        return result, else_

    def numWideInt(self, node, bits):
        """The Verilog code of int() of a numeric value, as a signed value
        of the given width (wider than a Verilog integer)."""
        def wide(value):
            if isinstance(value, sfixba):
                # rounds as int() does
                value = value.resize(value.high, 0)
            return sintba(value, bits)
        code, _ = self.numCall(node, 'int%d' % bits, wide,
                               [self.numOperand(node)], params=(bits,))
        return code

    def numPrintValue(self, node, conv=str, spec=''):
        """$write statements for a value printed with a format spec."""
        static, value = self.numStatic(node)
        if static and not _isNumeric(value):
            if conv is int:
                value = int(value)
            self.write('$write("%s");' %
                       _verilog_string(format(value, spec)))
            return
        obj = getattr(node, 'obj', None)
        if isinstance(node, ast.Name) and node.id in self.tree.vardict:
            # the type of the variable: the analyzer gives bool to the
            # constants 0 and 1
            obj = self.tree.vardict[node.id]
        if conv is int:
            spec = 'd'
        if is_numeric(obj):
            if conv is int:
                bits = _signedBits(node)
                if bits > 32:
                    code = self.numWideInt(node, bits)
                    self.write('$write("%%0d", %s);' % code)
                    return
                code, _ = self.numCall(node, 'int', _num_int,
                                       [self.numOperand(node)])
                self.write('$write("%%0d", %s);' % code)
                return
            self.numPrintNumeric(node, spec)
            return
        if isinstance(obj, str):
            self.write('$write(')
            self.context = _context.PRINT
            self.visit(node)
            self.context = _context.UNKNOWN
            self.write(');')
            return
        isbool = isinstance(obj, bool) or \
            (isinstance(obj, _Signal) and obj._type is bool)
        if isbool and spec in ('', 's'):
            self.write('if (%s)' % self.capture(node))
            self.writeline()
            self.write('    $write("True");')
            self.writeline()
            self.write('else')
            self.writeline()
            self.write('    $write("False");')
            return
        if isinstance(obj, EnumItemType) and spec in ('', 's'):
            tipe = obj._type
            self.write('case (%s)' % self.capture(node))
            self.indent()
            for n in tipe._names:
                self.writeline()
                item = getattr(tipe, n)
                self.write("'b%s: " % item._val)
                self.write('$write("%s");' % n)
            self.dedent()
            self.writeline()
            self.write("endcase")
            return
        isint = isinstance(obj, (int, _PyInt)) or isbool or \
            (isinstance(obj, _Signal) and obj._type is int) or \
            (isinstance(node, ast.Call) and
             self.getObj(node.func) is now)
        if spec == 'd' or (isint and spec in ('', 's')):
            if not (isint or isinstance(obj, (intbv, _Signal))):
                self.raiseError(node, _error.UnsupportedType,
                                "%s formatting of %s" % (spec, type(obj)))
            self.write('$write("%%0d", %s);' % self.capture(node))
            return
        if spec in ('', 's') and not isint:
            self.write('$write("%%h", %s);' % self.capture(node))
            return
        self.raiseError(node, _error.UnsupportedType,
                        "format %s of %s" % (spec, type(obj).__name__))

    def numPrintBits(self, node, op, i, j):
        """The Verilog code of the bits [i:j] of a numeric value."""
        fmt = proto_of(op.proto)
        if self.numIsName(node):
            return "%s[%s:%s]" % (op.expr, i - fmt.low - 1, j - fmt.low)
        code, _ = self.numCall(node, 'slice', lambda x: x[i:j], [op],
                               (i, j))
        return code

    def numPrintNumeric(self, node, spec):
        op = self.numOperand(node)
        fmt = op.proto if isinstance(op, Dynamic) else op
        fmt = proto_of(fmt)
        if not isinstance(op, Dynamic):
            try:
                text = format(op, spec)
            except ValueError as e:
                self.raiseError(node, _error.UnsupportedType, str(e))
            self.write('$write("%s");' % _verilog_string(text))
            return
        if spec in ('', 's'):
            high, low = fmt.high, fmt.low
            if isinstance(fmt, sfixba) and (high, low) != (1, 0) and \
                    low < 0 < high:
                self.write('$write("%%b.%%b", %s, %s);' %
                           (self.numPrintBits(node, op, high, 0),
                            self.numPrintBits(node, op, 0, low)))
                return
            if isinstance(fmt, sfixba) and (high, low) == (1, 0):
                self.write('$write("0");')
                return
            prefix = '.' if isinstance(fmt, sfixba) and high == 0 else ''
            self.write('$write("%s%%b", %s);' % (prefix, op.expr))
            return
        radix = {'b': (1, 'b'), 'o': (3, 'o'), 'x': (4, 'h')}
        if isinstance(fmt, sfixba):
            if spec in radix:
                n, code = radix[spec]
                parts = [self.numCall(node, name, func, [op], (n,))[0]
                         for name, func in
                         (('fwhole', lambda x: _num_fixed_part(x, n, True)),
                          ('ffrac', lambda x: _num_fixed_part(x, n, False)))]
                self.write('$write("%%%s.%%%s", %s, %s);' %
                           (code, code, parts[0], parts[1]))
                return
            match = _F_SPEC.match(spec)
            if match is not None:
                width, precision = match.groups()
                self.numPrintDecimal(node, op, fmt, int(width or 0),
                                     None if precision is None
                                     else int(precision))
                return
        elif spec == 'd':
            if type(fmt) is bitarray:
                self.raiseError(node, _error.UnsupportedType,
                                "format d of raw bits (bitarray): they "
                                "have no numeric value")
            self.write('$write("%%0d", %s);' % op.expr)
            return
        elif spec in radix:
            n, code = radix[spec]
            digits = -(-(fmt.high - fmt.low) // n)
            value, _ = self.numCall(node, 'digits',
                                    lambda x: _num_masked(x, digits * n),
                                    [op], (digits * n,))
            self.write('$write("%%%s", %s);' % (code, value))
            return
        self.raiseError(node, _error.UnsupportedType,
                        "format %s of %s" % (spec, type(fmt).__name__))

    def numPrintDecimal(self, node, op, fmt, width, precision):
        """$write statements for format(x, '[width][.precision]f') of an
        sfixba x: the exact decimal value, rounded half to even."""
        places = max(-fmt.low, 0)
        if precision is None:
            precision = places
        # the digits computed: the rest of the precision is zeros
        digits = min(precision, places)
        extra = precision - digits
        tail = precision + 1 if precision else 0

        def call(name, func, params=(), bits=None):
            """The code of func(the digits); an unsigned value of bits
            bits, as a Verilog function returns an integer in 32."""
            if bits is None:
                def body(x):
                    return func(_num_fixed_decimal(x, places, digits))
            else:
                def body(x):
                    return raw_value(uintba(0, max(bits, 1)),
                                     func(_num_fixed_decimal(x, places,
                                                             digits)))
            code, _ = self.numCall(node, name, body, [op],
                                   (places, digits, bits) + params)
            return code

        def write_sign():
            neg, _ = self.numCall(node, 'isneg', lambda x: x._val < 0, [op])
            self.write('if (%s)' % neg)
            self.indent()
            self.writeline()
            self.write('$write("-");')
            self.dedent()
            self.writeline()

        # the width: spaces before the sign, as many as the number of
        # integer digits and the sign leave
        largest = (1 << (fmt.high - fmt.low - 1)) * \
            (5 ** places if fmt.low < 0 else 1 << fmt.low)
        largest = largest // 10 ** (places - digits) + 1
        most = len(str(largest)) - digits
        if width > 1 + tail:
            neg, _ = self.numCall(node, 'isneg', lambda x: x._val < 0, [op])
            for sign in (1, 0):
                self.write('if (%s) begin' % neg if sign else 'else begin')
                self.indent()
                first = True
                for k in range(1, max(most, 1) + 1):
                    pad = width - (sign + k + tail)
                    if pad <= 0:
                        break
                    limit = 10 ** (k + digits)
                    test = call('flt', lambda q, limit=limit: q < limit,
                                (limit,))
                    self.writeline()
                    self.write('%sif (%s)' % ('' if first else 'else ', test))
                    self.write(' $write("%s");' % (' ' * pad))
                    first = False
                if sign:
                    self.writeline()
                    self.write('$write("-");')
                self.dedent()
                self.writeline()
                self.write('end')
                self.writeline()
        else:
            write_sign()
        self.write('$write("%%0d", %s);' %
                   call('fint', lambda q: q // 10 ** digits,
                        bits=(largest // 10 ** digits).bit_length()))
        if precision:
            self.writeline()
            self.write('$write(".");')
        if digits:
            self.writeline()
            self.write('$write("%%0%dd", %s);' %
                       (digits, call('ffrac', lambda q: q % 10 ** digits,
                                     bits=(10 ** digits).bit_length())))
        if extra:
            self.writeline()
            self.write('$write("%s");' % ('0' * extra))

    def numPrintJoinedStr(self, node):
        """$write statements for an f-string."""
        for value in node.values:
            if isinstance(value, ast.Constant):
                self.write('$write("%s");' % _verilog_string(str(value.value)))
                self.writeline()
                continue
            if value.conversion not in (-1, 115):
                self.raiseError(node, _error.UnsupportedType,
                                "conversion %s" % chr(value.conversion))
            spec = ''
            if value.format_spec is not None:
                parts = value.format_spec.values
                if len(parts) != 1 or not isinstance(parts[0], ast.Constant):
                    self.raiseError(node, _error.UnsupportedType,
                                    "computed format specification")
                spec = parts[0].value
            self.numPrintValue(value.value, str, spec)
            self.writeline()


class _ConvertVisitor(_NumericVisitorMixin, ast.NodeVisitor, _ConversionMixin):

    def __init__(self, tree, buf):
        self.tree = tree
        self.buf = buf
        self.returnLabel = tree.name
        self.ind = ''
        self.isSigAss = False
        self.okSigAss = True
        self.labelStack = []
        self.context = _context.UNKNOWN

    def raiseError(self, node, kind, msg=""):
        lineno = self.getLineNo(node)
        info = "in file %s, line %s:\n    " % \
               (self.tree.sourcefile, self.tree.lineoffset + lineno)
        raise ToVerilogError(kind, msg, info)

    def write(self, arg):
        self.buf.write("%s" % arg)

    def writeline(self, nr=1):
        for i in range(nr):
            self.buf.write("\n%s" % self.ind)

    def writeDoc(self, node):
        assert hasattr(node, 'doc')
        doc = _makeDoc(node.doc, self.ind)
        self.write(doc)
        self.writeline()

    def indent(self):
        self.ind += ' ' * 4

    def dedent(self):
        self.ind = self.ind[:-4]

    def IntRepr(self, n, radix=''):
        return _intRepr(n, radix)

    def writeDeclaration(self, obj, name, dir):
        if dir:
            dir = dir + ' '
        if type(obj) is bool:
            self.write("%s%s" % (dir, name))
        elif isinstance(obj, int):
            if dir == "input ":
                self.write("input %s;" % name)
                self.writeline()
            self.write("integer %s" % name)
        elif isinstance(obj, float):
            if dir == "input ":
                self.write("input %s;" % name)
                self.writeline()
            self.write("real %s" % name)
        elif isinstance(obj, _Ram):
            self.write("reg [%s-1:0] %s [0:%s-1]" % (obj.elObj._nrbits, name, obj.depth))
        elif hasattr(obj, '_nrbits'):
            s = ""
            if isinstance(obj, (intbv, _Signal)):
                if obj._min is not None and obj._min < 0:
                    s = "signed "
            elif _isNumeric(obj) and obj.is_signed:
                s = "signed "
            self.write("%s%s[%s-1:0] %s" % (dir, s, obj._nrbits, name))
        else:
            raise AssertionError("var %s has unexpected type %s" % (name, type(obj)))
        # initialize regs
        # if dir == 'reg ' and not isinstance(obj, _Ram):
        # disable for cver
        if False:
            if isinstance(obj, EnumItemType):
                inival = obj._toVerilog()
            else:
                inival = int(obj)
            self.write(" = %s;" % inival)
        else:
            self.write(";")

    def writeDeclarations(self):
        for name, obj in self.tree.vardict.items():
            if name in self.numConstants():
                continue
            if not check_correct_identifier(name):
                raise ToVerilogError(_error.ReservedWord, name)
            self.writeline()
            self.writeDeclaration(obj, name, "reg")

    def writeAlwaysHeader(self):
        assert self.tree.senslist
        senslist = self.tree.senslist
        self.write("always ")
        self.writeSensitivityList(senslist)
        self.write(" begin: %s" % self.tree.name)
        self.indent()

    def writeSensitivityList(self, senslist):
        sep = ', '
        if toVerilog.standard == '1995':
            sep = ' or '
        self.write("@(")
        for e in senslist[:-1]:
            self.write(e._toVerilog())
            self.write(sep)
        self.write(senslist[-1]._toVerilog())
        self.write(")")

    def visit_BinOp(self, node):
        if self.wideIntOpen(node):
            self.visit_BinOp_(node)
            self.write(")")
        else:
            self.visit_BinOp_(node)

    def wideIntOpen(self, node):
        """ A wide Python int expression is computed at the width of its
        value: a signed zero of that width makes it the width of the whole
        expression, which a self-determined context (a $write argument)
        would otherwise not give. """
        if isinstance(getattr(node, 'obj', None), _PyInt):
            self.write("(%d'sd0 + " % len(node.obj))
            return True
        return False

    def visit_BinOp_(self, node):
        if isinstance(node.op, ast.Mod) and self.context == _context.PRINT:
            self.visit(node.left)
            self.write(", ")
            self.visit(node.right)
        elif self.isNumeric(node) or self.isNumeric(node.left) or \
                self.isNumeric(node.right):
            self.numBinOp(node)
        elif isinstance(node.op, (ast.FloorDiv, ast.Mod)) and \
                (self._mayBeNegative(node.left) or
                 self._mayBeNegative(node.right)):
            self.floorDivMod(node)
        else:
            # no $signed(...) around a signed shift: it would make the
            # expression self-determined, so (a - b) >>> 1 would be
            # computed at the operands' width and overflow; the signed
            # operands already make the shift arithmetic
            self.context = None
            if node.signed:
                self.context = _context.SIGNED
            self.write("(")
            self.visit(node.left)
            self.write(" %s " % opmap[type(node.op)])
            self.visit(node.right)
            self.write(")")
            self.context = None

    @staticmethod
    def _mayBeNegative(node):
        obj = node.obj
        if isinstance(obj, _Signal):
            obj = obj._init
        if isinstance(obj, bool):
            return False
        if isinstance(obj, intbv):
            return obj.min is not None and obj.min < 0
        if isinstance(obj, int):
            if isinstance(node, ast.Constant):
                return node.value < 0
            if isinstance(node, ast.UnaryOp) and \
                    isinstance(node.op, ast.USub) and \
                    isinstance(node.operand, ast.Constant):
                return node.operand.value > 0
            return True
        return False

    def floorDivMod(self, node):
        """ Python's // and % floor; Verilog's / and % truncate. When the
        signs differ and the division is not exact, the quotient is one
        less and the remainder takes the divisor's sign. """
        def operand(n):
            self.context = None
            if node.signed:
                self.context = _context.SIGNED
            self.visit(n)
            self.context = None

        def expr(op):
            self.write("(")
            operand(node.left)
            self.write(" %s " % op)
            operand(node.right)
            self.write(")")

        self.write("(((")
        expr("%")
        self.write(" != 0) && ((")
        operand(node.left)
        self.write(" < 0) != (")
        operand(node.right)
        self.write(" < 0))) ? ")
        if isinstance(node.op, ast.FloorDiv):
            self.write("(")
            expr("/")
            self.write(" - 1) : ")
            expr("/")
        else:
            self.write("(")
            expr("%")
            self.write(" + ")
            operand(node.right)
            self.write(") : ")
            expr("%")
        self.write(")")

    def checkOpWithNegIntbv(self, node, op):
        if op in ("+", "-", "*", "~", "&&", "||", "!"):
            return
        if isinstance(node, ast.Name):
            o = node.obj
            if isinstance(o, (_Signal, intbv)) and o.min is not None and o.min < 0:
                self.raiseError(node, _error.NotSupported,
                                "negative intbv with operator %s" % op)

    def visit_BoolOp(self, node):
        self.write("(")
        self.visit(node.values[0])
        for n in node.values[1:]:
            self.write(" %s " % opmap[type(node.op)])
            self.visit(n)
        self.write(")")

    def visit_UnaryOp(self, node):
        if not isinstance(node.op, ast.Not) and \
                self.isNumeric(node.operand):
            self.numUnaryOp(node)
            return
        wide = self.wideIntOpen(node)
        self.write("(%s" % opmap[type(node.op)])
        self.visit(node.operand)
        self.write(")")
        if wide:
            self.write(")")

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Store):
            self.setAttr(node)
        else:
            self.getAttr(node)

    def setAttr(self, node):
        assert node.attr == 'next'
        self.isSigAss = self.okSigAss
        self.visit(node.value)

    def getAttr(self, node):
        if isinstance(node.value, ast.Subscript):
            self.setAttr(node)
            return

        assert isinstance(node.value, ast.Name), node.value
        n = node.value.id
        if n in self.tree.symdict:
            obj = self.tree.symdict[n]
        elif n in self.tree.vardict:
            obj = self.tree.vardict[n]
        else:
            raise AssertionError("object not found")
        if isinstance(obj, _Signal):
            if node.attr == 'next':
                self.isSigAss = self.okSigAss
                self.visit(node.value)
            elif node.attr in ('posedge', 'negedge'):
                self.write(node.attr)
                self.write(' ')
                self.visit(node.value)
            elif node.attr == 'val':
                self.visit(node.value)
        if is_numeric(obj):
            if node.attr in _num_attrs:
                self.write(self.numLiteral(node.obj))
        elif isinstance(obj, (_Signal, intbv)):
            if node.attr in ('min', 'max'):
                self.write("%s" % node.obj)
        if isinstance(obj, EnumType):
            assert hasattr(obj, node.attr)
            e = getattr(obj, node.attr)
            self.write(e._toVerilog())

    def visit_Assert(self, node):
        self.write("if (")
        self.visit(node.test)
        self.write(" !== 1) begin")
        self.indent()
        self.writeline()
        self.write('$display("*** AssertionError ***");')
        # self.writeline()
        # self.write('$finish;')
        self.dedent()
        self.writeline()
        self.write("end")

    def visit_Assign(self, node):
        # shortcut for expansion of ROM in case statement
        if isinstance(node.value, ast.Subscript) and \
                not isinstance(node.value.slice, ast.Slice) and \
                isinstance(node.value.value.obj, _Rom):
            rom = node.value.value.obj.rom
            #            self.write("// synthesis parallel_case full_case")
            #            self.writeline()
            self.write("case (")
            self.visit(node.value.slice)
            self.write(")")
            self.indent()
            for i, n in enumerate(rom):
                self.writeline()
                if i == len(rom) - 1:
                    self.write("default: ")
                else:
                    self.write("%s: " % i)
                self.visit(node.targets[0])
                if self.isSigAss:
                    self.write(' <= ')
                    self.isSigAss = False
                else:
                    self.write(' = ')
                s = self.IntRepr(n)
                self.write("%s;" % s)
            self.dedent()
            self.writeline()
            self.write("endcase")
            return
        elif isinstance(node.value, ast.ListComp):
            # skip list comprehension assigns for now
            return
        if self.numTarget(node.targets[0]) is not None:
            self.numAssign(node, node.targets[0], node.value)
            return
        # default behavior
        self.visit(node.targets[0])
        if self.isSigAss:
            self.write(' <= ')
            self.isSigAss = False
        else:
            self.write(' = ')
        self.visit(node.value)
        self.write(';')

    def visit_AugAssign(self, node, *args):
        if self.numTarget(node.target) is not None:
            self.numAugAssign(node)
            return
        # XXX apparently no signed context required for augmented assigns
        self.visit(node.target)
        self.write(" = ")
        if isinstance(node.op, (ast.FloorDiv, ast.Mod)) and \
                (self._mayBeNegative(node.target) or
                 self._mayBeNegative(node.value)):
            # floors, as Python does: as the binary operator
            binop = ast.BinOp(left=node.target, op=node.op, right=node.value)
            binop.signed = getattr(node, 'signed', False)
            self.floorDivMod(binop)
        else:
            self.visit(node.target)
            self.write(" %s " % opmap[type(node.op)])
            self.visit(node.value)
        self.write(";")

    def visit_Break(self, node, ):
        self.write("disable %s;" % self.labelStack[-2])

    def visit_Call(self, node):
        self.context = None
        if hasattr(node, 'forced'):
            # the design is one module: the forced signal is one of its own
            sig, kind = node.forced
            if kind == 'release':
                self.write("release %s;" % sig._name)
                return
            self.write("force %s = " % sig._name)
            self.visit(node.args[0])
            self.write(";")
            return
        fn = node.func
        # assert isinstance(fn, astNode.Name)
        f = self.getObj(fn)

        if f is print:
            self.visit_Print(node)
            return
        if self.numCallNode(node, f):
            return

        opening, closing = '(', ')'
        if f is bool:
            self.write("(")
            self.visit(node.args[0])
            self.write(" != 0)")
            # self.write(" ? 1'b1 : 1'b0)")
            return
        elif f is len:
            val = self.getVal(node)
            self.require(node, val is not None, "cannot calculate len")
            self.write(repr(val))
            return
        elif f is now:
            self.write("$time")
            return
        elif f is ord:
            opening, closing = '', ''
            node.args[0].value = str(ord(node.args[0].value))
        elif f is int:
            opening, closing = '', ''
            # convert number argument to integer
            if _isNum(node.args[0]):
                node.args[0].value = int(node.args[0].value)
        elif f in (intbv, modbv):
            self.visit(node.args[0])
            return
        elif f in raw_bits_methods:
            # .signed()/.unsigned(): raw bits (unsigned), the same or with
            # a leading 0
            if len(node.obj) > len(fn.value.obj):
                self.write("{1'b0, ")
                self.visit(fn.value)
                self.write("}")
            elif fn.value.signed:
                self.write("$unsigned(")
                self.visit(fn.value)
                self.write(")")
            else:
                self.visit(fn.value)
        elif f in to_signed_methods:
            # to_signed(): the value, signed (a leading 0 when unsigned)
            arg = node.args[0]
            if arg.signed:
                self.visit(arg)
            elif len(node.obj) > len(arg.obj):
                self.write("$signed({1'b0, ")
                self.visit(arg)
                self.write("})")
            else:
                self.write("$signed(")
                self.visit(arg)
                self.write(")")
            return
        elif f in to_unsigned_methods:
            # to_unsigned(): the bits read as unsigned (an sfixba's became
            # .abs() in the analyzer)
            arg = node.args[0]
            if arg.signed:
                self.write("$unsigned(")
                self.visit(arg)
                self.write(")")
            else:
                self.visit(arg)
            return
        elif f == intbv.signed:
            # note equality comparison; comes from a getattr
            opening, closing = '', ''
            if not fn.value.signed:
                opening, closing = "$signed(", ")"
            self.write(opening)
            self.visit(fn.value)
            self.write(closing)
        elif (type(f) in (type,)) and issubclass(f, Exception):
            self.write(f.__name__)
        elif f in (posedge, negedge):
            opening, closing = ' ', ''
            self.write(f.__name__)
        elif f is concat:
            opening, closing = '{', '}'
        elif f is delay:
            self.visit(node.args[0])
            return
        elif hasattr(node, 'tree'):
            self.write(node.tree.name)
        else:
            self.write(f.__name__)
        if node.args:
            self.write(opening)
            self.visit(node.args[0])
            for arg in node.args[1:]:
                self.write(", ")
                self.visit(arg)
            self.write(closing)
        if hasattr(node, 'tree'):
            if node.tree.kind == _kind.TASK:
                Visitor = _ConvertTaskVisitor
            else:
                Visitor = _ConvertFunctionVisitor
            v = Visitor(node.tree, self.funcBuf)
            v.visit(node.tree)

    def write_obj(self, obj):
        if obj is None:
            # NameConstant
            self.write(nameconstant_map[obj])
        elif isinstance(obj, bool):
            self.write(nameconstant_map[obj])
        elif isinstance(obj, int):
            # Num
            if self.context == _context.PRINT:
                self.write('"%s"' % obj)
            else:
                self.write(self.IntRepr(obj))
        elif isinstance(obj, str):
            # Str
            s = obj
            if self.context == _context.PRINT:
                self.write('"%s"' % s)
            elif len(s) == s.count('0') + s.count('1'):
                self.write("%s'b%s" % (len(s), s))
            else:
                self.write(s)

    def visit_Compare(self, node):
        if any(self.isNumeric(n) for n in [node.left] + node.comparators):
            self.numCompare(node)
            return
        pre, suf = "(", ")"
        op, right = node.ops[0], node.comparators[0]
        self.context = None
        if node.signed:
            self.context = _context.SIGNED
        if isinstance(op, (ast.In, ast.NotIn)):
            if isinstance(op, ast.NotIn):
                in_pre = "%s (" % opmap[ast.Not]
                in_suf = ")"
            else:
                in_pre = "("
                in_suf = ")"

            isRomInfo = False
            if isinstance(right, ast.Tuple):
                items = right.elts
            elif isinstance(right, ast.Name) and \
                    right.id in self.tree.symdict and \
                    isinstance(self.tree.symdict[right.id], tuple):
                n = right.id
                items = self.tree.symdict[right.id]
                isRomInfo = True
            else:
                raise ToVerilogError("'in' rigth operand not valid. It "
                                     "must be a tuple: %s" %
                                     ast.dump(node))
            operand = " %s" % opmap[ast.Or]
            self.write(in_pre)
            for idx, item in enumerate(items):
                if idx + 1 >= len(items):
                    operand = ""
                self.write(pre)
                self.visit(node.left)
                self.write(" %s " % opmap[ast.Eq])
                if isRomInfo:
                    self.write("%s[%d]" % (n, idx))
                else:
                    self.visit(item)
                self.write(suf)
                self.write(operand)
                if idx + 1 < len(items):
                    self.writeline()
                    self.write("        ")
            self.write(in_suf)
        else:
            self.write(pre)
            self.visit(node.left)
            self.write(" %s " % opmap[type(op)])
            self.visit(right)
            self.write(suf)
        self.context = None

    def visit_Constant(self, node):
        if node.value is None:
            # NameConstant
            self.write(nameconstant_map[node.obj])
        elif isinstance(node.value, bool):
            self.write(nameconstant_map[node.obj])
        elif isinstance(node.value, int):
            # Num
            if self.context == _context.PRINT:
                self.write('"%s"' % node.value)
            else:
                self.write(self.IntRepr(node.value))
        elif isinstance(node.value, float):
            self.write(repr(node.value))
        elif isinstance(node.value, str):
            # Str
            s = node.value
            if self.context == _context.PRINT:
                self.write('"%s"' % s)
            elif len(s) == s.count('0') + s.count('1'):
                self.write("%s'b%s" % (len(s), s))
            else:
                self.write(s)

    def visit_Continue(self, node):
        self.write("disable %s;" % self.labelStack[-1])

    def visit_Expr(self, node):
        expr = node.value
        # docstrings on unofficial places
        if _isStr(expr):
            doc = _makeDoc(expr.value, self.ind)
            self.write(doc)
            return
        # skip extra semicolons
        if isinstance(expr, ast.Constant):
            return
        self.visit(expr)
        # ugly hack to detect an orphan "task" call
        if isinstance(expr, ast.Call) and hasattr(expr, 'tree'):
            self.write(';')

    def visit_IfExp(self, node):
        if self.isNumeric(node.body) or self.isNumeric(node.orelse):
            target = node.body.obj if self.isNumeric(node.body) \
                else node.orelse.obj
            self.write(self.numConvert(node, target))
            return
        self.visit(node.test)
        self.write(' ? ')
        self.visit(node.body)
        self.write(' : ')
        self.visit(node.orelse)

    def visit_For(self, node):
        self.labelStack.append(node.breakLabel)
        self.labelStack.append(node.loopLabel)
        var = node.target.id
        cf = node.iter
        f = self.getObj(cf.func)
        args = cf.args
        assert len(args) <= 3
        if f is range:
            cmp = '<'
            op = '+'
            oneoff = ''
            if len(args) == 1:
                start, stop, step = None, args[0], None
            elif len(args) == 2:
                start, stop, step = args[0], args[1], None
            else:
                start, stop, step = args
        else:  # downrange
            cmp = '>='
            op = '-'
            oneoff = '-1'
            if len(args) == 1:
                start, stop, step = args[0], None, None
            elif len(args) == 2:
                start, stop, step = args[0], args[1], None
            else:
                start, stop, step = args
        if node.breakLabel.isActive:
            self.write("begin: %s" % node.breakLabel)
            self.writeline()
        self.write("for (%s=" % var)
        if start is None:
            self.write("0")
        else:
            self.visit(start)
        self.write("%s; %s%s" % (oneoff, var, cmp))
        if stop is None:
            self.write("0")
        else:
            self.visit(stop)
        self.write("; %s=%s%s" % (var, var, op))
        if step is None:
            self.write("1")
        else:
            v = self.getVal(step)
            self.require(node, v >= 0, "step should be >= 0")
            self.visit(step)
        self.write(") begin")
        if node.loopLabel.isActive:
            self.write(": %s" % node.loopLabel)
        self.indent()
        self.visit_stmt(node.body)
        self.dedent()
        self.writeline()
        self.write("end")
        if node.breakLabel.isActive:
            self.writeline()
            self.write("end")
        self.labelStack.pop()
        self.labelStack.pop()

    def visit_FunctionDef(self, node):
        raise AssertionError("To be implemented in subclass")

    def visit_If(self, node):
        if node.ignore:
            return
        if node.isCase:
            self.mapToCase(node)
        else:
            self.mapToIf(node)

    def visit_Match(self, node):
        self.write("case (")
        self.visit(node.subject)
        self.write(")")
        self.indent()
        for case in node.cases:
            self.visit(case)
            self.writeline()

        self.dedent()
        self.writeline()
        self.write("endcase")

    def visit_match_case(self, node):
        pattern = node.pattern
        self.visit(pattern)

        self.write(": begin ")
        self.indent()
        # Write all the multiple assignment per case
        for stmt in node.body:
            self.writeline()
            self.visit(stmt)
        self.dedent()
        self.writeline()
        self.write("end")

    def visit_MatchValue(self, node):
        item = node.value
        obj = self.getObj(item)

        if isinstance(obj, EnumItemType):
            itemRepr = obj._toVerilog()
        else:
            itemRepr = self.IntRepr(item.value, radix='hex')

        self.write(itemRepr)

    def visit_MatchSingleton(self, node):
        raise AssertionError("Unsupported Match type %s " % (type(node)))

    def visit_MatchSequence(self, node):
        raise AssertionError("Unsupported Match type %s " % (type(node)))

    def visit_MatchStar(self, node):
        raise AssertionError("Unsupported Match type %s " % (type(node)))

    def visit_MatchMapping(self, node):
        raise AssertionError("Unsupported Match type %s " % (type(node)))

    def visit_MatchClass(self, node):
        for pattern in node.patterns:
            self.visit(pattern)

    def visit_MatchAs(self, node):
        if node.name is None and node.pattern is None:
            self.write("default")
        else:
            raise AssertionError("Unknown name %s or pattern %s" % (node.name, node.pattern))

    def visit_MatchOr(self, node):
        for i, pattern in enumerate(node.patterns):
            self.visit(pattern)
            if not i == len(node.patterns) - 1:
                self.write(" | ")

    def mapToCase(self, node, *args):
        var = node.caseVar
        caseType = "case"
        if isinstance(node.caseItem, EnumItemType):
            if node.caseItem._type._encoding in ('one_hot', 'one_cold'):
                caseType = "casez"
        self.write("%s (" % caseType)
        self.visit(var)
        self.write(")")
        self.indent()
        for test, suite in node.tests:
            # Added
            suf = ","
            for idx, (_, item) in enumerate(test.case):
                if isinstance(item, EnumItemType):
                    itemRepr = item._toVerilog(dontcare=True)
                else:
                    if isinstance(item, str):
                        item = self.tree.symdict[item]
                    itemRepr = self.IntRepr(item, radix='hex')
                if idx + 1 >= len(test.case):
                    suf = ": begin"
                self.writeline()
                self.write("%s%s" % (itemRepr, suf))
            self.indent()
            self.visit_stmt(suite)
            self.dedent()
            self.writeline()
            self.write("end")
        if node.else_:
            self.writeline()
            self.write("default: begin")
            self.indent()
            self.visit_stmt(node.else_)
            self.dedent()
            self.writeline()
            self.write("end")
        self.dedent()
        self.writeline()
        self.write("endcase")

    def mapToIf(self, node, *args):
        tests, else_ = self.numStaticTests(node.tests, node.else_)
        if not tests:
            self.write("begin")
            self.indent()
            self.visit_stmt(else_)
            self.dedent()
            self.writeline()
            self.write("end")
            return
        first = True
        for test, suite in tests:
            if first:
                ifstring = "if ("
                first = False
            else:
                ifstring = "else if ("
                self.writeline()
            self.write(ifstring)
            self.visit(test)
            self.write(") begin")
            self.indent()
            self.visit_stmt(suite)
            self.dedent()
            self.writeline()
            self.write("end")
        if else_:
            self.writeline()
            self.write("else begin")
            self.indent()
            self.visit_stmt(else_)
            self.dedent()
            self.writeline()
            self.write("end")

    def visitKeyword(self, node, *args):
        self.visit(node.expr)

    def visit_Module(self, node, *args):
        for stmt in node.body:
            self.visit(stmt)

    def visit_ListComp(self, node):
        # do nothing
        pass

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Store):
            self.setName(node)
        else:
            self.getName(node)

    def setName(self, node):
        self.write(node.id)

    def getName(self, node):
        n = node.id
        addSignBit = False
        isMixedExpr = (not node.signed) and (self.context == _context.SIGNED)
        if n in self.numConstants():
            s = raw_literal(self.numConstants()[n])
        elif n in self.tree.vardict:
            addSignBit = isMixedExpr
            s = n
        elif n in self.tree.argnames:
            assert n in self.tree.symdict
            addSignBit = isMixedExpr
            s = n
        elif n in self.tree.symdict:
            obj = self.tree.symdict[n]
            if isinstance(obj, bool):
                s = "1'b%s" % int(obj)
            elif isinstance(obj, int):
                s = self.IntRepr(obj)
            elif isinstance(obj, tuple):  # Python3.9+ ast.Index replacement serves a tuple
                s = n
            elif _isNumeric(obj):
                s = raw_literal(obj)
            elif isinstance(obj, _Signal) and obj._name is None and \
                    _isNumeric(obj._val):
                s = raw_literal(obj._val)
            elif isinstance(obj, _Signal):
                addSignBit = isMixedExpr
                # an unnamed signal gives its value, in decimal
                # (str(intbv) is hex)
                if obj._name is None and isinstance(obj._val, intbv):
                    s = str(obj._val._val)
                else:
                    s = str(obj)
            elif _isMem(obj):
                m = _getMemInfo(obj)
                assert m.name
                s = m.name
            elif isinstance(obj, EnumItemType):
                s = obj._toVerilog()
            elif (type(obj) is type) and issubclass(obj, Exception):
                s = n
            else:
                self.raiseError(node, _error.UnsupportedType, "%s, %s %s" % (n, type(obj), obj))
        else:
            raise AssertionError("name ref: %s" % n)
        if addSignBit:
            self.write("$signed({1'b0, ")

        if s.startswith('--'):
            self.write(s.replace('--', '//'))
        else:
            self.write(s)
        if addSignBit:
            self.write("})")

    def visit_Pass(self, node):
        self.write("// pass")

    def visit_Print(self, node):
        argnr = 0
        for s in node.format:
            if isinstance(s, str):
                self.write('$write("%s");' % _verilog_string(s))
            else:
                a = node.args[argnr]
                argnr += 1
                if isinstance(a, ast.JoinedStr):
                    self.numPrintJoinedStr(a)
                    continue
                self.numPrintValue(a, s.conv)
            self.writeline()
        self.write('$write("\\n");')

    def visit_Raise(self, node):
        self.write("$finish;")

    def visit_Return(self, node):
        self.write("disable %s;" % self.returnLabel)

    def visit_Subscript(self, node):
        if self.isNumeric(node.value):
            self.numSubscript(node)
        elif isinstance(node.slice, ast.Slice):
            self.accessSlice(node)
        else:
            self.accessIndex(node)

    def accessSlice(self, node):
        if isinstance(node.value, ast.Call) and \
                node.value.func.obj in (intbv, modbv) and \
                _isConstant(node.value.args[0], self.tree.symdict):
            c = self.getVal(node)
            self.write("%s'h" % c._nrbits)
            self.write("%x" % c._val)
            return
        addSignBit = isinstance(node.ctx, ast.Load) and (self.context == _context.SIGNED)
        if addSignBit:
            self.write("$signed({1'b0, ")
        self.context = None
        lower, upper = node.slice.lower, node.slice.upper
        root = _rangedSlice(node.value)
        if root is not None and not (lower is None and upper is None):
            # a slice of a ranged slice signal: slice its root signal
            name, left, right = root
            self.write("%s[" % name)
            if lower is None:
                self.write("%s" % left)
            else:
                self.write("(")
                self.visit(lower)
                self.write(")+%s" % right)
            self.write("-1:")
            if upper is None:
                self.write("%s" % right)
            else:
                self.write("(")
                self.visit(upper)
                self.write(")+%s" % right)
            self.write("]")
            if addSignBit:
                self.write("})")
            return
        self.visit(node.value)
        # special shortcut case for [:] slice
        if lower is None and upper is None:
            return

        if (isinstance(lower, ast.BinOp) and isinstance(lower.left, ast.Name) and isinstance(upper,
                                                                                             ast.Name) and upper.id ==
                lower.left.id and isinstance(
                    lower.op, ast.Add)):
            self.write("[")
            self.visit(upper)
            self.write("+:")
            self.visit(lower.right)
            self.write("]")
            return

        self.write("[")
        if lower is None:
            self.write("%s" % node.obj._nrbits)
        else:
            self.visit(lower)
        self.write("-1:")
        if upper is None:
            self.write("0")
        else:
            self.visit(upper)
        self.write("]")
        if addSignBit:
            self.write("})")

    def accessIndex(self, node):
        addSignBit = isinstance(node.ctx, ast.Load) and \
                     (not node.signed) and \
                     (self.context == _context.SIGNED)
        if addSignBit:
            self.write("$signed({1'b0, ")
        self.context = None
        root = _rangedSlice(node.value)
        if root is not None:
            # an index of a ranged slice signal: index its root signal
            self.write("%s[(" % root[0])
        else:
            self.visit(node.value)
            self.write("[")
        # assert len(node.subs) == 1
        if sys.version_info >= (3, 9, 0):  # Python 3.9+: no ast.Index wrapper
            self.visit(node.slice)
        else:
            self.visit(node.slice.value)
        if root is not None:
            self.write(")+%s" % root[2])
        self.write("]")
        if addSignBit:
            self.write("})")

    def visit_stmt(self, body):
        for stmt in body:
            self.writeline()
            self.visit(stmt)
            # ugly hack to detect an orphan "task" call
            if isinstance(stmt, ast.Call) and hasattr(stmt, 'tree'):
                self.write(';')

    def visit_Tuple(self, node):
        assert self.context != None
        sep = ", "
        tpl = node.elts
        self.visit(tpl[0])
        for elt in tpl[1:]:
            self.write(sep)
            self.visit(elt)

    def visit_While(self, node):
        self.labelStack.append(node.breakLabel)
        self.labelStack.append(node.loopLabel)
        if node.breakLabel.isActive:
            self.write("begin: %s" % node.breakLabel)
            self.writeline()
        self.write("while (")
        self.visit(node.test)
        self.write(") begin")
        if node.loopLabel.isActive:
            self.write(": %s" % node.loopLabel)
        self.indent()
        self.visit_stmt(node.body)
        self.dedent()
        self.writeline()
        self.write("end")
        if node.breakLabel.isActive:
            self.writeline()
            self.write("end")
        self.labelStack.pop()
        self.labelStack.pop()

    def visit_Yield(self, node):
        yieldObj = self.getObj(node.value)
        assert node.senslist
        senslist = node.senslist
        if isinstance(yieldObj, delay):
            self.write("# ")
            self.context = _context.YIELD
            self.visit(node.value)
            self.context = _context.UNKNOWN
            self.write(";")
        else:
            self.writeSensitivityList(senslist)
            self.write(";")


class _ConvertAlwaysVisitor(_ConvertVisitor):

    def __init__(self, tree, blockBuf, funcBuf):
        _ConvertVisitor.__init__(self, tree, blockBuf)
        self.funcBuf = funcBuf

    def visit_FunctionDef(self, node):
        self.writeDoc(node)
        w = node.body[-1]
        y = w.body[0]
        if isinstance(y, ast.Expr):
            y = y.value
        assert isinstance(y, ast.Yield)
        self.writeAlwaysHeader()
        self.writeDeclarations()
        # assert isinstance(w.body, astNode.Stmt)
        for stmt in w.body[1:]:
            self.writeline()
            self.visit(stmt)
        self.dedent()
        self.writeline()
        self.write("end")
        self.writeline(2)


class _ConvertInitialVisitor(_ConvertVisitor):

    def __init__(self, tree, blockBuf, funcBuf):
        _ConvertVisitor.__init__(self, tree, blockBuf)
        self.funcBuf = funcBuf

    def visit_FunctionDef(self, node):
        self.writeDoc(node)
        self.write("initial begin: %s" % self.tree.name)
        self.indent()
        self.writeDeclarations()
        self.visit_stmt(node.body)
        self.dedent()
        self.writeline()
        self.write("end")
        self.writeline(2)


class _ConvertAlwaysCombVisitor(_ConvertVisitor):

    def __init__(self, tree, blockBuf, funcBuf):
        _ConvertVisitor.__init__(self, tree, blockBuf)
        if toVerilog.prefer_blocking_assignments:
            self.okSigAss = False
        self.funcBuf = funcBuf

    def visit_FunctionDef(self, node):
        self.writeDoc(node)
        self.writeAlwaysHeader()
        self.writeDeclarations()
        self.visit_stmt(node.body)
        self.dedent()
        self.writeline()
        self.write("end")
        self.writeline(2)


class _ConvertSimpleAlwaysCombVisitor(_ConvertVisitor):

    def __init__(self, tree, blockBuf, funcBuf):
        _ConvertVisitor.__init__(self, tree, blockBuf)
        self.funcBuf = funcBuf

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Store):
            # try intercepting '-- OpenPort' signals
            if isinstance(node.value, ast.Name):
                obj = self.tree.symdict[node.value.id]
                if obj._name.startswith('-- OpenPort'):
                    self.write('// ')

            self.write("assign ")
            self.visit(node.value)
        else:
            self.getAttr(node)

    def visit_FunctionDef(self, node):
        self.writeDoc(node)
        self.visit_stmt(node.body)
        self.writeline(2)


class _ConvertAlwaysDecoVisitor(_ConvertVisitor):

    def __init__(self, tree, blockBuf, funcBuf):
        _ConvertVisitor.__init__(self, tree, blockBuf)
        self.funcBuf = funcBuf

    def visit_FunctionDef(self, node):
        self.writeDoc(node)
        self.writeAlwaysHeader()
        self.writeDeclarations()
        self.visit_stmt(node.body)
        self.dedent()
        self.writeline()
        self.write("end")
        self.writeline(2)


def _convertInitVal(reg, init):
    if isinstance(reg, _Signal):
        tipe = reg._type
    else:
        assert isinstance(reg, bitarray)  # any bit vector
        tipe = type(reg)
    if tipe is bool:
        v = '1' if init else '0'
    elif _isNumericType(tipe):
        # the reset value's bits, sized to the register
        v = _intRepr(init)
    elif issubclass(tipe, intbv):
        init = int(init)  # int representation
        v = "%s" % init if init is not None else "'bz"
    else:
        assert isinstance(init, EnumItemType)
        v = init._toVerilog()
    return v


class _ConvertAlwaysSeqVisitor(_ConvertVisitor):

    def __init__(self, tree, blockBuf, funcBuf):
        _ConvertVisitor.__init__(self, tree, blockBuf)
        self.funcBuf = funcBuf

    def visit_FunctionDef(self, node):
        self.writeDoc(node)
        self.writeAlwaysHeader()
        self.writeDeclarations()
        reset = self.tree.reset
        sigregs = self.tree.sigregs
        varregs = self.tree.varregs
        if reset is not None:
            self.writeline()
            self.write("if (%s == %s) begin" % (reset, int(reset.active)))
            self.indent()
            # sorted by name, as in VHDL: the registers come from a set,
            # whose order changes with the hash seed
            for s in sorted(sigregs, key=str):
                self.writeline()
                self.write("%s <= %s;" % (s, _convertInitVal(s, s._init)))
            for v in sorted(varregs, key=lambda v: v[0]):
                n, reg, init = v
                self.writeline()
                self.write("%s = %s;" % (n, _convertInitVal(reg, init)))
            self.dedent()
            self.writeline()
            self.write("end")
            self.writeline()
            self.write("else begin")
            self.indent()
        self.visit_stmt(node.body)
        self.dedent()
        if reset is not None:
            self.writeline()
            self.write("end")
            self.dedent()
        self.writeline()
        self.write("end")
        self.writeline(2)


class _ConvertFunctionVisitor(_ConvertVisitor):

    def __init__(self, tree, funcBuf):
        _ConvertVisitor.__init__(self, tree, funcBuf)
        self.returnObj = tree.returnObj
        self.returnLabel = _Label("RETURN")

    def writeOutputDeclaration(self):
        obj = self.tree.returnObj
        self.writeDeclaration(obj, self.tree.name, dir='')

    def writeInputDeclarations(self):
        for name in self.tree.argnames:
            obj = self.tree.symdict[name]
            self.writeline()
            self.writeDeclaration(obj, name, "input")

    def visit_FunctionDef(self, node):
        self.write("function ")
        self.writeOutputDeclaration()
        self.indent()
        self.writeInputDeclarations()
        self.writeDeclarations()
        self.dedent()
        self.writeline()
        self.write("begin: %s" % self.returnLabel)
        self.indent()
        self.visit_stmt(node.body)
        self.dedent()
        self.writeline()
        self.write("end")
        self.writeline()
        self.write("endfunction")
        self.writeline(2)

    def visit_Return(self, node):
        self.write("%s = " % self.tree.name)
        self.visit(node.value)
        self.write(";")
        self.writeline()
        self.write("disable %s;" % self.returnLabel)


class _ConvertTaskVisitor(_ConvertVisitor):

    def __init__(self, tree, funcBuf):
        _ConvertVisitor.__init__(self, tree, funcBuf)
        self.returnLabel = _Label("RETURN")

    def writeInterfaceDeclarations(self):
        for name in self.tree.argnames:
            obj = self.tree.symdict[name]
            output = name in self.tree.outputs
            input = name in self.tree.inputs
            inout = input and output
            dir = (inout and "inout") or (output and "output") or "input"
            self.writeline()
            self.writeDeclaration(obj, name, dir)

    def visit_FunctionDef(self, node):
        self.write("task %s;" % self.tree.name)
        self.indent()
        self.writeInterfaceDeclarations()
        self.writeDeclarations()
        self.dedent()
        self.writeline()
        self.write("begin: %s" % self.returnLabel)
        self.indent()
        self.visit_stmt(node.body)
        self.dedent()
        self.writeline()
        self.write("end")
        self.writeline()
        self.write("endtask")
        self.writeline(2)


def _maybeNegative(obj):
    if hasattr(obj, '_min') and (obj._min is not None) and (obj._min < 0):
        return True
    if isinstance(obj, int) and obj < 0:
        return True
    return False


class _AnnotateTypesVisitor(ast.NodeVisitor, _ConversionMixin):

    def __init__(self, tree):
        self.tree = tree

    def visit_FunctionDef(self, node):
        # don't visit arguments and decorators
        for stmt in node.body:
            self.visit(stmt)

    def visit_BinOp(self, node):
        self.visit(node.left)
        self.visit(node.right)
        node.signed = node.left.signed or node.right.signed
        # special treatement of subtraction unless in a top-level rhs
        if isinstance(node.op, ast.Sub) and not hasattr(node, 'isRhs'):
            node.signed = True

    def visit_BoolOp(self, node):
        for n in node.values:
            self.visit(n)
        node.signed = False

    def visit_UnaryOp(self, node):
        self.visit(node.operand)
        node.signed = node.operand.signed
        if isinstance(node.obj, _PyInt):
            node.signed = True
        elif isinstance(node.op, ast.USub) and not is_numeric(node.obj):
            node.obj = int(-1)
            if isinstance(node.operand, ast.Constant):
                node.signed = True

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Store):
            self.setAttr(node)
        else:
            self.getAttr(node)

    def setAttr(self, node):
        self.visit(node.value)

    def getAttr(self, node):
        node.signed = False
        self.visit(node.value)

    def visit_Call(self, node):
        if hasattr(node, 'forced'):
            for arg in node.args:
                self.visit(arg)
            node.signed = False
            return
        self.generic_visit(node)
        f = self.getObj(node.func)
        node.signed = False
        # suprize: identity comparison on unbound methods doesn't work in python 2.5??
        if f == intbv.signed or f in to_signed_methods:
            node.signed = True
        elif hasattr(node, 'tree'):
            v = _AnnotateTypesVisitor(node.tree)
            v.visit(node.tree)
            node.signed = _maybeNegative(node.tree.returnObj)

    def visit_Compare(self, node):
        node.signed = False
        # for n in ast.iter_child_nodes(node):
        for n in [node.left] + node.comparators:
            self.visit(n)
            if n.signed:
                node.signed = True

    def visit_If(self, node):
        if node.ignore:
            return
        self.generic_visit(node)

    def visit_Constant(self, node):
        node.signed = False

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Store):
            self.setName(node)
        else:
            self.getName(node)

    def setName(self, node):
        pass

    def getName(self, node):
        node.signed = _maybeNegative(node.obj)

    def visit_Subscript(self, node):
        if isinstance(node.slice, ast.Slice):
            self.accessSlice(node)
        else:
            self.accessIndex(node)

    def accessSlice(self, node):
        node.signed = False
        self.generic_visit(node)

    def accessIndex(self, node):
        node.signed = _maybeNegative(node.obj)
        self.generic_visit(node)

    def visit_Tuple(self, node):
        node.signed = False
        self.generic_visit(node)


def _annotateTypes(genlist):
    for tree in genlist:
        if isinstance(tree, _UserVerilogCode):
            continue
        v = _AnnotateTypesVisitor(tree)
        v.visit(tree)
