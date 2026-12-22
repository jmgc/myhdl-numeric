#  This file is part of the myhdl library, a Python package for using
#  Python as a Hardware Description Language.
#
#  Copyright (C) 2003-2016 Jan Decaluwe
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

""" Block with the @block decorator function. """
import inspect

# from functools import wraps
import functools

from . import BlockError, BlockInstanceError
from ._enum import EnumItemType
from ._misc import _check_instances, _get_instances, _isGenSeq
from ._util import _isTupleOfInts, _isTupleOfFloats, _isTupleOfBitArray, _flatten, _genfunc
from ._extractHierarchy import (_Constant, _makeMemInfo, _makeRomInfo,
                                _UserVerilogCode, _UserVhdlCode,
                                _UserVerilogInstance, _UserVhdlInstance)
from ._getcellvars import _getCellVars
from ._resolverefs import _resolveRefs
from ._Signal import _Signal, _isListOfSigs
from ._simulator import _simulator
from .numeric._bitarray import _isNumeric
from weakref import WeakValueDictionary


class _error:
    ArgType = "{}: A block should return block or instantiator objects"
    InstanceError = "{}: subblock {} should be encapsulated in a block decorator"

    NoInstances = "No instances found"
    InconsistentHierarchy = "Inconsistent hierarchy - are all" \
                            " instances returned ?"
    InconsistentToplevel = "Inconsistent top level %s for %s - should be 1"
    MissingInstance = "\n{}:{}\nIn block {} there is an instance not returned: {}"
    MissingInstances = "\n{}:{}\nIn block {} there are instances not returned: {}"


class _CallInfo:

    def __init__(self, name, modctxt, symdict, frame):
        self.name = name
        self.modctxt = modctxt
        self.symdict = symdict
        self.frame = frame


def _getCallInfo():
    """Get info on the caller of a BlockInstance.

    A BlockInstance should be used in a block context.
    This function gets the required info from the caller
    It uses the frame stack:
    0: this function
    1: block instance constructor
    2: the decorator function call
    3: the function that defines instances
    4: the caller of the block function, e.g. a BlockInstance.

    """

    stack = inspect.stack()
    # caller may be undefined if instantiation from a Python module
    callerrec = None
    funcrec = stack[3]
    name = funcrec[3]
    if len(stack) > 4:
        callerrec = stack[4]
    # special case for list comprehension's extra scope in PY3
    if name == '<listcomp>':
        funcrec = stack[4]
        if len(stack) > 5:
            callerrec = stack[5]

    name = funcrec[3]
    frame = funcrec[0]
    symdict = dict(frame.f_globals)
    symdict.update(frame.f_locals)
    modctxt = False
    if callerrec is not None:
        f_locals = callerrec[0].f_locals
        if 'self' in f_locals:
            modctxt = isinstance(f_locals['self'], _Block)
    return _CallInfo(name, modctxt, symdict, frame)


# ## I don't think this is the right place for uniqueifying the name.
# ## This seems to me to be a conversion concern, not a block concern, and
# ## there should not be the corresponding global state to be maintained here.
# ## The name should be whatever it is, which is then uniqueified at
# ## conversion time. Perhaps this happens already (FIXME - check and fix)
# ## ~ H Gomersall 24/11/2017
# myhdl-numeric: conversion names come from _HierExtr (caller locals) and the
# function name, so _Block.name below is informative only.
_inst_name_set = set()
_name_set = set()


def _uniqueify_name(proposed_name):
    '''
        Creates a unique block name from the proposed name by appending
        a suitable number to the end. Every name this function returns is
        assumed to be used, so will not be returned again.
    '''
    n = 0

    while proposed_name in _name_set:
        proposed_name = proposed_name + '_' + str(n)
        n += 1

    _name_set.add(proposed_name)

    return proposed_name


class _bound_function_wrapper:

    def __init__(self, bound_func, srcfile, srcline, skipname):
        self.srcfile = srcfile
        self.srcline = srcline
        self.skipname = skipname
        self.bound_func = bound_func
        functools.update_wrapper(self, bound_func)
        self.calls = 0
        # register the block
        _simulator._blocks.append(self)

        self.name_prefix = None
        self.name = None

    def __call__(self, *args, **kwargs):
        if self.skipname:
            name = None
        else:
            name = f'{self.name_prefix}_{self.bound_func.__name__}{self.calls}'
            self.calls += 1
            # See concerns above about uniqueifying
            name = _uniqueify_name(name)

        return _Block(self.bound_func, self, name, self.srcfile,
                      self.srcline, self.skipname, *args, **kwargs)


class block_decorator:
    '''
        this code is borrowed (and slightly modified) from J. Villar's PR #328
        https://github.com/myhdl/myhdl/pull/328
    '''
    skipname = False
    ident_method = "get_instance_ident"

    def __init__(self, func):
        self.srcfile = inspect.getsourcefile(func)
        self.srcline = inspect.getsourcelines(func)[0]
        self.func = func
        functools.update_wrapper(self, func)
        self.calls = 0
        self.name = func.__name__

        # register the block
        _simulator._blocks.append(self)

        self.bound_functions = WeakValueDictionary()

    @classmethod
    def set_decorator_parameters(cls, **kwargs):
        for param_name, value in kwargs.items():
            setattr(cls, param_name, value)

    def __get__(self, instance, owner):
        bound_key = (id(instance), id(owner))

        if bound_key not in self.bound_functions:
            bound_func = self.func.__get__(instance, owner)
            function_wrapper = _bound_function_wrapper(bound_func, self.srcfile, self.srcline, self.skipname)
            self.bound_functions[bound_key] = function_wrapper

            if self.skipname:
                function_wrapper.name_prefix = None
                proposed_inst_name = owner.__name__ + '0'
            else:
                if hasattr(instance, self.ident_method) and callable(getattr(instance, self.ident_method)):
                    proposed_inst_name = getattr(instance, self.ident_method)()
                else:
                    proposed_inst_name = owner.__name__ + '0'
                    n = 1
                    while proposed_inst_name in _inst_name_set:
                        proposed_inst_name = owner.__name__ + str(n)
                        n += 1

                function_wrapper.name_prefix = proposed_inst_name
                _inst_name_set.add(proposed_inst_name)
            self.name = proposed_inst_name

        else:
            function_wrapper = self.bound_functions[bound_key]

        return function_wrapper

    def __call__(self, *args, **kwargs):
        if self.skipname:
            name = None
        else:
            name = self.func.__name__ + str(self.calls)
            self.calls += 1
            # See concerns above about uniqueifying
            name = _uniqueify_name(name)

        return _Block(self.func, self, name, self.srcfile,
                      self.srcline, self.skipname, *args, **kwargs)


def block(func=None, **kwargs):
    decorator = block_decorator
    if func is None:
        return type(decorator.__name__, (decorator,), kwargs)
    else:
        return decorator(func)


class _Block:

    def __init__(self, func, deco, name, srcfile, srcline, skipname, *args, **kwargs):
        calls = deco.calls

        self.level = 1
        self.func = func
        self.args = args
        self.kwargs = kwargs
        self.__doc__ = func.__doc__
        callinfo = _getCallInfo()
        self.callinfo = callinfo
        self.modctxt = callinfo.modctxt
        self.callername = callinfo.name
        self.constdict = {}
        self.symdict = None
        self.sigdict = {}
        self.memdict = {}
        self.romdict = {}
        self.skipname = skipname
        self.name = self.__name__ = name
        self._auto_name = name  # a different .name was set explicitly
        self._vhdl_entity_name = None

        # flatten, but keep BlockInstance objects
        obj = func(*args, **kwargs)
        if isinstance(obj, (list, tuple, set)):
            self.frame = obj[0].callinfo.frame
        else:
            self.frame = obj.callinfo.frame
        # skipname blocks are flattened into this block
        self._skipped_codes = []
        self._skipped_frames = []
        self._lifted_ids = set()  # skipname blocks returned, hence lifted
        self.obj = self._lift_skipped(obj)
        self.subs = []
        self._revise_objs()
        self._updateNamespaces()
        self.verilog_code = self.vhdl_code = None
        self.sim = None
        if hasattr(deco, 'verilog_code'):
            self.verilog_code = _UserVerilogCode(deco.verilog_code, self.symdict, func.__name__,
                                                 func, srcfile, srcline)
        if hasattr(deco, 'vhdl_code'):
            self.vhdl_code = _UserVhdlCode(deco.vhdl_code, self.symdict, func.__name__,
                                           func, srcfile, srcline)
        if hasattr(deco, 'verilog_instance'):
            self.verilog_code = _UserVerilogInstance(deco.verilog_instance, self.symdict, func.__name__,
                                                     func, srcfile, srcline)
        if hasattr(deco, 'vhdl_instance'):
            self.vhdl_code = _UserVhdlInstance(deco.vhdl_instance, self.symdict, func.__name__,
                                               func, srcfile, srcline)
        self._config_sim = {'trace': False}

    def __getitem__(self, item):
        return self.obj[item]

    def __len__(self):
        return len(self.obj)

    def __iter__(self):
        if isinstance(self.obj, (list, tuple, set)):
            return iter(self.obj)
        else:
            return iter((self.obj,))

    def _lift_skipped(self, obj):
        """Replace every returned skipname block by the objects it returned.
        Its own skipname children were already lifted when it was built."""
        objs = obj if isinstance(obj, (list, tuple, set)) else (obj,)
        if not any(isinstance(o, _Block) and o.skipname for o in objs):
            return obj
        lifted = []
        for o in objs:
            if isinstance(o, _Block) and o.skipname:
                self._lifted_ids.add(id(o))
                self._skipped_codes.append(o.func.__code__)
                self._skipped_codes.extend(o._skipped_codes)
                # outer levels first: their names win when locals are merged
                self._skipped_frames.append(o.frame)
                self._skipped_frames.extend(o._skipped_frames)
                for elt in (o.obj if isinstance(o.obj, (list, tuple, set)) else (o.obj,)):
                    if isinstance(elt, _Block):
                        # toVHDL finds the parent entity of a sub-block by frame
                        elt._parent_frame = self.frame
                    lifted.append(elt)
            else:
                lifted.append(o)
        return tuple(lifted)

    def _revise_objs(self):
        if isinstance(self.obj, (list, tuple, set)):
            obj = self.obj
        else:
            obj = (self.obj,)
        subs = []
        for elt in obj:
            f_locals = elt.callinfo.frame.f_locals
            named = [(n, sub) for n, sub in f_locals.items() if elt is sub]
            if isinstance(elt, _Block) and elt.name and \
                    elt.name != elt._auto_name:
                # name set explicitly (HdlClass.hdlinstances() sets the
                # attribute name): it wins over the local variable
                named = [(elt.name, elt)]
            elif not named and isinstance(elt, _Block):
                # returned straight from the call (`return sub(...)`):
                # name it after its function
                used = set(f_locals) | {n for n, _ in subs}
                n = base = elt.func.__name__
                k = 0
                while n in used:
                    k += 1
                    n = f"{base}_{k}"
                named = [(n, elt)]
            for n, sub in named:
                # lifted skipname blocks may bring the same local name for
                # other objects (e.g. one generator name per HdlClass object)
                taken = {m for m, other in subs if other is not sub}
                base, k = n, 0
                while n in taken:
                    k += 1
                    n = f"{base}_{k}"
                subs.append((n, sub))
        self.subs = tuple(subs)

    def _verifySubs(self):
        from ._Cosimulation import Cosimulation
        from ._instance import _Instantiator
        for inst in self.subs:
            if not isinstance(inst, (_Block, _Instantiator, Cosimulation)):
                raise BlockError(_error.ArgType.format(self.name,))
            if isinstance(inst, (_Block, _Instantiator)):
                if not inst.modctxt:
                    raise BlockError(_error.InstanceError.format(self.name, inst.callername))

    def _add_hdlclass_ports(self, symdict):
        """The ports of an HdlClass.hdl() block are the signal attributes of
        the object, not arguments: name them after the attributes."""
        from ._hdlclass import HdlClass
        obj = getattr(self.func, '__self__', None)
        if not isinstance(obj, HdlClass):
            return
        for n, v in vars(obj).items():
            if isinstance(v, _Signal) and n not in symdict:
                symdict[n] = v

    def _merge_symdict(self, symdict):
        """Add the locals of a lifted skipname block. A signal or list already
        known under another name (a port) keeps that name; a name already used
        by another object gets a numbered suffix."""
        known = {id(v) for v in self.symdict.values()
                 if isinstance(v, _Signal) or _isListOfSigs(v)}
        for n, v in symdict.items():
            if (isinstance(v, _Signal) or _isListOfSigs(v)) and id(v) in known:
                continue
            if n in self.symdict:
                if self.symdict[n] is v:
                    continue
                k = 1
                while f"{n}_{k}" in self.symdict:
                    k += 1
                n = f"{n}_{k}"
            self.symdict[n] = v

    def _updateNamespaces(self):
        from ._Cosimulation import Cosimulation
        from ._instance import _Instantiator
        # dicts to keep track of objects used in Instantiator objects
        usedsigdict = {}
        usedlosdict = {}
        liftedsigdict = {}
        liftedlosdict = {}
        self.symdict = {}
        # own frame first, then the frames of lifted skipname blocks, outer first
        rank = {id(f): k for k, f in enumerate([self.frame] + self._skipped_frames)}
        subs = sorted(self.subs, key=lambda s: rank.get(
            id(getattr(getattr(s[1], 'callinfo', None), 'frame', None)), len(rank)))
        frames = set()
        own = {}  # id(frame) -> that frame's own symdict, before merging
        # names seen only as globals of the frames: a module-level signal
        # that shares its name with a port elsewhere is not this block's
        globalnames, localnames = set(), set()
        own_frame = getattr(self, 'frame', None)
        if own_frame is not None and not any(
                getattr(getattr(inst, 'callinfo', None), 'frame', None) is own_frame
                for _, inst in subs):
            # every sub-block was called in a lifted skipname block (e.g. a
            # wrapper returning an HdlClass hdl()): this block's own names
            # (its ports) still come first
            symdict = dict(own_frame.f_globals)
            symdict.update(own_frame.f_locals)
            globalnames.update(own_frame.f_globals)
            localnames.update(own_frame.f_locals)
            self.symdict = symdict
            self._add_hdlclass_ports(symdict)
            own[id(own_frame)] = symdict
            frames.add(id(own_frame))
        for _, inst in subs:
            # the symdict of a block instance is defined by
            # the call context of its instantiations
            if isinstance(inst, Cosimulation):
                continue  # ignore
            frame = inst.callinfo.frame
            if id(frame) not in frames:
                # the call info holds the locals at the time of the call; locals
                # defined after it (e.g. a ROM tuple) are only in the frame
                symdict = dict(inst.callinfo.symdict)
                symdict.update(frame.f_locals)
                globalnames.update(frame.f_globals)
                localnames.update(frame.f_locals)
                if not frames:
                    self.symdict = symdict
                    self._add_hdlclass_ports(symdict)
                else:
                    self._merge_symdict(symdict)
                own[id(frame)] = symdict
                frames.add(id(frame))
            if isinstance(inst, _Instantiator):
                if frame is self.frame:
                    usedsigdict.update(inst.sigdict)
                    usedlosdict.update(inst.losdict)
                else:
                    # a generator of a lifted skipname block names the
                    # signals with that block's locals
                    liftedsigdict.update(inst.sigdict)
                    liftedlosdict.update(inst.losdict)
        # Special case: due to attribute reference transformation, the
        # sigdict and losdict from Instantiator objects may contain new
        # references. Therefore, update the symdict with them.
        # To be revisited.
        self.symdict.update(usedsigdict)
        self.symdict.update(usedlosdict)
        self._merge_symdict(liftedsigdict)
        self._merge_symdict(liftedlosdict)
        liftedused = {id(v) for v in liftedsigdict.values()}
        # Infer sigdict and memdict, with compatibility patches from _extractHierarchy
        cellvars = []
        local_gens = []
        consts = self.func.__code__.co_consts
        for code in self._skipped_codes:
            consts += code.co_consts
        for item in _flatten(self.obj):
            genfunc = _genfunc(item)
            if genfunc.__code__ in consts:
                local_gens.append(item)
        # resolve attribute references of each generator with the names of
        # the frame it was defined in: a lifted skipname block may use a
        # name (e.g. 'self') for another object than its parent
        groups = {}
        for item in local_gens:
            frame = getattr(getattr(item, 'callinfo', None), 'frame', None)
            groups.setdefault(id(frame), []).append(item)
        for fid, gens in groups.items():
            symdict = own.get(fid, self.symdict)
            cellvarlist = _getCellVars(symdict, gens)
            cellvars.extend(cellvarlist)
            objlist = _resolveRefs(symdict, gens)
            cellvars.extend(objlist)
            if symdict is not self.symdict:
                self._merge_symdict({n: symdict[n] for n in objlist})

        globalonly = globalnames - localnames
        # a global this block passes to a sub-block connects them: keep it
        passed = set()
        for _, inst in subs:
            if isinstance(inst, _Block):
                args = list(inst.args) + list(inst.kwargs.values())
                passed.update(id(a) for a in args)  # e.g. a list of signals
                passed.update(id(a) for a in _flatten(args))
        for n, v in self.symdict.items():
            if (n in globalonly and n not in usedsigdict and
                    n not in usedlosdict and n not in cellvars and
                    id(v) not in liftedused and id(v) not in passed):
                # a global no generator of this block uses
                if isinstance(v, _Signal) or _isListOfSigs(v):
                    continue
            if isinstance(v, _Signal):
                self.sigdict[n] = v
                if n in usedsigdict or id(v) in liftedused:
                    v._markUsed()
            elif (isinstance(v, (int, float, EnumItemType)) or
                  _isNumeric(v)):
                self.constdict[n] = _Constant(n, v)
            elif _isListOfSigs(v):
                m = _makeMemInfo(v)
                self.memdict[n] = m
                if n in cellvars:
                    m._used = True
            elif _isTupleOfInts(v):
                m = _makeRomInfo(n, v)
                self.romdict[n] = m
                if n in cellvars:
                    m._used = True
            elif _isTupleOfFloats(v):
                m = _makeRomInfo(n, v)
                self.romdict[n] = m
                if n in cellvars:
                    m._used = True
            elif _isTupleOfBitArray(v):
                m = _makeRomInfo(n, v)
                self.romdict[n] = m
                if n in cellvars:
                    m._used = True

    def _inferInterface(self):
        from .conversion._analyze import _analyzeTopFunc
        intf = _analyzeTopFunc(self.func, *self.args, **self.kwargs)
        self.argnames = intf.argnames
        self.argdict = intf.argdict

    # Public methods
    # The puropse now is to define the API, optimizations later

    def _clear(self):
        """ Clear a number of 'global' attributes.
        This is a workaround function for cleaning up before converts.
        """
        # workaround: elaborate again for the side effect on signal attributes
        _simulator.clear()
        self._reset_conversion_marks()

        if getattr(self, 'isHdlClass', False):
            # HdlClass.convert() replaced args by the ports; hdl() takes none
            self.func()
        else:
            self.func(*self.args, **self.kwargs)
        # reset number of calls in all blocks
        for b in _simulator._blocks:
            b.calls = 0

    def _reset_conversion_marks(self):
        """Forget the names and drivers an earlier conversion gave the
        signals of this hierarchy: the converters keep the user's block
        objects, so their signals would otherwise look driven twice."""
        from ._openport import OpenPort
        for sig in self._hierarchy_signals():
            sig._name = None
            sig._driven = None
            if not isinstance(sig, OpenPort):
                sig._read = False

    def _hierarchy_signals(self):
        """Every signal of this hierarchy (block locals, arguments and the
        generators' signals), each once."""
        from ._instance import _Instantiator
        seen = set()

        def sigs_of(v):
            if isinstance(v, _Signal):
                sigs = (v,)
            elif _isListOfSigs(v):
                sigs = v
            else:
                return
            for sig in sigs:
                if id(sig) not in seen:
                    seen.add(id(sig))
                    yield sig

        stack = [self]
        visited = set()
        while stack:
            inst = stack.pop()
            if id(inst) in visited:
                continue
            visited.add(id(inst))
            if isinstance(inst, _Block):
                values = list((inst.symdict or {}).values())
                values += list(inst.args) + list(inst.kwargs.values())
                stack.extend(sub for _, sub in inst.subs)
            elif isinstance(inst, _Instantiator):
                values = list(inst.sigdict.values()) + \
                    list(inst.losdict.values())
            else:
                continue
            for v in values:
                yield from sigs_of(v)

    def _shadow_waiters(self):
        """The waiters that update the shadow signals (slices, ConcatSignal,
        TristateSignal) of this hierarchy, with the shadow signals they are
        built from. The simulator's global signal list loses them when
        run_sim() or a conversion clears it."""
        from ._ShadowSignal import _ShadowSignal, _SliceSignal, ConcatSignal
        waiters, seen = [], set()
        stack = [s for s in self._hierarchy_signals()
                 if isinstance(s, _ShadowSignal)]
        while stack:
            sig = stack.pop()
            if id(sig) in seen:
                continue
            seen.add(id(sig))
            waiters.append(sig._waiter)
            if isinstance(sig, _SliceSignal):
                sources = (sig._sig,)
            elif isinstance(sig, ConcatSignal):
                sources = sig._args
            else:
                sources = ()
            stack.extend(s for s in sources if isinstance(s, _ShadowSignal))
        return waiters

    def verify_convert(self):
        from .conversion import verify

        self._clear()
        return verify(self)

    def analyze_convert(self):
        from .conversion import analyze

        self._clear()
        return analyze(self)

    def convert(self, hdl='Verilog', **kwargs):
        """Converts this BlockInstance to another HDL

        Args:
            hdl (Optional[str]): Target HDL. Defaults to Verilog
            path (Optional[str]): Destination folder. Defaults to current
                working dir.
            name (Optional[str]): Module and output file name. Defaults to
                `self.mod.__name__`
            trace(Optional[bool]): Verilog only. Whether the testbench should
                dump all signal waveforms. Defaults to False.
            testbench (Optional[bool]): Verilog only. Specifies whether a
                testbench should be created. Defaults to True.
            timescale(Optional[str]): Verilog only. Defaults to '1ns/10ps'
        """

        from .conversion._toVHDL import toVHDL
        from .conversion._toVerilog import toVerilog
        self._clear()

        if hdl.lower() == 'vhdl':
            converter = toVHDL
        elif hdl.lower() == 'verilog':
            converter = toVerilog
        else:
            raise BlockInstanceError('unknown hdl %s' % hdl)

        conv_attrs = {}
        if 'name' in kwargs:
            conv_attrs['name'] = kwargs.pop('name')
        conv_attrs['directory'] = kwargs.pop('path', '')
        if hdl.lower() == 'verilog':
            conv_attrs['no_testbench'] = not kwargs.pop('testbench', True)
            conv_attrs['timescale'] = kwargs.pop('timescale', '1ns/10ps')
            conv_attrs['trace'] = kwargs.pop('trace', False)
        conv_attrs.update(kwargs)
        for k, v in conv_attrs.items():
            setattr(converter, k, v)
        return converter(self)

    def config_sim(self, trace=False, **kwargs):
        from ._traceSignals import traceSignals

        self._config_sim['trace'] = trace
        if trace:
            # the options are for this trace only: a later trace of
            # another block gets the defaults again
            saved = {k: getattr(traceSignals, k) for k in kwargs
                     if hasattr(traceSignals, k)}
            try:
                for k, v in kwargs.items():
                    setattr(traceSignals, k, v)
                traceSignals(self)
            finally:
                for k in kwargs:
                    if k in saved:
                        setattr(traceSignals, k, saved[k])

    def run_sim(self, duration=None, quiet=0):
        from ._Simulation import Simulation
        if self.sim is None:
            # clean start, but keep a trace opened by config_sim(trace=True)
            tracing, tf = _simulator._tracing, _simulator._tf
            _simulator.clear()
            _simulator._tracing, _simulator._tf = tracing, tf
            sim = self
            # if self._config_sim['trace']:
            #    sim = myhdl.traceSignals(self)
            self.sim = Simulation(sim)
        self.sim.run(duration, quiet)

    def quit_sim(self):
        if self.sim is not None:
            self.sim.quit()

    @property
    def vhdl_entity_name(self):
        return self._vhdl_entity_name

    @vhdl_entity_name.setter
    def vhdl_entity_name(self, value):
        from .conversion._toVHDL import check_correct_identifier, ToVHDLError
        name = str(value).lower()
        if check_correct_identifier(name):
            self._vhdl_entity_name = name
        else:
            raise ToVHDLError("Invalid VHDL entity name: %s" % name)

    def _revise_name(self):
        pass
