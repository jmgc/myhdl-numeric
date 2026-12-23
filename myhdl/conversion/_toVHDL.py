#  This file is part of the myhdl library, a Python package for using
#  Python as a Hardware Description Language.
#
#  Copyright (C) 2003-2015 Jan Decaluwe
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
#
#  Support for fixed point numbers and multiple entities (c) Jose M. Gomez


""" myhdl toVHDL conversion module.

"""
# import compiler
# from compiler import ast as astNode
import ast
import inspect
import math
import os
import re
import string
import sys
import warnings
from collections import namedtuple
from copy import copy
from datetime import datetime
from io import StringIO
from types import GeneratorType

from .. import ToVHDLError, ToVHDLWarning, ConversionError
from .. import __version__
from .._ShadowSignal import ConcatSignal, _ShadowSignal
from .._ShadowSignal import _TristateSignal, _TristateDriver
from .._Signal import _Signal, _WaiterList, _SliceSignal, _isListOfSigs
from .._openport import OpenPort
from .._hdlclass import HdlClass
from .._Signal import posedge, negedge
from .._bin import bin
from .._block import _Block
from .._concat import concat
from .._delay import delay
from .._enum import EnumItemType, EnumType
from .._extractHierarchy import (_HierExtr, _isMem, _isRom, _getMemInfo,
                                 _UserVhdlCode, _UserVhdlInstance, _MemInfo,
                                 _RomInfo, _Constant, _getRomInfo,
                                 _makeMemInfo, _makeRomInfo)
from .._instance import _Instantiator
from .._intbv import intbv
from .._misc import downrange
from .._modbv import modbv
from ._widths import (_Width, _WidthGeneric, _is_int, attr_width, body_calls,
                      body_interface_widths, body_widths,
                      generic_names, get_calls, get_width, is_open_list,
                      mark_open_list, match_call, names_of, owner_widths,
                      port_sizes, port_token_names, reset_widths,
                      resolve_port_tokens, set_calls, set_width, use_widths,
                      vhdl)
from .._resolverefs import _suffixer
from .._simulator import now, _simulator
from .._util import _isTupleOfInts, _isTupleOfFloats, _isTupleOfBitArray
from ..conversion._analyze import _analyzeSigs, _analyzeMems, \
    _analyzeGens, _analyzeTopFunc, _Ram, _Rom, _valueOf, _PyInt, \
    _signedBits
from ..conversion._misc import _error, _kind, _context, \
    _ConversionMixin, _Label, _genUniqueSuffix, _isConstant, _isStr, _isNum
from ..conversion._toVHDLPackage import _package
from ..numeric._bitarray import bitarray, _isNumeric, _isNumericType
from ..numeric._sfixba import _F_SPEC
from ..numeric._conversion import numeric_types, numeric_functions_dict, \
    numeric_attributes_dict, raw_bits_methods, \
    to_signed_methods, to_unsigned_methods
from ..numeric._sfixba import sfixba, fixmath
from ..numeric._sintba import sintba
from ..numeric._uintba import uintba

_version = __version__.replace('.', '')
_shortversion = _version.replace('dev', '')
_converting = 0
_profileFunc = None


class _EntitySignature:
    def __init__(self, name, filename, positions, argnames, ports_dict, constants):
        self.name = name
        self.filename = filename
        self.positions = positions
        self.argnames = argnames
        self.ports_dict = ports_dict
        self.const_dict = constants
        if self.argnames:
            self.argnames.sort()
            self.ports_types = {name: _EntitySignature._port_type(self.ports_dict[name])
                                for name in self.argnames}
        else:
            self.ports_types = {}
        if self.const_dict:
            self.ports_types.update({name: _EntitySignature._const_type(self.const_dict[name])
                                     for name in sorted(self.const_dict)})

    @staticmethod
    def _port_type(port):
        value = port.signal
        if isinstance(value, _Signal):
            port_type = (type(value), value._type)
            if value.high is not None:
                port_type += (value.high,)
            if value.low is not None:
                port_type += (value.low,)
            if value.max is not None:
                port_type += (value.max,)
            if value.min is not None:
                port_type += (value.min,)
            return port_type
        elif isinstance(value, _MemInfo):
            return (type(value), type(value.mem[0]), value.mem[0]._type)
        else:
            return (value,)

    @staticmethod
    def _const_type(const):
        value = const.value
        if not value.used:
            return tuple()
        elif isinstance(value, _Constant):
            return (value.value,)
        elif isinstance(value, _RomInfo):
            return value.mem
        else:
            assert False

    @staticmethod
    def fromEntityFrame(entity, frame):
        frame_info = inspect.getframeinfo(frame)
        func_name = frame_info.function
        obj = frame.f_locals.get('self')
        if isinstance(obj, HdlClass):
            # every HdlClass has an hdl() method: name it after the class
            func_name = type(obj).__name__ if func_name == 'hdl' else \
                f"{type(obj).__name__}_{func_name}"
        entity_name = make_correct_identifier(func_name, 'ent')
        # Giving names to port to port signals
        values = inspect.getargvalues(frame)
        return _EntitySignature(entity_name, frame_info.filename, frame_info.positions,
                                entity.ports_list, entity.ports_dict, entity.architecture.const_dict)

    def _concat(self):
        return ((self.name, self.filename) + tuple(self.positions) +
                tuple([value
                       for types in self.ports_types.values()
                       for value in types]))

    def __eq__(self, other):
        if not isinstance(other, _EntitySignature):
            return False
        return (self._concat() == other._concat())

    def __hash__(self):
        return hash(self._concat())


class _CheckCorrectIdentifier:
    # VHDL-2008 reserved words (IEEE 1076-2008, 15.10), plus "elseif",
    # "input" and "output", which the list already had.
    _reserved_words = ["abs", "access", "after", "alias", "all",
                       "and", "architecture", "array", "assert",
                       "assume", "assume_guarantee",
                       "attribute", "begin", "block", "body", "buffer",
                       "bus", "case", "component", "configuration",
                       "constant", "context", "cover", "default",
                       "disconnect", "downto", "else",
                       "elseif", "elsif", "end", "entity", "exit",
                       "fairness", "file", "for", "force",
                       "function", "generate", "generic", "group",
                       "guarded", "if", "impure", "in", "inertial",
                       "inout", "input", "is", "label", "library", "linkage",
                       "literal", "loop", "map", "mod", "nand", "new",
                       "next", "nor", "not", "null", "of", "on", "open",
                       "or", "others", "out", "output", "package",
                       "parameter", "port",
                       "postponed", "procedure", "process", "property",
                       "protected", "pure",
                       "range", "record", "register", "reject", "release",
                       "rem", "report", "restrict", "restrict_guarantee",
                       "return", "rol", "ror", "select", "sequence",
                       "severity", "signal", "shared", "sla", "sll", "sra",
                       "srl", "strong", "subtype", "then", "to", "transport",
                       "type", "unaffected", "units", "until", "use",
                       "variable", "vmode", "vprop", "vunit",
                       "wait", "when", "while", "with", "xnor", "xor"]

    def __call__(self, name: str):
        _name = name.lower()
        if _name in self._reserved_words:
            return False
        if _name[0] in string.digits:
            return False
        if _name[0] == '_':
            return False
        if _name[-1] == '_':
            return False
        if '-' in _name:
            return False
        if '__' in _name:
            return False
        return True


check_correct_identifier = _CheckCorrectIdentifier()


def is_basic_identifier(name: str) -> bool:
    """ True if name is a legal VHDL basic identifier: letters, digits
    and single underscores, not a reserved word. (check_correct_identifier
    also accepts names such as mem(0).) """
    return (re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', name) is not None and
            check_correct_identifier(name))


def _customEntityName(p_entity):
    """ The vhdl_entity_name of a block, or None. """
    return getattr(p_entity, 'vhdl_entity_name', None) or None


def _vhdlInstance(p_entity):
    """ The vhdl_instance of a block, or None: the block stands for an
    existing VHDL entity, which the convertor instantiates, not writes. """
    code = getattr(p_entity, 'vhdl_code', None)
    return code if isinstance(code, _UserVhdlInstance) else None


def make_correct_identifier(name: str, suffix: str) -> str:
    """Return name as a legal VHDL basic identifier.

    Legal names are returned unchanged. Otherwise '-' becomes '_',
    repeated '_' are collapsed, leading and trailing '_' are removed, and
    suffix is added when the result is empty, starts with a digit or is a
    reserved word (e.g. '_mfunc' -> 'mfunc', 'ACCESS' -> 'ACCESS_PROC').
    """
    if check_correct_identifier(name):
        return name
    new_name = name.replace('-', '_')
    while '__' in new_name:
        new_name = new_name.replace('__', '_')
    new_name = new_name.strip('_')
    if not new_name:
        return suffix
    if new_name[0] in string.digits:
        new_name = suffix + '_' + new_name
    if not check_correct_identifier(new_name):
        new_name = new_name + '_' + suffix
    return new_name


def _renameSignal(sig, name):
    sig._name = name


def _renameMem(mem, name):
    mem.name = name
    for idx, s in enumerate(mem.mem):
        s._name = "%s(%d)" % (name, idx)


def _isIntbv(obj):
    """Whether obj is an intbv (or modbv), or a signal of one."""
    if isinstance(obj, _Signal):
        obj = obj._val
    return isinstance(obj, intbv)


def _keepsRange(sig):
    """Whether a port with actual sig keeps its index range.

    An unconstrained port takes the range of its actual: a slice sig(h, l)
    with l != 0 would not index from 0.
    """
    return isinstance(sig, _SliceSignal) and sig._right not in (None, 0)


def _portSignals(objs, depth=2):
    """The signals in objs and in their attributes (interfaces)."""
    result = []
    for obj in objs:
        if isinstance(obj, _Signal):
            result.append(obj)
        elif depth > 0 and hasattr(obj, '__dict__') and \
                not isinstance(obj, type) and not callable(obj):
            result += _portSignals(vars(obj).values(), depth - 1)
    return result


def _portLists(objs, depth=2):
    """The lists of signals in objs and in their attributes (interfaces)."""
    result = []
    for obj in objs:
        if isinstance(obj, list):
            if obj and all(isinstance(o, _Signal) for o in obj):
                result.append(obj)
        elif depth > 0 and hasattr(obj, '__dict__') and \
                not isinstance(obj, type) and not callable(obj):
            result += _portLists(vars(obj).values(), depth - 1)
    return result


class _GenerateHierarchy:
    def __init__(self, use_generics=False):
        self.use_generics = use_generics
        # id(p_entity) -> {python argument name: generic name}
        self.width_generics = {}
        self.entities_list = []
        self.mem_types = {}
        self.enum_types = {}
        self.rom_types = {}
        self.sfixed = False
        self.userCodeMap = {'verilog': {},
                            'vhdl': {}
                            }
        self._enumTypeDict = {}

    def __call__(self, h, stdLogicPorts):
        # The conversion replaces each entity's .obj by its own generators.
        # Put the user's objects back afterwards, so that a block can still be
        # simulated after it has been converted (verify does exactly that).
        saved_objs = [(inst, inst.obj) for inst in self._flatten(h.hierarchy[:])]
        try:
            return self._convert(h, stdLogicPorts)
        finally:
            for inst, obj in saved_objs:
                inst.obj = obj

    def _convert(self, h, stdLogicPorts):
        from .._extractHierarchy import _Instance
        p_entity_dict = {}
        p_offsprings_dict = {}
        p_v_entity_dict = {}
        entity_list = self._flatten(h.hierarchy[:])
        self.std_logic_ports = stdLogicPorts
        # Lists of signals given to an instance as a port: their element
        # type must be the same in the parent and the child.
        self.port_lists = set()
        for inst in entity_list:
            info = inspect.getargvalues(inst.frame)
            for n in info.args:
                v = info.locals.get(n)
                if isinstance(v, list):
                    self.port_lists.add(id(v))
        self.userCodeMap = h.userCodeMap
        absnames = h.names

        entity_names_dict = dict()
        reset_widths()

        # Search the associated entities (components)
        for idx, p_entity in enumerate(entity_list):
            p_subentitylist = []
            frame = p_entity.frame

            for p_subentity in entity_list[idx:]:
                if (isinstance(p_subentity, _Instance) and id(p_subentity.frame.f_back) == id(frame)) or \
                        (isinstance(p_subentity, _Block) and
                         id(getattr(p_subentity, '_parent_frame', p_subentity.callinfo.frame)) == id(frame)):
                    p_subentitylist.append(p_subentity)
                    if p_subentity not in p_offsprings_dict:
                        p_offsprings_dict[p_subentity] = p_entity
                    else:
                        raise ToVHDLError("Offspring has two parents:"
                                          " %s-> %s, %s" %
                                          (p_subentity.name,
                                           p_entity.name,
                                           p_offsprings_dict[p_subentity].name)
                                          )

            p_entity_dict[p_entity] = p_subentitylist

        entity_list.reverse()

        name_counter = 0

        objects_set = set()

        for p_entity in entity_list:

            basename = p_entity.name

            components_list = []

            p_subentities = p_entity_dict[p_entity]

            if getattr(p_entity, 'func', False) is None:
                if p_entity not in p_offsprings_dict:
                    raise ToVHDLError(_error.NotSupported, "Top func: %s" %
                                      p_entity.name)

                p_parent_entity = p_offsprings_dict[p_entity]
                p_parent_subentities = p_entity_dict[p_parent_entity]
                p_parent_subentities.remove(p_entity)
                p_parent_subentities.extend(p_subentities)
                continue

            entity_names = set()

            for p_subentity in p_subentities:
                if p_subentity.vhdl_entity_name:
                    new_name = p_subentity.name
                    if new_name in entity_names:
                        raise ToVHDLError(_error.DuplicatedEntity, new_name)
                else:
                    new_name = p_subentity.name.upper()
                    while new_name in entity_names:
                        new_name = p_subentity.name.upper() + _genUniqueSuffix.next()

                entity_names.add(new_name)
                entity_names_dict[f"{basename}.{new_name}"] = basename
                p_subentity.name = new_name
                subentity = p_v_entity_dict[p_subentity]
                subentity.basename = basename
                subentity.name = p_subentity.name
                component = vhd_component(subentity.name, subentity)
                components_list.append(component)
                component._clean_signals(1)

            p_entity_obj = self._flatten_block(p_entity.obj)
            # After having determined the signals and other elements, the
            # duplicated generators are deleted. It has to be done between
            # generating the signals and analyzing the top function to avoid
            # problems with interfaces.
            # Keep the original order (a set difference would order them by
            # object id, which changes the generated names from run to run).
            p_entity_obj = [obj for obj in dict.fromkeys(p_entity_obj)
                            if obj not in objects_set]
            objects_set.update(p_entity_obj)
            p_entity.obj = p_entity_obj

            self._check_generators(p_entity_obj)
            # Number the generated labels per entity.
            _Label.reset()
            self._registerWidths(p_entity)
            gen_list = _analyzeGens(p_entity_obj, absnames,
                                    self.width_generics.get(id(p_entity)))

            self._analyzeEnums(gen_list)

            sigs_list, mems_list, _ = _analyzeSigs([p_entity], hdl='VHDL',
                                                   initlevel=p_entity.level - 1)
            _annotateTypes(gen_list)

            elargs = self._instance_args(p_entity)

            # Infer interface
            if isinstance(p_entity.obj, _Block):
                p_entity.obj._inferInterface()
                intf = p_entity.obj
            else:
                intf = _analyzeTopFunc(p_entity.func, *elargs, **{})
            intf.name = p_entity.name

            # Updating the components ports
            for component in components_list:
                component._update()

            # Giving names to port to port signals
            values = inspect.getargvalues(p_entity.frame)
            names_list = []
            sigs_dict, mems_dict, _, _ = \
                self._flattenNames(values.locals.keys(), values.locals,
                                   names_list, sigs_list + mems_list)
            revert_sigs_list = []
            revert_mems_list = []
            for n, s in sigs_dict.items():
                if s._name is None:
                    s._name = n
                    revert_sigs_list.append(s)

            # Updating the slice signals
            for sig in sigs_dict.values():
                if sig._slicesigs:
                    for s in sig._slicesigs:
                        s._setName("VHDL")

            # Naming the signals members of a memory
            for n, m in mems_dict.items():
                m.name = n
                revert_mems_list.append(m)
                for idx, s in enumerate(m.mem):
                    s._name = "%s(%d)" % (n, idx)

            # Adding the local signals
            sigs_dict.update([(s._name, s) for s in sigs_list])
            # A signal of a deeper entity that this one only forces is not
            # declared here: the force uses its external name.
            for n in _forceOnly(sigs_dict, gen_list, components_list):
                sigs_dict.pop(n)
            # Adding the local mems. It must be done after naming the contents
            mems_dict.update([(m.name, m) for m in mems_list])

            self._sanity_checks(intf)

            self._update_assigns(sigs_dict.values())

            vhd_ports_dict, vhd_ports_convert = \
                self._revisePorts(intf, stdLogicPorts)

            self._update_mems(mems_dict.values())
            self._update_slices(sigs_dict.values())

            # Removing the ports signals
            for n in intf.argnames:
                if n in sigs_dict:
                    sigs_dict.pop(n)
            # Removing the ports arrays
            for n in intf.argnames:
                if n in mems_dict:
                    mems_dict.pop(n)

            # VHDL ignores case: a signal or memory whose name differs from
            # a port's or an earlier one's only in case gets a suffix
            taken = [n for n in intf.argnames]
            for names_dict, rename in ((sigs_dict, _renameSignal),
                                       (mems_dict, _renameMem)):
                for n in list(names_dict):
                    obj = names_dict[n]
                    if n.lower() in (t.lower() for t in taken):
                        new = _suffixer(n, taken)
                        names_dict.pop(n)
                        rename(obj, new)
                        names_dict[new] = obj
                        n = new
                    taken.append(n)

            vhd_signals_dict = dict((s.name, s) for s in vhd_ports_convert)

            for s in sigs_dict.values():
                vhd_obj = inferVhdlObj(s)
                v_s = vhd_signal(s._name, s, vhd_obj, s._used)
                v_s._read_base()
                vhd_signals_dict[s._name] = v_s
                if isinstance(vhd_obj, vhd_enum):
                    self.enum_types[vhd_obj._type] = vhd_obj
                elif isinstance(vhd_obj, vhd_sfixed):
                    self.sfixed = True

            for mem in mems_dict.values():
                vhd_obj = inferVhdlObj(mem)
                v_s = vhd_signal(mem.name, mem, vhd_obj, mem._used)
                v_s._read_base()
                vhd_signals_dict[mem.name] = v_s
                self.mem_types[vhd_obj.toStr(False)] = vhd_obj
                if isinstance(vhd_obj, vhd_array):
                    if isinstance(vhd_obj.type, vhd_enum):
                        self.enum_types[vhd_obj.type._type] = vhd_obj.type
                    elif isinstance(vhd_obj.type, vhd_sfixed):
                        self.sfixed = True

            vhd_consts_dict = {}
            for name, const in p_entity.constdict.items():
                if isinstance(const, _Constant):
                    value = const
                    const = value.value
                else:
                    value = _Constant(name, const)
                vhd_obj = inferVhdlObj(const)
                name = _suffixer(name.upper(), taken + list(vhd_consts_dict))
                value.name = name
                vhd_consts_dict[name] = vhd_constant(name,
                                                     value,
                                                     vhd_obj,
                                                     False)
                if isinstance(vhd_obj, vhd_enum):
                    vhd_obj._type._setName(const._name)
                    self.enum_types[vhd_obj._type] = vhd_obj

            for name, rom in p_entity.romdict.items():
                if rom.used:
                    vhd_obj = inferVhdlObj(rom)
                    if vhd_obj.type is None:
                        raise ToVHDLError(_error.InconsistentType, name)
                    rom.orig_name = name
                    name = _suffixer(name.upper(),
                                     taken + list(vhd_consts_dict))
                    rom.name = name
                    vhd_consts_dict[name] = vhd_constant(name,
                                                         rom,
                                                         vhd_obj,
                                                         False)
                    self.rom_types[vhd_obj.toStr(False)] = vhd_obj
                    if isinstance(vhd_obj, vhd_array):
                        if isinstance(vhd_obj.type, vhd_enum):
                            vhd_obj.type._type._setName(rom.name)
                            self.enum_types[vhd_obj.type._type] = vhd_obj

            components_list.sort(key=lambda x: x.name)
            component_names = set()
            for c in components_list:
                component_name = c.name.upper()
                while component_name in component_names:
                    component_name = c.name.upper() + _genUniqueSuffix.next()
                c.name = component_name
                component_names.add(component_name)
            components = {c.name: c for c in components_list}
            assert len(components) == len(components_list)
            architecture = vhd_architecture(list(sigs_dict.keys()) +
                                            list(mems_dict.keys()),
                                            vhd_signals_dict,
                                            vhd_consts_dict,
                                            components=components)

            entity = vhd_entity(p_entity.name, intf.argnames, vhd_ports_dict,
                                p_entity, p_entity.level, architecture=architecture)
            architecture.entity = entity

            for port in entity.ports_dict.values():
                port.entity = entity

            for signal in architecture.sigs_dict.values():
                signal.entity = entity
                signal.architecture = architecture

            process_list = []

            for generator in gen_list:
                if isinstance(generator, _UserVhdlCode):
                    process = vhd_process([], {}, generator, entity,
                                          architecture)
                else:
                    varlist = list(generator.vardict.keys())
                    varlist.sort()
                    vhd_vars_dict = {}
                    for name, var in generator.vardict.items():
                        vhd_obj = inferVhdlObj(var)
                        if isinstance(vhd_obj, vhd_enum):
                            self.enum_types[vhd_obj._type] = vhd_obj
                        if isinstance(vhd_obj, vhd_sfixed):
                            self.sfixed = True
                        vhd_vars_dict[name] = \
                            vhd_variable(name, var, vhd_obj, entity=entity,
                                         used=True, architecture=architecture)
                    process = vhd_process(varlist, vhd_vars_dict, generator,
                                          entity, architecture)
                    for var in vhd_vars_dict.values():
                        var.process = process

                process_list.append(process)

            process_list.reverse()
            architecture.process_list = process_list

            for name in architecture.components:
                component = architecture.components[name]
                for element in component.entity.ports_dict.values():
                    element._read_base()
                    sig = element.signal
                    if isinstance(sig, _MemInfo):
                        name = sig.name
                        assign = False
                    else:
                        name = sig._name
                        assign = sig._assign
                    if isinstance(sig, OpenPort) and element.direction == "out":
                        name = "open"
                    elif (not element.read) and (element.direction == "out"):
                        s_dict = dict(intf.argdict)
                        for n, s in s_dict.items():
                            if isinstance(s, _Signal) and \
                                    (s._assign is not None) and \
                                    name == s._assign._name and s._name:
                                name = n
                                break
                        else:
                            name = "open"
                            warnings.warn("%s: %s.%s" % (_error.UnusedPort,
                                                         component.name,
                                                         element.name),
                                          category=ToVHDLWarning
                                          )
                    elif (not element.driven) and (element.direction == "in"):
                        if isinstance(assign, _Signal) and \
                                assign._name is not None:
                            name = assign._name
                        else:
                            # If the port is an array and has to be intialized to a value,
                            # it must be done by a helping signal
                            if isinstance(element.vhd_type, vhd_array):
                                array_name = element.name
                                used_names = architecture.sigs_list + \
                                             list(architecture.const_dict.keys())
                                array_name = _suffixer(array_name, used_names)
                                array_signal = vhd_signal(array_name, element.signal,
                                                          element.vhd_type, entity, architecture)
                                array_signal.assign = element.assign
                                array_signal.signal_conversion = copy(element.signal_conversion)
                                array_signal.signal_conversion[0].target = array_name
                                architecture.sigs_list.append(array_name)
                                architecture.sigs_dict[array_name] = array_signal
                                name = array_signal.name
                            else:
                                name = element.vhd_type.literal(element.internal)

                    component.ports_signals_dict[element.name] = name

                component.parent = entity
                component.architecture = architecture

            for s in revert_sigs_list:
                s._name = None
            for m in revert_mems_list:
                m.name = None

            p_v_entity_dict[p_entity] = entity
            self.entities_list.append((entity, p_entity))

            entity._clean_signals()
        return self

    def _analyzeEnums(self, gen_list):
        for gen in gen_list:
            if not isinstance(gen, _UserVhdlCode):
                for e in gen.enumTypes:
                    for t in self._enumTypeDict.values():
                        if e.is_equal(t):
                            e._setName(t._name)
                            break
                    else:
                        if e._name in self._enumTypeDict:
                            suf = _genUniqueSuffix.next()
                            e._setName(e._name + suf)
                            self._enumTypeDict[e._name] = e
                        else:
                            self._enumTypeDict[e._name] = e

    def _flatten(self, *args):
        arglist = []
        for arg in args:
            if id(arg) in self.userCodeMap['vhdl']:
                arglist.append(self.userCodeMap['vhdl'][id(arg)])
            elif isinstance(arg, (list, tuple, set)):
                for item in arg:
                    arglist.extend(self._flatten(item))
            else:
                arglist.append(arg)
        return arglist

    def _flatten_block(self, *args):
        arglist = []
        for arg in args:
            if id(arg) in self.userCodeMap['vhdl']:
                arglist.append(self.userCodeMap['vhdl'][id(arg)])
            elif isinstance(arg, (list, tuple, set, _Block)):
                for item in arg:
                    arglist.extend(self._flatten_block(item))
            else:
                arglist.append(arg)
        return arglist

    def _flattenNames(self, args_list, args_dict, names_list, existing_signals,
                      base_name=''):
        sigs_dict = {}
        mems_dict = {}
        const_dict = {}
        roms_dict = {}
        for name in args_list:
            if name not in args_dict:
                continue
            obj = args_dict[name]
            old_name = base_name + name
            if isinstance(obj, _Signal):
                if isinstance(obj, _SliceSignal):
                    continue
                if old_name in names_list:
                    arg_name = _suffixer(old_name, names_list)
                else:
                    arg_name = old_name
                id_obj = id(obj)
                for s in existing_signals:
                    if id(s) == id_obj:
                        break
                else:
                    sigs_dict[arg_name] = obj
                    names_list.append(arg_name)
            elif isinstance(obj, _Constant):
                if old_name in names_list:
                    arg_name = _suffixer(old_name, names_list)
                else:
                    arg_name = old_name
                const_dict[arg_name] = obj
                names_list.append(arg_name)
            elif isinstance(obj, (int, float, EnumItemType)):
                if old_name in names_list:
                    arg_name = _suffixer(old_name, names_list)
                else:
                    arg_name = old_name
                const_dict[arg_name] = obj
                names_list.append(arg_name)
            elif _isListOfSigs(obj):
                if old_name in names_list:
                    arg_name = _suffixer(old_name, names_list)
                else:
                    arg_name = old_name
                id_obj = id(obj)
                for m in existing_signals:
                    if id(getattr(m, "mem", None)) == id_obj:
                        break
                else:
                    mems_dict[arg_name] = _makeMemInfo(obj)
                    names_list.append(arg_name)
            elif _isTupleOfInts(obj) or _isTupleOfFloats(obj) or _isTupleOfBitArray(obj):
                if old_name in names_list:
                    arg_name = _suffixer(old_name, names_list)
                else:
                    arg_name = old_name
                roms_dict[arg_name] = _makeRomInfo(arg_name, obj)
                names_list.append(arg_name)
            elif (not isinstance(obj, _Instantiator)) and \
                    hasattr(obj, '__dict__') and obj.__dict__ is not None:
                attr_list = list(obj.__dict__.keys())
                attr_list.sort()
                new_sigs, new_mems, new_const, new_roms = \
                    self._flattenNames(attr_list, obj.__dict__,
                                       names_list, existing_signals,
                                       old_name + '_')
                sigs_dict.update(new_sigs)
                mems_dict.update(new_mems)
                const_dict.update(new_const)
                roms_dict.update(new_roms)

        return sigs_dict, mems_dict, const_dict, roms_dict

    def _revisePorts(self, intf, stdLogicPorts):
        vhd_ports_dict = {}
        vhd_ports_convert = []

        for s in intf.argdict.values():
            if isinstance(s, _MemInfo):
                for sig in s.mem:
                    if not s._driven:
                        s._driven = sig._driven
                    if not s._read:
                        s._read = sig._read
            elif s._slicesigs:
                for sig in s._slicesigs:
                    if not sig._driven:
                        s._driven = sig._driven
                    if not s._read:
                        s._read = sig._read
            elif s._assign and s._assign is not None:
                sig = s._assign
                s._driven = "wire"
                sig._read = True

        for name, s in intf.argdict.items():
            vhd_obj = inferVhdlObj(s)
            port = vhd_port(name, s, vhd_obj)
            if isinstance(vhd_obj, vhd_enum):
                self.enum_types[vhd_obj._type] = vhd_obj
            elif isinstance(vhd_obj, vhd_sfixed):
                self.sfixed = True
            elif isinstance(vhd_obj, vhd_array):
                if isinstance(vhd_obj.type, vhd_sfixed):
                    self.sfixed = True
            # change name to convert to std_logic, or
            # make sure signal name is equal to its port name
            convert_port = False
            if isinstance(s, _Signal):
                ds = s
            elif isinstance(s, _MemInfo):
                ds = s.elObj

            if stdLogicPorts and ds._type in (intbv, bitarray, uintba, sintba, sfixba):
                final_name = port.name + "_num"
                convert_port = port.name

                if isinstance(port.vhd_type, vhd_array):
                    vhd_obj = vhd_array(s.depth, vhd_vector(len(port.vhd_type.type)))
                    if port.vhd_type.open_element:
                        # the open-element type of the unconstrained port
                        self.mem_types[_convertedArray(
                            port.vhd_type, True).toStr(False)] = \
                            _convertedArray(port.vhd_type, True)
                    vhd_ports_convert.append(vhd_signal(port.name, port.signal,
                                                        port.vhd_type, True))
                else:
                    vhd_ports_convert.append(vhd_signal(port.name, port.signal,
                                                        port.vhd_type, True))

                for sl in ds._slicesigs:
                    sl._setName('VHDL')
            else:
                final_name = port.name
            # a shadow signal port (slice, concat) is read-only: its source
            # is outside the entity, so the port is an input
            shadow = isinstance(s, _ShadowSignal) and \
                not isinstance(s, _TristateSignal)
            if s._driven and not shadow and \
                    not (isinstance(s, _Signal) and
                         isinstance(s._assign, _Signal) and
                         s._assign._driven is None):
                if s._read and isinstance(ds, _TristateSignal):
                    port_direction = "inout"
                else:
                    port_direction = "out"
                if convert_port:
                    s._read = True
                s._used = True
            else:
                if not s._read:
                    warnings.warn("%s: %s.%s" % (_error.UnusedPort,
                                                 intf.name,
                                                 port.name),
                                  category=ToVHDLWarning
                                  )
                else:
                    s._used = True
                port_direction = "in"
                if convert_port:
                    s._driven = True

            port.direction = port_direction
            port.name = final_name
            port.convert = convert_port
            vhd_ports_dict[name] = port
            if isinstance(port.signal, _MemInfo):
                self.mem_types[vhd_obj.toStr(False)] = vhd_obj

        # Indicate to the components that the signal is managed by the port
        for port in vhd_ports_dict.values():
            s = port.signal
            if port.direction == "in":
                s._driven = "reg"
            else:
                s._read = True

        return vhd_ports_dict, vhd_ports_convert

    def _update_mems(self, mems_list):
        _analyzeMems(mems_list, "VHDL")
        for s in mems_list:
            for sig in s.mem:
                if not sig._driven:
                    sig._driven = s._driven
                sig._read = s._read

    def _update_slices(self, sigs_list):
        for s in sigs_list:
            for sig in s._slicesigs:
                sig._setName("VHDL")
                if not sig._driven:
                    sig._driven = s._driven
                sig._read = s._read

    def _update_assigns(self, sigs_list):
        # Updating the assign signals
        for sig in sigs_list:
            if sig._assign and sig._assign._driven is not None:
                sig._driven = "wire"
                sig._assign._read = True

    def _registerWidths(self, p_entity):
        """Register the widths p_entity's body declares, as expressions.

        Only for sub-entities with use_generics: the integer arguments of the
        block become generics, and the widths of the signals its body
        declares are written in terms of them. Makes p_entity the entity
        whose widths inferVhdlObj uses.
        """
        use_widths(p_entity)
        if not self.use_generics or p_entity.level <= 1:
            return
        info = inspect.getargvalues(p_entity.frame)
        values = info.locals
        taken = [n for n in values if n not in info.args]
        generics = generic_names(info.args, values, taken)
        self.width_generics[id(p_entity)] = generics
        # The ports are unconstrained: their widths are their attributes.
        # Ports converted to std_logic_vector (std_logic_ports) too: their
        # widths are the attributes of the _num port, except sfixed ones,
        # whose bounds a std_logic_vector does not carry: they stay fixed.
        fixed = (sfixba,) if getattr(self, 'std_logic_ports', False) else ()
        for sig in _portSignals([values[n] for n in info.args]):
            if getattr(sig, '_type', None) in fixed or _keepsRange(sig):
                continue
            sizes = port_sizes(sig)
            if sizes is not None:
                set_width(p_entity, sig, sizes)
        # A list port has an open element: its elements' widths are
        # port'element attributes, and every entity declares the list with
        # the same open-element type.
        for lst in _portLists([values[n] for n in info.args]):
            if getattr(lst[0], '_type', None) in fixed:
                continue
            sizes = [port_sizes(sig) for sig in lst]
            if any(s is None for s in sizes) or \
                    len({tuple(int(x) for x in s) for s in sizes}) != 1:
                continue
            # One token for all the elements: they all are port'element.
            for sig in lst:
                set_width(p_entity, sig, sizes[0])
            mark_open_list(lst)
        if generics:
            set_calls(p_entity, body_calls(p_entity.func, values, generics))
        for name, sizes in body_widths(p_entity.func, values,
                                       generics).items():
            obj = values[name]
            if isinstance(obj, list) and \
                    id(obj) in getattr(self, 'port_lists', ()):
                continue
            for sig in (obj if isinstance(obj, list) else [obj]):
                set_width(p_entity, sig, sizes)
        if not generics:
            return
        for sig, sizes in body_interface_widths(p_entity.func, values,
                                                generics):
            set_width(p_entity, sig, sizes)

    def _check_generators(self, generator_list):
        for generator in generator_list:
            if not isinstance(generator, (GeneratorType, _Instantiator,
                                          _UserVhdlCode)):
                raise ToVHDLError(_error.ArgType, "%s" % generator)

    def _instance_args(self, instance):
        parent = instance.frame

        argcount = parent.f_code.co_argcount
        varnames = parent.f_code.co_varnames
        argnames = varnames[:argcount]

        topdict = instance.frame.f_locals

        instargs = []
        for argname in argnames:
            instargs.append(topdict[argname])

        return instargs

    def _sanity_checks(self, intf):
        # sanity checks on interface
        for port_name in intf.argnames:
            s = intf.argdict[port_name]
            if isinstance(s, _Signal):
                if s._name is None and not isinstance(s, _SliceSignal):
                    raise ToVHDLError(_error.ShadowingSignal,
                                      "%s.%s" % (intf.name, port_name))
                if s._inList is not None:
                    # raise ToVHDLError(_error.PortInList,
                    #                   "%s.%s" % (self.name, port.name))
                    pass


class vhd_slice:
    def __init__(self, start, stop=None):
        self.start = int(start)
        self.stop = None
        if stop is not None:
            self.stop = int(stop)

            if self.stop >= self.start:
                raise IndexError("The stop value must be always smaller than"
                                 "the start one")

    def toStr(self):
        if self.stop is None:
            return "(%d)" % self.start
        elif (self.start - 1) == self.stop:
            return "(%d)" % self.stop
        else:
            return "((%d - 1) downto %d)" % (self.start, self.stop)


class vhd_assign:
    def __init__(self, *args):
        l = len(args)
        if l == 2:
            self.target = args[0]
            self.source = args[1]
            self.target_slice = self.source_slice = None
        elif l == 3:
            self.target = args[0]
            self.target_slice = args[1]
            self.source = args[2]
            self.source_slice = None
        elif l == 4:
            self.target = args[0]
            self.target_slice = args[1]
            self.source = args[2]
            self.source_slice = args[3]
        else:
            raise TypeError("Only two, three or four parameters are allowed.")

    def toStr(self):
        target = self.target
        if self.target_slice is not None:
            target = "%s%s" % (target, self.target_slice.toStr())
        source = self.source
        if isinstance(source, list):
            if self.target_slice is not None or \
                    self.source_slice is not None:
                raise ToVHDLError("Slice not available in array assignment.")
            if len(source) > 1:
                lines = []
                initial_string = "%s <= (" % target
                indent_string = ' ' * len(initial_string)
                offset_string = ",\n%s" % indent_string
                for l in source:
                    lines.append("%s%s" % (initial_string, l))
                    initial_string = offset_string
                lines.append("\n%s);\n" % indent_string)
                return "".join(lines)
            else:
                return "%s <= (others => %s);" % (target, source[0])
        else:
            if self.source_slice is not None:
                source = "%s%s" % (source, self.source_slice.toStr())

            return "%s <= %s;\n" % (target, source)


class vhd_signal:
    def __init__(self, name, signal, vhd_type,
                 entity=None, architecture=None):
        self.name = name
        self.signal = signal
        self.vhd_type = vhd_type
        self.driven = None
        self.read = False
        self.entity = entity
        self.architecture = architecture
        self.assign = None
        self.internal = None
        self.signal_conversion = []

    @property
    def used(self):
        return self.signal._used or self.signal._read or self.signal._driven

    def _read_concat(self):
        sig = self.signal
        ini = bitarray(sig._initval, sig._nrbits, 0)
        # a ConcatSignal holds raw bits (std_logic_vector, inferVhdlObj of
        # a bitarray): numeric sources and constants are cast to it
        hi = sig._nrbits
        for a in sig._args:
            if isinstance(a, bool):
                w = 1
            else:
                w = len(a)
            lo = hi - w
            target = sig._name
            # an undriven, unnamed source holds its initial value
            named = sig._named_source(a, hi, lo, w, "VHDL")
            if w == 1:
                if named:
                    # isinstance(a._type , bool): <- doesn't work
                    if a._type == bool:
                        target_slice = vhd_slice(lo)
                        source = a._name
                        source_slice = None
                    else:
                        target_slice = vhd_slice(lo)
                        source = a._name
                        source_slice = vhd_slice(0)
                else:
                    target_slice = vhd_slice(lo)
                    source = vhd_std_logic().literal(ini[lo])
                    source_slice = None
            else:
                if named:
                    target_slice = vhd_slice(hi, lo)
                    source = a._name
                    src_vhd = inferVhdlObj(a)
                    if isinstance(src_vhd, (vhd_unsigned, vhd_signed)):
                        source = "std_logic_vector(%s)" % source
                    elif isinstance(src_vhd, vhd_sfixed):
                        source = "to_slv(%s)" % source
                    source_slice = None
                else:
                    target_slice = vhd_slice(hi, lo)
                    source = vhd_vector(w).literal(ini[hi:lo])
                    source_slice = None
            hi = lo
            self.signal_conversion.append(vhd_assign(target,
                                                     target_slice,
                                                     source,
                                                     source_slice))

    def _read_tristate(self):
        sig = self.signal
        for d in sig._drivers:
            if d._driven:
                self.signal_conversion.append(vhd_assign(sig._name, d._name))

    def _read_base(self):
        sig = self.signal
        if sig._driven:
            self.driven = sig._driven
        # Clock or reset signal
        if hasattr(sig, '_seq') and sig._seq:
            sig._read = True
        if sig._read:
            self.read = sig._read

        if isinstance(sig, _MemInfo):
            for s in self.signal.mem:
                if s._driven:
                    if self.driven == "reg":
                        self.driven = "reg"
                    else:
                        self.driven = "wire"
                if s._read:
                    self.read = s._read

            for s in self.signal.mem:
                s._driven = self.driven
                s._read = self.read

            self.internal = [s._init for s in self.signal.mem]
        else:
            self.internal = sig._init
            if sig._assign is not None:
                self.assign = sig._assign._name

        if self.driven:
            if not self.read and \
                    not isinstance(sig, (_TristateDriver, OpenPort)):
                warnings.warn("%s: %s" % (_error.UnreadSignal,
                                          self.name),
                              category=ToVHDLWarning
                              )
            if self.driven == "wire":
                if isinstance(sig, ConcatSignal):
                    self._read_concat()
                elif isinstance(sig, _TristateSignal):
                    self._read_tristate()
                elif self.assign is not None:
                    self.signal_conversion.append(vhd_assign(self.name,
                                                             self.assign))
            # the following line implements initial value assignments
            # print >> f, "%s %s%s = %s;" % (s._driven, r, s._name,
            # int(s._val))
        elif self.read:
            # the original exception
            # raise ToVHDLError(_error.UndrivenSignal, s._name)
            # changed to a warning and a continuous assignment to a wire
            warnings.warn("%s: %s" % (_error.UndrivenSignal,
                                      self.name),
                          category=ToVHDLWarning
                          )
            const_data = self.vhd_type.literal(self.internal)
            self.signal_conversion.append(vhd_assign(self.name, const_data))
            sig._driven = "reg"

    def _update(self):
        if isinstance(self.signal, _MemInfo):
            self.signal.name = self.name
            if self.driven:
                self.signal._driven = self.driven
            if self.used:
                self.signal._used = True
            if self.read:
                self.signal._read = self.read
            for idx, s in enumerate(self.signal.mem):
                s._name = "%s(%d)" % (self.name, idx)
                if self.used:
                    s._used = True
                if self.driven:
                    s._driven = self.driven
                if self.read:
                    s._read = self.read
                if not s._nrbits:
                    raise ConversionError(_error.UndefinedBitWidth, s._name)
                if not isinstance(s.val, type(self.signal.elObj.val)):
                    raise ConversionError(_error.InconsistentType, s._name)
                if s._nrbits != self.signal.elObj._nrbits:
                    raise ConversionError(_error.InconsistentBitWidth, s._name)
        else:
            self.signal._name = self.name
            if self.driven:
                self.signal._driven = self.driven
            if self.used:
                self.signal._used = True
            if self.signal._slicesigs:
                for s in self.signal._slicesigs:
                    s._setName("VHDL")


class vhd_port(vhd_signal):
    def __init__(self, name, signal, vhd_type, direction=None, entity=None):
        vhd_signal.__init__(self, name, signal, vhd_type, entity=entity)
        self.direction = direction
        self.convert = False
        self.init_signals = False

    def _update(self):
        if self.convert:
            name = self.convert
        else:
            name = self.name
        if isinstance(self.signal, _MemInfo):
            self.signal.name = name
            for idx, signal in enumerate(self.signal.mem):
                signal._name = "%s(%d)" % (name, idx)
                # signal._inList = self.signal
        else:
            self.signal._name = name
            if self.signal._slicesigs:
                for s in self.signal._slicesigs:
                    s._setName("VHDL")


class vhd_constant:
    def __init__(self, name, value, vhd_type,
                 used=False, entity=None, architecture=None):
        self.name = name
        self.value = value
        self.vhd_type = vhd_type
        self.entity = entity
        self.architecture = architecture

    @property
    def used(self):
        return self.value.used

    @used.setter
    def used(self, val):
        self.value.used = bool(val)

    def _update(self):
        self.value.name = self.name


class vhd_variable:
    def __init__(self, name, value, vhd_type,
                 used=False, entity=None, architecture=None, process=None):
        self.name = name
        self.value = value
        self.vhd_type = vhd_type
        self.used = used
        self.entity = entity
        self.architecture = architecture
        self.process = process


class vhd_entity:
    def __init__(self, name, ports_list, ports_dict, instance,
                 level=0, init_signals=False, architecture=None):
        self.name = name
        self.basename = ''
        self.signature = None
        self.vhdl_name = name
        self.generics = []
        # Sub-entities with use_generics have unconstrained ports.
        self.open_ports = False
        self.ports_list = ports_list
        self.ports_dict = ports_dict
        self.instance = instance
        self.level = level
        self.init_signals = init_signals
        self.architecture = architecture

    def _update(self):
        self.architecture._update()

        for port in self.ports_dict.values():
            port._update()

    def _memory_update(self):
        mems = [m for m in [comp.entity.ports_dict.values()
                            for comp in self.architecture.components_list]
                if isinstance(m, _MemInfo)]

        return mems

    def _clean_signals(self, level=1):
        for port in self.ports_dict.values():
            port.signal._clear()

        if level > 0:
            self.architecture._clean_signals(level)


class vhd_architecture:
    def __init__(self, sigs_list, sigs_dict, const_dict,
                 process_list=[], components={}, entity=None):
        self.arch = ''
        self.sigs_list = sigs_list
        self.sigs_dict = sigs_dict
        self.const_dict = const_dict
        self.const_wires = []
        self.process_list = process_list
        self.components = components
        self.entity = entity
        self.signal_conversions = []
        self.timescale = None
        self.init_signals = False

    def _clean_signal_names(self):
        for signal in self.sigs_dict.values():
            if isinstance(signal, _MemInfo):
                for signal in signal.mem:
                    signal._name = None
            else:
                signal.signal._name = None

    def _read_base(self):
        for s in self.sigs_dict.values():
            s._read_base()

    def _update(self):
        sorted_list = list(self.sigs_dict.values())
        sorted_list.sort(key=lambda x: not isinstance(x.signal, _MemInfo))
        for signal in sorted_list:
            signal._update()

        for const in self.const_dict.values():
            const._update()

        for name in self.components:
            component = self.components[name]
            component._update()

    def _generators(self):
        return [process.generator for process in self.process_list]

    def _clean_signals(self, level):
        for signal in self.sigs_dict.values():
            signal.signal._clear()

        for name in self.components:
            component = self.components[name]
            component._clean_signals(level)


class vhd_process:
    def __init__(self, vars_list, vars_dict,
                 generator=None, entity=None, architecture=None):
        self.vars_list = vars_list
        self.vars_dict = vars_dict
        self.generator = generator
        self.entity = entity
        self.architecture = architecture

    def _clean(self):
        if hasattr(self.generator, 'sigregs'):
            for signal in self.generator.sigregs:
                signal._name = None
                signal._driven = None
                signal._read = False
                if signal._inList is not None:
                    signal._inList._driven = None
                    signal._inList._read = False

        if hasattr(self.generator, 'symdict'):
            symdict = self.generator.symdict
            const_dict = self.architecture.const_dict
            for key in const_dict.keys():
                if key in symdict:
                    const_dict[key].used = True


class vhd_component:
    def __init__(self, name, entity, parent=None, architecture=None):
        self.name = name
        self.parent = parent
        self.entity = entity
        self.architecture = architecture
        self.ports_signals_dict = {}

    @property
    def ports_list(self):
        return self.entity.ports_list

    @property
    def ports_dict(self):
        return self.entity.ports_dict

    def _update(self):
        if self.entity.name != self.name:
            self.name = self.entity.name
        for p in self.entity.ports_dict.values():
            # change name to convert to std_logic, or
            # make sure signal name is equal to its port name
            s = p.signal

            if p.direction == "in":
                s._read = True
                s._used = True
            elif p.direction == "out":
                s._driven = 'wire'
                s._used = True
            elif p.direction == "inout":
                s._driven = 'wire'
                s._read = True
                s._used = True

            if hasattr(s, '_inList') and s._inList:
                if s._read:
                    s._inList._read = s._read
                if s._driven:
                    s._inList._driven = s._driven
                if s._used:
                    s._inList._used = s._used
                for ds in s._inList.mem:
                    if s._read:
                        ds._read = s._read
                    if s._driven:
                        ds._driven = s._driven
                    if s._used:
                        ds._used = s._used

    def _get_signals(self):
        self._update()
        sigs_dict = dict([(name, self.entity.ports_dict[name].signal)
                          for name in self.entity.ports_list])
        sigs_list = self.entity.ports_list

        return sigs_list, sigs_dict

    def _clean_signals(self, level):
        self.entity._clean_signals(level - 1)


def _makeDoc(doc, indent=''):
    if doc is None:
        return ''
    doc = inspect.cleandoc(doc)
    pre = '\n' + indent + '-- '
    doc = '-- ' + doc
    doc = doc.replace('\n', pre)
    return doc


class _ToVHDLConvertor:
    Port = namedtuple('Port', ['name', 'portname', 'direction', 'convert',
                               'signal'])

    __slots__ = ("name",
                 "directory",
                 "component_declarations",
                 "header",
                 "no_myhdl_header",
                 "no_myhdl_package",
                 "library",
                 "use_clauses",
                 "architecture",
                 "numeric_ports",
                 "use_fixed_point",
                 "std_logic_ports",
                 "version",
                 "init_signals",
                 "one_file",
                 "vhdl_files",
                 "instance_entity",
                 "verbose_vhdl",
                 "use_generics",
                 "_timescale",
                 )

    def __init__(self):
        self.name = None
        self.directory = None
        self.component_declarations = None
        self.header = ''
        self.no_myhdl_header = False
        self.no_myhdl_package = False
        self.library = "work"
        self.use_clauses = None
        self.use_fixed_point = False
        self.architecture = "MyHDL"
        self.std_logic_ports = False
        self.version = 2008
        self.init_signals = True
        self.one_file = True
        self.vhdl_files = []
        self.instance_entity = {}
        self.verbose_vhdl = True
        # Write the constants and ROMs of the sub-entities as generics, so
        # calls of the same function with different values share one entity.
        self.use_generics = False
        self._timescale = "1 ns"

    def __call__(self, func, *args, **kwargs):
        mark = OpenPort._mark
        OpenPort._mark = False
        try:
            return self._convert(func, *args, **kwargs)
        finally:
            OpenPort._mark = mark

    def _convert(self, func, *args, **kwargs):
        global _converting
        if _converting:
            return func(*args, **kwargs)  # skip
        else:
            # clean start
            sys.setprofile(None)
        if _simulator._tracing:
            raise ToVHDLError("Cannot use toVHDL while tracing signals")
        if not isinstance(func, _Block):
            if not callable(func):
                raise ToVHDLError(_error.FirstArgType, "got %s" % type(func))

        _converting = 1
        if self.name is None:
            name = func.__name__
            if isinstance(func, _Block):
                name = func.func.__name__
        else:
            name = str(self.name)

        # 93 and "93" both ask for VHDL-93
        version = str(self.version)

        one_file = bool(self.one_file)
        if 'oneFile' in kwargs:
            one_file = bool(kwargs.pop('oneFile'))

        if self.directory is None:
            directory = ''
            if one_file is False:
                directory = os.path.join(directory, name + "_dir")
                try:
                    os.mkdir(directory)
                except OSError as ose:
                    _converting = 0
                    raise ose
        else:
            directory = self.directory

        compDecls = self.component_declarations
        useClauses = self.use_clauses

        pname = "pck_%s_myhdl_%s.vhd" % (name, _shortversion)
        ppath = os.path.join(directory, pname)
        pfile = None
        #        # write MyHDL package always during development, as it may change
        #        pfile = None
        #        if not os.path.isfile(ppath):
        #            pfile = open(ppath, 'w')
        if not self.no_myhdl_package:
            pfile = open(ppath, 'w')

        if isinstance(func, _Block):
            try:
                h = _HierExtr(name, func)
            finally:
                _converting = 0
        else:
            warnings.warn(
                "\n    toVHDL(): Deprecated usage: See http://dev.myhdl.org/meps/mep-114.html",
                stacklevel=2,
                category=DeprecationWarning,
            )
            try:
                h = _HierExtr(name, func, *args, **kwargs)
            finally:
                _converting = 0

        hier = h.hierarchy[:]
        hier.reverse()

        # blocks that stand for existing entities (vhdl_instance): read
        # their VHDL headers before the ports are inferred
        from ._vhdl_instance import InstanceInfo
        external_infos = {}
        for inst in h.hierarchy:
            ext = _vhdlInstance(inst)
            if ext is not None:
                info = InstanceInfo(ext)
                info.mark_driven()
                external_infos[id(inst)] = info

        stdLogicPorts = self.std_logic_ports

        genHier = _GenerateHierarchy(self.use_generics)
        hierarchy = genHier(h, stdLogicPorts)

        lib = self.library
        arch = self.architecture

        for entity, _ in hierarchy.entities_list:
            entity.init_signals = self.init_signals
            entity.architecture.name = arch
            entity.architecture.timescale = self._timescale
            entity.architecture.verbose_vhdl = self.verbose_vhdl
            entity.architecture.init_signals = self.init_signals

        entities_files = []
        cpname = "pck_" + name

        fixed_point = hierarchy.sfixed

        sigs_list = []

        # Entities are merged by their generated text: two calls that give the
        # same VHDL share one entity, whatever their parameters were. The name
        # is chosen after the text is known (the text uses _ENTITY_NAME).
        text_names = dict()
        used_names = set()
        # a generated entity name is declared as a component in its
        # parent: it must not take a declared name nor hide a function
        declared_names = {n.upper() for n in _library_names}
        for entity, _ in hierarchy.entities_list:
            declared_names |= _declaredNames(entity)
        self.instance_entity.clear()
        # names set with vhdl_entity_name: generated names avoid them
        custom_names = {_customEntityName(p_entity).upper()
                        for _, p_entity in hierarchy.entities_list
                        if _customEntityName(p_entity)}
        # the root of the external names of Signal.force/release
        # (toVHDL.name names the files; the top entity keeps its own name)
        _forceRoot[:] = [
            (_customEntityName(p_entity) or
             _EntitySignature.fromEntityFrame(entity, p_entity.frame).name,
             entity)
            for entity, p_entity in hierarchy.entities_list
            if entity.level == 1][:1]

        for entity, p_entity in hierarchy.entities_list:
            sfile = StringIO()
            _genUniqueSuffix.reset()
            use_widths(p_entity)

            if len(entity.ports_list) == 0 and entity.level > 1:
                raise ToVHDLWarning("Entity without ports: %s" %
                                    entity.name)
            # Update the different elements to make every component behave
            # like a top function
            entity._update()

            external = external_infos.get(id(p_entity))
            entity.external = external
            if external is not None:
                # an existing entity: no unit to write; the parent
                # instantiates it directly (entity lib.name(arch))
                if entity.level == 1:
                    raise ToVHDLError(
                        _error.NotSupported,
                        "vhdl_instance on the top block %s: it stands for "
                        "an existing entity, there is nothing to convert"
                        % external.ext.funcname)
                external.bind(entity)
                entity.vhdl_name = external.entity
                entity.architecture.name = external.architecture
                self.instance_entity[entity.name] = entity.vhdl_name
                entity._clean_signals()
                continue

            doc = _makeDoc(inspect.getdoc(entity.instance.func))

            self._convert_filter(entity)

            gfile = StringIO()

            _writeModuleHeader(sfile, cpname, lib, useClauses,
                               version=version, fixed_point=fixed_point)

            # Write to a memory buffer to ensure the constants are properly
            # managed
            _convertGens(entity.architecture, gfile)
            # after the processes, whose errors come first
            for port_name in entity.ports_dict:
                if not check_correct_identifier(port_name):
                    raise ToVHDLError(_error.ReservedWord,
                                      "port %s.%s" % (entity.name, port_name))
            signature = _EntitySignature.fromEntityFrame(entity, p_entity.frame)
            entity.signature = signature
            entity.generics = _entityGenerics(
                entity, self.use_generics, p_entity,
                hierarchy.width_generics.get(id(p_entity), {}))
            entity.open_ports = self.use_generics and entity.level > 1

            _writeEntityHeader(sfile, entity, doc, _ENTITY_NAME)
            _writeFuncDecls(sfile)
            _writeCompDecls(sfile, entity, lib)
            _writeUserCompDecls(sfile, compDecls)
            _writeSigDecls(sfile, entity.architecture)
            for dummy, tipe in _openOutputSignals(entity):
                sfile.write(f"    signal {dummy}: {tipe};\n")
            # Write the constans declarations.
            _writeConstants(sfile, entity.architecture, entity.generics)

            # Writting the processes
            sfile.write(gfile.getvalue())
            gfile.close()

            _writeSignalConversions(sfile, entity.architecture)

            _writeCompUnits(sfile, entity)

            _writeModuleFooter(sfile, arch)

            sfile.write("\n")

            text = resolve_port_tokens(
                sfile.getvalue(),
                port_token_names(entity.ports_dict.values()))
            custom_name = _customEntityName(p_entity)
            key = (custom_name or signature.name, text)
            if key in text_names:
                entity.vhdl_name = text_names[key]
                self.instance_entity[entity.name] = entity.vhdl_name
                continue

            if custom_name:
                # equal blocks with the same name were merged above
                if custom_name.upper() in used_names:
                    raise ToVHDLError(_error.DuplicatedEntity, custom_name)
                entity_name = custom_name
            else:
                entity_name = signature.name
                suffix = 0
                while (entity_name.upper() in used_names or
                       entity_name.upper() in custom_names or
                       (entity.level > 1 and
                        entity_name.upper() in declared_names)):
                    suffix += 1
                    entity_name = "%s_%d" % (signature.name, suffix)
            used_names.add(entity_name.upper())
            text_names[key] = entity_name
            entity.vhdl_name = entity_name

            entities_files.append((entity_name,
                                   text.replace(_ENTITY_NAME, entity_name)))
            self.instance_entity[entity.name] = entity_name
            sfile.close()
            # clean-up properly #
            entity._clean_signals()

        complete_files = []

        sfile = StringIO()
        _writeCustomPackage(sfile, cpname, hierarchy, fixed_point)
        complete_files.append((cpname, sfile.getvalue()))
        sfile.close()

        complete_files.extend(entities_files)

        self.vhdl_files[:] = []

        if pfile:
            self.vhdl_files.append(ppath)

            _writeFileHeader(pfile, ppath)
            print(_package(version, fixed_point), file=pfile)
            pfile.close()

        if one_file:
            vpath = os.path.join(directory, "%s.vhd" % name)
            self.vhdl_files.append(vpath)
            with open(vpath, 'w') as vfile:
                _writeFileHeader(vfile, vpath)
                for file_name, contents in complete_files:
                    print(contents, file=vfile)
        else:
            for file_name, contents in complete_files:
                vpath = os.path.join(directory, f"{file_name}.vhd")
                self.vhdl_files.append(vpath)
                with open(vpath, 'w') as vfile:
                    _writeFileHeader(vfile, vpath)
                    print(contents, file=vfile)

        # clean up, as toVerilog does: a later conversion, VHDL or
        # Verilog, must not see this one's names or one-shot attributes
        mems = [m for inst in h.hierarchy for m in inst.memdict.values()]
        self._cleanup(sigs_list, mems)

        if isinstance(func, _Block):
            return func
        else:
            return h.top

    @property
    def timescale(self):
        return self._timescale

    @timescale.setter
    def timescale(self, value: str):
        if type(value) is not str:
            raise ToVHDLError("VHDL timescale must be a string")
        values = str.split(value, ' ')
        if len(values) != 2:
            raise ToVHDLError("VHDL timescale must have a number and a unit separated by a space")
        number_str, unit = values

        try:
            number = int(number_str)
        except ValueError:
            raise ToVHDLError("VHDL timescale number must be an integer")

        if unit not in ['fs', 'ps', 'ns', 'us', 'ms', 'sec', 'min', 'hr']:
            raise ToVHDLError("VHDL timescale unit must be one of 'fs', 'ps', 'ns', 'us', 'ms', 'sec', 'min', 'hr'")

        self._timescale = value

    def _reviseMems(self, full_mems, memlist):
        for m in memlist:
            if m.type is None:
                m.type = "t_array_%s%s" % (m.name, _genUniqueSuffix.next())

        full_mems.extend(memlist)

    def _cleanup(self, siglist, memlist=()):
        # clean up signal and memory names
        for sig in siglist:
            sig._clear()
        for mem in memlist:
            mem.name = None
            for s in mem.mem:
                s._clear()

        # clean up attributes
        self.name = None
        self.component_declarations = None
        self.header = ''
        self.no_myhdl_header = False
        self.no_myhdl_package = False
        self.architecture = "MyHDL"
        self.std_logic_ports = False

    def _convert_filter(self, entity):
        # intended to be a entry point for other uses:
        #  code checking, optimizations, etc
        pass


toVHDL = _ToVHDLConvertor()

myhdl_header = """\
-- File: $filename
-- Generated by MyHDL-numeric $version
-- Date: $date
"""


def _writeFileHeader(f, fn):
    variables = dict(filename=fn,
                     version=__version__,
                     date=datetime.today().ctime()
                     )
    if toVHDL.header:
        print(string.Template(toVHDL.header).substitute(variables), file=f)
    if not toVHDL.no_myhdl_header:
        print(string.Template(myhdl_header).substitute(variables), file=f)
    print(file=f)


def _writeCustomPackage(f, name, hierarchy, fixed_point=False):
    print("library IEEE;", file=f)
    print("use IEEE.std_logic_1164.all;", file=f)
    print("use IEEE.numeric_std.all;", file=f)
    if fixed_point:
        print("use IEEE.fixed_float_types.all;", file=f)
        print("use IEEE.fixed_pkg.all;", file=f)
        print("use IEEE.math_real.all;", file=f)
    print(file=f)
    print("package %s is" % name, file=f)
    print(file=f)

    enum_list = []
    if hierarchy.enum_types:
        enum_names = set()
        enum_sortedList = list(hierarchy.enum_types.values())
        enum_sortedList.sort(key=lambda x: x._name.join(x._type._names))

        # the VHDL synthesis attribute must be declared before it is used
        if any(t._type._encoding is not None for t in enum_sortedList):
            print("attribute enum_encoding: string;", file=f)
            print(file=f)

        for t in enum_sortedList:
            if t.toStr(False) not in enum_names:
                enum_names.add(t.toStr(False))
                enum_list.append(t)
                print("%s" % t.toStr(True), file=f)
                print(file=f)
                print(f"function tern_op(cond: in boolean; "
                      f"if_true: in {t.toStr(False)}; "
                      f"if_false: in {t.toStr(False)}) "
                      f"return {t.toStr(False)};", file=f)
                print(file=f)

    array_types = set()
    if hierarchy.mem_types:
        sortedList = list(hierarchy.mem_types.values())
        sortedList.sort(key=lambda x: x.toStr(False))
        for t in sortedList:
            if t.toStr(True) in array_types:
                continue
            print(file=f)
            print("%s;" % t.toStr(True), file=f)
            array_types.add(t.toStr(True))
    if hierarchy.rom_types:
        sortedList = list(hierarchy.rom_types.values())
        sortedList.sort(key=lambda x: x.toStr(False))
        for t in sortedList:
            if t.toStr(True) in array_types:
                continue
            print(file=f)
            print("%s;" % t.toStr(True), file=f)
            array_types.add(t.toStr(True))
    print(file=f)
    print("end %s;" % name, file=f)
    print(file=f)
    if enum_list:
        print(f"package body {name} is", file=f)
        print(file=f)
        for t in enum_list:
            print(
                f"""function tern_op(cond: in boolean; if_true: in {t.toStr(False)}; if_false: in {t.toStr(False)}) 
                return {t.toStr(False)} is
begin
    if cond then
        return if_true;
    else
        return if_false;
    end if;
end function tern_op;""", file=f)
            print(file=f)
        print(f"end {name};", file=f)


def _writeModuleHeader(f, pckName, lib, useClauses, version="93",
                       fixed_point=False):
    print("library IEEE;", file=f)
    print("use IEEE.std_logic_1164.all;", file=f)
    print("use IEEE.numeric_std.all;", file=f)
    if version == "93":
        print("use IEEE.standard_additions.all;", file=f)
        print("use IEEE.numeric_std_additions.all;", file=f)
    if fixed_point:
        print("use IEEE.fixed_float_types.all;", file=f)
        print("use IEEE.fixed_pkg.all;", file=f)
        print("use IEEE.math_real.all;", file=f)
    if version != "93":
        print("use std.env.all;", file=f)
    print("use std.textio.all;", file=f)
    print(file=f)
    if lib != "work":
        print("library %s;" % lib, file=f)
    if useClauses is not None:
        f.write(useClauses)
        f.write("\n")
    else:
        print("use %s.pck_myhdl_%s.all;" % (lib, _shortversion), file=f)
    print(file=f)
    print("use %s.%s.all;" % (lib, pckName), file=f)
    print(file=f)


def _writeEntityHeader(f, entity, doc, entity_name):
    print(f"entity {entity_name} is", file=f)
    _writeGenerics(f, entity.generics, "    ")
    if entity.ports_list:
        f.write("    port (")
        c = ''
        portnames = set(entity.ports_list)
        if len(portnames) != len(entity.ports_list):
            raise ToVHDLError(f"Duplicate port names in entity {entity.name}")
        for portname in entity.ports_list:
            p = entity.ports_dict[portname]
            p.init_signals = entity.init_signals
            f.write("%s" % c)
            c = ';'
            _writePort(f, p, entity=True, open_port=entity.open_ports)
        f.write("\n    );\n")
    print(f"end entity {entity_name};", file=f)
    print(doc, file=f)
    print(file=f)
    print(f"architecture {entity.architecture.name} of {entity_name} is", file=f)
    print(file=f)


def _openConverted(port):
    """Whether a converted (_num) port of a sub-entity with generics has its
    length as a generic: std_logic_vector(<NAME>_LENGTH - 1 downto 0).

    Only a port whose width inside the entity is symbolic (its _num port's
    'length); sfixed ports, slices with a range of their own and lists with
    elements of different widths keep their fixed range. The formal stays
    constrained, as the type conversions of the port map require.
    """
    if not port.convert or _keepsRange(port.signal):
        return False
    vhd_type = port.vhd_type
    if isinstance(vhd_type, vhd_array):
        return vhd_type.open_element and \
            not isinstance(vhd_type.type, vhd_sfixed)
    return isinstance(vhd_type, vhd_vector) and \
        not isinstance(vhd_type, vhd_sfixed) and \
        bool(names_of(vhd_type.size))


def _lengthGeneric(port):
    """The name of the length generic of a converted port (_openConverted)."""
    return port.name.upper() + "_LENGTH"


def _convertedArray(vhd_type, open_port=False):
    """The std_logic_vector array type of a converted (_num) list port.

    An open-element list keeps an open element on an unconstrained port."""
    return vhd_array(vhd_type.high + 1, vhd_vector(len(vhd_type.type)),
                     open_list=open_port and vhd_type.open_element)


def _writePort(f, port, entity=True, open_port=False):
    # change name to convert to std_logic, or
    # make sure signal name is equal to its port name
    if isinstance(port.vhd_type, (vhd_array, vhd_enum)):
        port_type = port.vhd_type.toStr(False)
        # A port of an entity whose ports keep their ranges (the top one)
        # gives the element range of an open-element array.
        if isinstance(port.vhd_type, vhd_array) and \
                port.vhd_type.open_element and not open_port:
            port_type = port.vhd_type.subtype()
    else:
        port_type = port.vhd_type.toStr(True)
    # A converted (_num) port of a sub-entity with generics is an
    # unconstrained std_logic_vector, or an open-element array of them.
    open_convert = open_port and _openConverted(port)
    # An unconstrained port (sub-entity with generics) has no default value:
    # VHDL cannot give one without the index range.
    open_port = open_port and not port.convert and \
        isinstance(port.vhd_type, (vhd_vector, vhd_sfixed))
    # An unconstrained port takes the range of its actual: a slice sig(h, l)
    # with l != 0 would not index from 0, so its port keeps its range.
    if open_port and _keepsRange(port.signal):
        open_port = False
    if open_port:
        port_type = port.vhd_type.toStr(False)

    if port.convert:
        if isinstance(port.vhd_type, (vhd_array, vhd_enum)):
            for sl in port.signal.elObj._slicesigs:
                sl._setName('VHDL')
            if isinstance(port.vhd_type.type, (vhd_vector, vhd_unsigned, vhd_signed, vhd_sfixed)):
                port_type = _convertedArray(port.vhd_type, open_convert).toStr(False)
                if open_convert:
                    port_type += "(open)(%s - 1 downto 0)" % \
                        _lengthGeneric(port)
            else:
                port_type = "std_logic_vector"
        else:
            for sl in port.signal._slicesigs:
                sl._setName('VHDL')
            if open_convert:
                port_type = "std_logic_vector(%s - 1 downto 0)" % \
                    _lengthGeneric(port)
            else:
                port_type = "std_logic_vector(%d downto 0)" % (len(port.vhd_type) - 1)
        if open_convert:
            open_port = True

    if port.direction == "in" or port.internal is None or (not port.init_signals) or isinstance(port.vhd_type,
                                                                                                vhd_array) or open_port:
        f.write("\n        %s: %s %s" % (port.name,
                                         port.direction,
                                         port_type))
    else:
        f.write("\n        %s: %s %s := %s" % (port.name,
                                               port.direction,
                                               port_type,
                                               port.vhd_type.literal(port.internal, False)))

    if port.convert and entity:
        port_conversions = port.entity.architecture.signal_conversions
        if port.direction in ("inout", "out"):
            if isinstance(port.vhd_type, vhd_array):
                if isinstance(port.vhd_type.type, vhd_sfixed):
                    for idx in range(port.vhd_type.high + 1):
                        port_conversions.append(vhd_assign(f"{port.name:s}({idx:d})",
                                                           f"to_slv({port.convert}({idx}))"))
                else:
                    for idx in range(port.vhd_type.high + 1):
                        port_conversions.append(vhd_assign(f"{port.name:s}({idx:d})",
                                                           f"std_logic_vector({port.convert}({idx}))"))
            else:
                if isinstance(port.vhd_type, vhd_sfixed):
                    port_conversions.append(vhd_assign(port.name,
                                                       f"to_slv({port.convert})"))
                else:
                    port_conversions.append(vhd_assign(port.name,
                                                       f"std_logic_vector({port.convert})"))
            port.signal._read = True
        else:
            if isinstance(port.vhd_type, vhd_array):
                if isinstance(port.vhd_type.type, vhd_sfixed):
                    for idx in range(port.vhd_type.high + 1):
                        port_conversions.append(vhd_assign(f"{port.convert}({idx})",
                                                           f"to_sfixed({port.name}({idx}), "
                                                           f"{port.vhd_type.type.size[0]}, "
                                                           f"{port.vhd_type.type.size[1]})"))
                else:
                    for idx in range(port.vhd_type.high + 1):
                        port_conversions.append(vhd_assign(f"{port.convert}({idx})",
                                                           f"{port.vhd_type.type.toStr(False)}({port.name}({idx}))"))
            else:
                if isinstance(port.vhd_type, vhd_sfixed):
                    port_conversions.append(vhd_assign(port.convert,
                                                       f"to_sfixed({port.name}, {port.vhd_type.size[0]}, "
                                                       f"{port.vhd_type.size[1]})"))
                else:
                    port_conversions.append(vhd_assign(port.convert,
                                                       f"{port.vhd_type.toStr(False)}({port.name})"))
            port.signal._driven = "reg"


def _writeFuncDecls(f):
    return
    # print >> f, package


_ENTITY_NAME = "MYHDL_ENTITY_NAME_PLACEHOLDER"


def _entityGenerics(entity, use_generics, p_entity=None, width_names=None):
    """The constants and width arguments of entity written as generics.

    Only sub-entities have generics (the top level has no instance to give
    their values), and only when use_generics is set. width_names maps the
    block's integer arguments to their generic names; those used by the
    registered widths of p_entity are generics, and a constant of the same
    name is written once, as the width generic.
    """
    if not use_generics or entity.level <= 1:
        return []
    generics = []
    if p_entity is not None and width_names:
        used = names_of(owner_widths(p_entity))
        values = inspect.getargvalues(p_entity.frame).locals
        for component in entity.architecture.components.values():
            used |= names_of(list(
                _componentGenericValues(entity, component).values()))
        for arg, name in width_names.items():
            if name in used:
                generics.append(_WidthGeneric(name, int(values[arg]), arg))
    # the lengths of the converted (_num) ports
    for port in entity.ports_dict.values():
        if _openConverted(port):
            vhd_type = port.vhd_type
            if isinstance(vhd_type, vhd_array):
                vhd_type = vhd_type.type
            generics.append(_WidthGeneric(_lengthGeneric(port),
                                          int(len(vhd_type))))
    names = {g.name for g in generics}
    generics += [c for c in _usedConstants(entity.architecture)
                 if c.name not in names]
    generics.sort(key=lambda x: x.name)
    return generics


def _componentGenericValues(entity, component):
    """The values of the width generics of a component instance of entity.

    A value is an expression of entity's generics (WIDTH + 1) when the call
    in entity's body that created the instance gives it as one, else the
    number.
    """
    child = component.entity
    values = {g.name: g.value for g in child.generics
              if isinstance(g, _WidthGeneric)}
    calls = get_calls(entity.instance)
    if not values or not calls:
        return values
    frame_values = inspect.getargvalues(child.instance.frame).locals
    bound = match_call(calls, child.instance.func, frame_values)
    if bound is None:
        return values
    for g in child.generics:
        if isinstance(g, _WidthGeneric) and \
                isinstance(bound.get(g.arg), _Width):
            values[g.name] = bound[g.arg]
    return values


def _usedConstants(architecture):
    """The constants the architecture declares, sorted by name.

    A tuple bound to several names (e.g. a module ROM passed as an argument)
    has one _RomInfo, which the generated code uses by its current name, so
    the other names are not declared.
    """
    consts = [c for c in architecture.const_dict.values()
              if c.used and c.name != '_' and
              not (isinstance(c.value, _RomInfo) and c.value.name != c.name)]
    consts.sort(key=lambda x: x.name)
    return consts


def _constantType(c):
    if isinstance(c, _WidthGeneric):
        return "integer"
    if isinstance(c.value, _RomInfo):
        return c.vhd_type.toStr(False)
    if isinstance(c.vhd_type, vhd_vector):
        return c.vhd_type.toStr(True)
    return c.vhd_type.toStr(False)


def _constantValue(c, column, architecture):
    """VHDL literal of constant c; a ROM aggregate is aligned at column."""
    if isinstance(c, _WidthGeneric):
        return str(c.value)
    if not isinstance(c.value, _RomInfo):
        return c.vhd_type.literal(c.value.value)
    items = []
    for idx, v in enumerate(c.value.mem):
        try:
            s = c.vhd_type.type.literal(v)
        except ToVHDLError as e:
            raise ToVHDLError(f"Invalid constant value: {v} in entity "
                              f"{architecture.entity.name}") from e
        items.append("%s => %s" % (idx, s))
    sep = ',\n' + ' ' * (column + 1)
    return "(" + sep.join(items) + '\n' + ' ' * (column + 1) + ")"


def _writeGenerics(f, generics, indent):
    """Write the generic clause (no default values: every instance maps them)."""
    if not generics:
        return
    f.write(indent + "generic (")
    c = ''
    for g in generics:
        if not check_correct_identifier(g.name):
            raise ToVHDLError(f"Invalid generic identifier: {g.name}")
        f.write("%s\n%s    %s: %s" % (c, indent, g.name, _constantType(g)))
        c = ';'
    f.write("\n%s);\n" % indent)


def _writeConstants(f, architecture, generics=()):
    f.write("\n")
    indent_length = 4
    indent = " " * indent_length
    generic_names = {g.name for g in generics}

    for c in _usedConstants(architecture):
        n = c.name
        if n in generic_names:
            continue
        str_const = indent + "constant %s: %s := " % (n, _constantType(c))
        f.write(str_const)
        f.write(_constantValue(c, len(str_const), architecture))
        f.write(";\n")
        if not check_correct_identifier(n):
            raise ToVHDLError(f"Invalid constant identifier: {n} in entity {architecture.entity.name}")
    f.write("\n")


def _openPortsOfComponents(architecture):
    """ids of the OpenPort signals connected to a component port: the port
    map writes 'open' for them, so they get no declaration. An OpenPort
    driven by this architecture's own code (a flattened block) is declared."""
    ids = set()
    for component in architecture.components.values():
        for port in component.entity.ports_dict.values():
            if isinstance(port.signal, OpenPort):
                ids.add(id(port.signal))
    return ids


def _writeSigDecls(f, architecture):
    sorted_list = list(architecture.sigs_dict.values())
    sorted_list.sort(key=lambda s: s.name)
    open_ports = _openPortsOfComponents(architecture)
    for signal in sorted_list:
        if not signal.used or id(signal.signal) in open_ports:
            continue

        if not check_correct_identifier(signal.name):
            raise ToVHDLError(f"Invalid signal identifier {signal.name} in entity {architecture.entity.name}")

        if isinstance(signal.vhd_type, vhd_array):
            print(f"    signal {signal.name}: {signal.vhd_type.subtype()};",
                  file=f)
        elif signal.internal is not None and architecture.init_signals:
            if isinstance(signal.vhd_type, vhd_enum):
                print(
                    f"    signal {signal.name}: {signal.vhd_type.toStr(False)} := "
                    f"{signal.vhd_type.literal(signal.internal)};",
                    file=f)
            else:
                print(
                    f"    signal {signal.name}: {signal.vhd_type.toStr(True)} := "
                    f"{signal.vhd_type.literal(signal.internal)};",
                    file=f)
        else:
            if isinstance(signal.vhd_type, vhd_enum):
                print(
                    f"    signal {signal.name}: {signal.vhd_type.toStr(False)};",
                    file=f)
            else:
                print(
                    f"    signal {signal.name}: {signal.vhd_type.toStr(True)};",
                    file=f)

        if signal.signal_conversion:
            architecture.signal_conversions.extend(signal.signal_conversion)
    print(file=f)


def _writeCompDecls(f, entity, lib):
    components = entity.architecture.components
    components_entity_names = set()
    for name in components:
        component = components[name]
        if getattr(component.entity, 'external', None) is not None:
            continue            # instantiated directly as an entity
        entity_name = component.entity.vhdl_name
        if entity_name in components_entity_names:
            continue
        f.write(f"    component {entity_name}")
        if component.entity.generics:
            f.write("\n")
            _writeGenerics(f, component.entity.generics, "        ")
            f.write("       ")
        f.write(" port (")
        c = ''
        for port_name in component.entity.ports_list:
            p = component.entity.ports_dict[port_name]
            p.init_signals = entity.init_signals
            f.write(f"{c}")
            c = ';'
            _writePort(f, p, False, open_port=component.entity.open_ports)
        f.write("\n        );\n")
        f.write("    end component;\n\n")
        f.write(f"    for all : {entity_name}\n"
                f"        use entity {lib}.{entity_name}({component.entity.architecture.name});\n\n")
        components_entity_names.add(entity_name)


def _checkPort(port):
    if isinstance(port.signal, _Signal):
        name = port.signal._name
    else:
        name = port.signal.name
    read = port.signal._read
    mem = getattr(port.signal, '_inList', False)
    if mem:
        if mem._read:
            read = mem._read
    if port.direction == "out":
        if not read:
            name = "open"
    elif port.direction == "in":
        if (not name) and (not port.signal._driven):
            const_data = port.vhd_type.literal(port.internal)
            name = "%s" % const_data[1]
    return port.name, name


def _writeSignalConversions(f, architecture):
    if architecture.signal_conversions:
        print("    -- Begin signal conversions", file=f)
        print(file=f)
        for assign in architecture.signal_conversions:
            print("    %s" % assign.toStr(), file=f)
        print("    -- End signal conversions", file=f)
        print(file=f)


def _openOutputSignals(entity):
    """Signals for the unconnected outputs of unconstrained component ports.

    VHDL needs an actual for an unconstrained port, so such an output is
    connected to a signal of its width instead of 'open'. Returns
    (name, type) of the signals to declare, and maps the ports to them.
    """
    result = []
    for unit_name, component in entity.architecture.components.items():
        child = component.entity
        if not child.open_ports:
            continue
        for port_name in child.ports_list:
            port = child.ports_dict[port_name]
            if port.convert or \
                    not isinstance(port.vhd_type, (vhd_vector, vhd_sfixed)) or \
                    component.ports_signals_dict.get(port_name) != "open":
                continue
            dummy = make_correct_identifier(
                "open_%s_%s" % (unit_name, port.name), 'sig')
            component.ports_signals_dict[port_name] = dummy
            result.append((dummy, port.vhd_type.toStr(True)))
    return result


def _declaredNames(entity):
    """ The names an architecture declares, upper-cased (VHDL ignores
    case): its ports, signals and constants. A label or an entity name
    the convertor makes must not take one. """
    arch = entity.architecture
    names = set(entity.ports_dict) | set(arch.sigs_dict) | \
        set(arch.const_dict)
    return {n.upper() for n in names}


def _unitLabel(unit_name, component, used):
    """ The label of a unit: U_<name>, or the vhdl_instance label of an
    existing entity (with a suffix when the parent has it twice). """
    external = getattr(component.entity, 'external', None)
    base = external.label if external is not None else f"U_{unit_name}"
    label, n = base, 0
    while label.upper() in used:
        n += 1
        label = f"{base}_{n}"
    used.add(label.upper())
    return label


def _writeExternalUnit(f, label, component):
    """ An instance of an existing entity (vhdl_instance), by direct
    entity instantiation, with the generic map and the type conversions
    that its VHDL header asks for. """
    info = component.entity.external
    f.write(f"    {label} : entity {info.library}.{info.entity}"
            f"({info.architecture})\n")
    if info.generic_map:
        f.write("        generic map (" +
                ",\n                     ".join(
                    f"{g} => {v}" for g, v in info.generic_map) +
                "\n                     )\n")
    items = []
    for port_name in component.entity.ports_list:
        port = component.entity.ports_dict[port_name]
        actual = component.ports_signals_dict[port_name]
        formal = info.formal.get(port_name, port_name)
        conv = info.conversion.get(port_name)
        if conv is not None and actual != 'open':
            vhdl_mark, mine = conv
            if port.direction == 'in':
                items.append(f"{formal} => {vhdl_mark}({actual})")
            else:
                items.append(f"{mine}({formal}) => {actual}")
        else:
            items.append(f"{formal} => {actual}")
    f.write("        port map (" + ",\n                  ".join(items) +
            "\n                  );\n\n")


def _writeCompUnits(f, entity):
    first = False
    used_labels = _declaredNames(entity) | \
        {p.generator.name.upper()
         for p in entity.architecture.process_list} | \
        {c.entity.vhdl_name.upper()
         for c in entity.architecture.components.values()
         if getattr(c.entity, 'vhdl_name', None)}
    for unit_name in entity.architecture.components:
        component = entity.architecture.components[unit_name]
        entity_name = component.entity.vhdl_name
        if len(component.entity.ports_list) > 0:
            if not first:
                first = True
                print("    -- Begin units connection", file=f)
                print(file=f)
            label = _unitLabel(unit_name, component, used_labels)
            if getattr(component.entity, 'external', None) is not None:
                _writeExternalUnit(f, label, component)
                continue
            f.write(f"    {label} : {entity_name}\n")
            if component.entity.generics:
                f.write("        generic map (")
                c = ''
                width_values = _componentGenericValues(entity, component)
                for g in component.entity.generics:
                    head = "%s => " % g.name
                    f.write(c + head)
                    if g.name in width_values:
                        f.write(vhdl(width_values[g.name]))
                    else:
                        f.write(_constantValue(g, 21 + len(head),
                                               component.entity.architecture))
                    c = ",\n                     "
                f.write("\n                     )\n")
            f.write("        port map (")
            c = ''
            for port_name in component.entity.ports_list:
                port = component.entity.ports_dict[port_name]
                convert = component.entity.ports_dict[port_name].convert
                if convert:
                    port_name = port.name
                name = component.ports_signals_dict[port_name]
                if convert and isinstance(port.vhd_type, (vhd_unsigned, vhd_signed)):
                    f.write(c)
                    if port.direction == "out":
                        if name == 'open':
                            f.write("%s => %s" % (port_name, name))
                        else:
                            f.write("%s(%s) => %s" % (port.vhd_type.toStr(False), port_name, name))
                    elif port.direction == "in":
                        f.write("%s => std_logic_vector(%s)" % (port_name, name))
                    else:
                        f.write("%s(%s) => std_logic_vector(%s)" % (port.vhd_type.toStr(False), port_name, name))
                elif convert and isinstance(port.vhd_type, (vhd_sfixed)):
                    f.write(c)
                    if port.direction == "out":
                        if name == 'open':
                            f.write("%s => %s" % (port_name, name))
                        else:
                            f.write("%s(%s) => %s" % (port.vhd_type.toStr(False), port_name, name))
                    elif port.direction == "in":
                        f.write("%s => to_slv(%s)" % (port_name, name))
                    else:
                        f.write("%s(%s) => to_slv(%s)" % (port.vhd_type.toStr(False), port_name, name))

                elif convert and isinstance(port.vhd_type, vhd_array):
                    if isinstance(port.vhd_type.type, vhd_sfixed):
                        for idx in range(port.vhd_type.high + 1):
                            f.write(c)
                            if port.direction == "out":
                                f.write(
                                    "%s(%s(%d)) => %s(%d)" % (port.vhd_type.type.toStr(False), port_name, idx, name,
                                                              idx))
                            elif port.direction == "in":
                                f.write("%s(%d) => to_slv(%s(%d))" % (port_name, idx, name, idx))
                            else:
                                f.write("%s(%s(%d)) => to_slv(%s(%d))" % (
                                    port.vhd_type.type.toStr(False), port_name, idx, name, idx))
                    else:
                        for idx in range(port.vhd_type.high + 1):
                            f.write(c)
                            if port.direction == "out":
                                f.write(
                                    "%s(%s(%d)) => %s(%d)" % (port.vhd_type.type.toStr(False), port_name, idx, name,
                                                              idx))
                            elif port.direction == "in":
                                f.write("%s(%d) => std_logic_vector(%s(%d))" % (port_name, idx, name, idx))
                            else:
                                f.write("%s(%s(%d)) => std_logic_vector(%s(%d))" % (
                                    port.vhd_type.type.toStr(False), port_name, idx, name, idx))
                else:
                    f.write(c)
                    f.write("%s => %s" % (port_name, name))
                c = ",\n                  "
            f.write("\n                  );\n")
            f.write('\n')
    if first:
        print("    -- End units connection", file=f)
        print(file=f)


def _writeUserCompDecls(f, compDecls):
    if compDecls is not None:
        print(compDecls, file=f)


def _writeModuleFooter(f, arch):
    print("end architecture %s;" % arch, file=f)


def _forceOnly(sigs_dict, gen_list, components_list):
    """Names of the signals the generators only force or release: neither
    read nor driven by them, nor connected to a component port."""
    forced = {id(s) for tree in gen_list for s in getattr(tree, 'forces', ())}
    if not forced:
        return []
    used = set()
    for tree in gen_list:
        for n in set(getattr(tree, 'inputs', ())) | \
                set(getattr(tree, 'outputs', ())):
            used.add(id(tree.symdict.get(n)))
    for c in components_list:
        for port in c.entity.ports_dict.values():
            used.add(id(port.signal))
    return [n for n, s in sigs_dict.items()
            if id(s) in forced and id(s) not in used]


# (top entity name, top vhd_entity) of the conversion being written
_forceRoot = []


def _externalName(sig):
    """The VHDL-2008 external name of a signal forced by the test bench:
    << signal .top.U_a.U_b.name : type >>, through the instance labels down
    to the entity that declares it.  An entity that has the signal as a
    port (with std_logic_ports, the internal copy of a converted port) is
    passed over: forcing there would not name the signal's own copy."""
    if not _forceRoot:
        raise ToVHDLError("force/release: no top entity")
    top_name, top = _forceRoot[0]
    found = []

    def walk(entity, path):
        is_port = any(getattr(port, 'signal', None) is sig
                      for port in entity.ports_dict.values())
        for s in entity.architecture.sigs_dict.values():
            if s.signal is sig:
                found.append((is_port, len(path), path, s.name))
        for unit_name, component in entity.architecture.components.items():
            if component.entity.ports_list:
                walk(component.entity, path + ["U_%s" % unit_name])

    walk(top, [])
    if not found:
        raise ToVHDLError("force/release: signal not declared in the "
                          "design: %s" % getattr(sig, '_name', sig))
    declared = [f for f in found if not f[0]]
    if declared:
        _, _, path, name = min(declared, key=lambda x: x[1])
    else:
        _, _, path, name = max(found, key=lambda x: x[1])
    vhd = inferVhdlObj(sig)
    return "<< signal .%s : %s >>" % (".".join([top_name] + path + [name]),
                                      vhd.toStr(True)), vhd


# Subprograms and types the converted code can call or name, from the
# libraries it uses (std.standard, std.textio, std.env, ieee.std_logic_1164,
# ieee.numeric_std, ieee.fixed_pkg) and from pck_myhdl. A process label
# with one of these names would hide it inside the architecture, as a
# generator called write hides textio's write (issue 122).
_library_names = frozenset('''
    boolean bit character integer natural positive real time string
    severity_level delay_length now
    line text input output read readline write writeline endfile
    file_open file_close hread hwrite oread owrite bread bwrite sread swrite
    justify to_string to_hstring to_ostring
    stop finish resolution_limit
    std_logic std_logic_vector std_ulogic std_ulogic_vector rising_edge
    falling_edge to_x01 is_x to_bitvector to_stdlogicvector
    unsigned signed resize to_integer to_unsigned to_signed shift_left
    shift_right rotate_left rotate_right std_match minimum maximum
    sfixed ufixed to_sfixed to_ufixed to_slv to_real scalb
    bool c_f2f c_f2s c_f2u c_i2f c_i2s c_i2u c_l2f c_l2s c_l2u c_n2u c_s2f
    c_s2r c_s2s c_s2u c_str2f c_u2f c_u2r c_u2s c_u2u ceil_log2
    finish_simulation floor my_resize slice stdl swap t_f2f t_f2s t_f2u
    t_i2f t_s2f t_u2f t_resize t_floordiv t_dstring tern_op
'''.split())


def _processLabel(name):
    """ The VHDL label of a process: a legal identifier that does not hide
    a library name (WRITE -> WRITE_PROC). """
    label = make_correct_identifier(name.upper(), 'PROC')
    if label.lower() in _library_names:
        label = label + '_PROC'
    return label


def _convertGens(architecture, vfile):
    # a label must not take a declared name
    python_names = _declaredNames(architecture.entity)
    for process in architecture.process_list:
        generator = process.generator
        # user-defined code has no generator name: its function name orders it
        name = generator.funcname if isinstance(generator, _UserVhdlCode) else generator.name
        p_name = _processLabel(name)
        vhdl_name = p_name
        while vhdl_name in python_names:
            vhdl_name = p_name + _genUniqueSuffix.next()
        python_names.add(vhdl_name)
        process.generator.name = vhdl_name

    genlist = [process.generator for process in sorted(architecture.process_list, key=lambda x: x.generator.name)]
    constdict = {const.value.orig_name: const.value
                 for const in architecture.const_dict.values()}
    for const in architecture.const_dict.values():
        const.used = False
    blockBuf = StringIO()
    funcBuf = StringIO()

    for tree in genlist:
        if isinstance(tree, _UserVhdlCode):
            blockBuf.write(str(tree))
            continue
        # an always_seq's reset registers are variables of its process,
        # not constants of the architecture
        varreg_names = {v[0] for v in getattr(tree, 'varregs', None) or ()}
        if varreg_names:
            tree.constdict = {k: v for k, v in constdict.items()
                              if k not in varreg_names}
        else:
            tree.constdict = constdict
        tree.timescale = architecture.timescale
        tree.verbose_vhdl = architecture.verbose_vhdl
        for n in tree.constdict:
            if n in tree.vardict:
                obj = tree.vardict[n]
                if not isinstance(obj, _loopInt):
                    tree.vardict.pop(n)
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
        v = Visitor(tree, blockBuf, funcBuf)
        v.visit(tree)
    lines = funcBuf.getvalue()
    for line in lines.split("\n"):
        vfile.write(f"    {line}\n")
    funcBuf.close()
    print("begin", file=vfile)
    print(file=vfile)

    lines = blockBuf.getvalue()

    if lines:
        print("    -- Begin process definitions", file=vfile)
        for line in lines.split("\n"):
            vfile.write(f"    {line}\n")
        print("    -- End process definitions", file=vfile)
        print(file=vfile)
    blockBuf.close()


opmap = {
    ast.Add: '+',
    ast.Sub: '-',
    ast.Mult: '*',
    ast.Div: '/',
    ast.Mod: 'mod',
    ast.Pow: '**',
    ast.LShift: 'shift_left',
    ast.RShift: 'shift_right',
    ast.BitOr: 'or',
    ast.BitAnd: 'and',
    ast.BitXor: 'xor',
    ast.FloorDiv: '/',
    ast.Div: '/',
    ast.Invert: 'not ',
    ast.Not: 'not ',
    ast.UAdd: '+',
    ast.USub: '-',
    ast.Eq: '=',
    ast.Gt: '>',
    ast.GtE: '>=',
    ast.Lt: '<',
    ast.LtE: '<=',
    ast.NotEq: '/=',
    ast.And: 'and',
    ast.Or: 'or',
}


class _ConvertVisitor(ast.NodeVisitor, _ConversionMixin):

    def __init__(self, tree, buf, verbose_asserts=True):
        self.constdict = tree.constdict
        self.tree = tree
        self.buf = buf
        self.returnLabel = tree.name
        self.ind = ''
        self.SigAss = False
        # self.isLhs = False
        self.labelStack = []
        self.context = None
        self.verbose_asserts = verbose_asserts

    def write(self, arg):
        self.buf.write("%s" % arg)

    def writeline(self, nr=1):
        for _ in range(nr):
            self.buf.write("\n%s" % self.ind)

    def writeDoc(self, node):
        assert hasattr(node, 'doc')
        doc = _makeDoc(node.doc, self.ind)
        self.write(doc)
        self.writeline()

    @staticmethod
    def IntRepr(obj):
        if obj >= 0:
            s = "%s" % int(obj)
        else:
            s = "(- %s)" % abs(int(obj))
        return s

    @staticmethod
    def RealRepr(obj):
        if obj >= 0:
            s = "%s" % float(obj)
        else:
            s = "(- %s)" % abs(float(obj))
        return s

    @staticmethod
    def BitRepr(item, var):
        return '"%s"' % bin(item, len(var))

    def inferCast(self, node, vhd, ori):
        if getattr(node, 'rawConcat', False) and type(ori) is vhd_unsigned \
                and isinstance(vhd, (vhd_signed, vhd_sfixed)):
            # a concat result is raw bits, typed unsigned'(...): a signed
            # target reads it as two's complement, as in simulation
            ori = vhd_vector(ori.size)
        pre, suf = "", ""
        if isinstance(vhd, vhd_nat):
            if type(ori) is vhd_vector:
                # raw bits read as unsigned, as int() does in simulation
                pre, suf = "to_integer(unsigned(", "))"
            elif not isinstance(ori, vhd_int):
                pre, suf = "to_integer(", ")"
        elif isinstance(vhd, vhd_int):
            if isinstance(ori, vhd_enum):
                pre, suf = f"{ori.toStr(False)}'pos(", ")"
            elif type(ori) is vhd_vector:
                # raw bits read as unsigned, as int() does in simulation
                pre, suf = "to_integer(unsigned(", "))"
            elif not isinstance(ori, vhd_int):
                pre, suf = "to_integer(", ")"
        elif isinstance(vhd, vhd_real):
            if isinstance(ori, vhd_int):
                pre, suf = "real(", ")"
            elif isinstance(ori, vhd_unsigned):
                pre, suf = "c_u2r(", ")"
            elif isinstance(ori, vhd_signed):
                pre, suf = "c_s2r(", ")"
            elif not isinstance(ori, vhd_real):
                pre, suf = "to_real(", ")"
        elif isinstance(vhd, vhd_unsigned):
            if isinstance(ori, vhd_unsigned):
                if _sizeDiffers(vhd.size, ori.size):
                    if vhd.trunc or ori.trunc:
                        pre, suf = "resize(", ", %s)" % vhdl(vhd.size)
                    else:
                        pre, suf = "c_u2u(", ", %s)" % vhdl(vhd.size)
            elif isinstance(ori, vhd_signed):
                # note the order of resizing and casting here (otherwise bug!)
                if vhd.size == ori.size:
                    pre, suf = "unsigned(", ")"
                else:
                    # The chain is weird, but it is to chop the upper bits,
                    # taking out the sign, which is the standard methodology
                    # in VHDL. Other option could be to use slices, but the
                    # results are equivalent, and this is more easy to read.
                    pre, suf = "c_s2u(", ", %s)" % vhdl(vhd.size)
            elif isinstance(ori, vhd_sfixed):
                if getattr(node, 'bitsOf', False):
                    # its bits (a concat argument), not its value
                    pre, suf = "unsigned(to_slv(", "))"
                elif vhd.trunc or ori.trunc:
                    pre, suf = "t_f2u(", ", %s)" % vhdl(vhd.size)
                else:
                    pre, suf = "c_f2u(", ", %s)" % vhdl(vhd.size)
            elif isinstance(ori, vhd_vector):
                if vhd.size == ori.size:
                    pre, suf = "unsigned(", ")"
                else:
                    # zero-extended or truncated, as in simulation
                    pre, suf = "resize(unsigned(", f"), {vhd.size})"
            elif isinstance(ori, vhd_std_logic):
                pre, suf = "c_l2u(", ", %s)" % vhdl(vhd.size)
            elif isinstance(ori, vhd_nat):
                pre, suf = "c_n2u(", ", %s)" % vhdl(vhd.size)
            else:
                pre, suf = "c_i2u(", ", %s)" % vhdl(vhd.size)
        elif isinstance(vhd, vhd_signed):
            if isinstance(ori, vhd_signed):
                if _sizeDiffers(ori.size, vhd.size):
                    pre, suf = "c_s2s(", ", %s)" % vhdl(vhd.size)
            elif isinstance(ori, vhd_unsigned):
                if _sizeDiffers(vhd.size, ori.size):
                    pre, suf = "c_u2s(", ", %s)" % vhdl(vhd.size)
                else:
                    pre, suf = "signed(", ")"
            elif isinstance(ori, vhd_sfixed):
                if vhd.trunc or ori.trunc:
                    pre, suf = "t_f2s(", ", %s)" % vhdl(vhd.size)
                else:
                    pre, suf = "c_f2s(", ", %s)" % vhdl(vhd.size)
            elif isinstance(ori, vhd_vector):
                if vhd.size == ori.size:
                    pre, suf = "signed(", ")"
                elif vhd.size > ori.size:
                    # two's complement, sign-extended, as in simulation
                    pre, suf = "resize(signed(", f"), {vhd.size})"
                else:
                    # truncated, as in simulation
                    pre, suf = "signed(resize(unsigned(", f"), {vhd.size}))"
            elif isinstance(ori, vhd_std_logic):
                pre, suf = "c_l2s(", ", %s)" % vhdl(vhd.size)
            else:
                pre, suf = "c_i2s(", ", %s)" % vhdl(vhd.size)
        elif isinstance(vhd, vhd_sfixed):
            if isinstance(ori, vhd_sfixed):
                if _sizeDiffers(vhd.size[0], ori.size[0]) or \
                        _sizeDiffers(vhd.size[1], ori.size[1]):
                    if vhd.trunc or ori.trunc:
                        pre, suf = "t_f2f(", ", %s, %s)" % \
                                             (vhdl(vhd.size[0]), vhdl(vhd.size[1]))
                    else:
                        pre, suf = "c_f2f(", ", %s, %s, %s, %s)" % \
                                             (vhdl(vhd.size[0]), vhdl(vhd.size[1]),
                                              vhd.overflow, vhd.rounding)
            elif isinstance(ori, vhd_unsigned):
                if vhd.trunc or ori.trunc:
                    pre, suf = "t_u2f(", ", %s, %s)" % \
                                         (vhdl(vhd.size[0]), vhdl(vhd.size[1]))
                else:
                    pre, suf = "c_u2f(", ", %s, %s, %s, %s)" % \
                                         (vhdl(vhd.size[0]), vhdl(vhd.size[1]), vhd.overflow, vhd.rounding)
            elif isinstance(ori, vhd_signed):
                if vhd.trunc or ori.trunc:
                    pre, suf = "t_s2f(", ", %s, %s)" % (vhdl(vhd.size[0]),
                                                        vhdl(vhd.size[1]))
                else:
                    pre, suf = "c_s2f(", ", %s, %s, %s, %s)" % \
                                         (vhdl(vhd.size[0]), vhdl(vhd.size[1]), vhd.overflow, vhd.rounding)
            elif isinstance(ori, vhd_vector):
                if vhd.size[0] + 1 == ori.size and vhd.size[1] == 0:
                    pre, suf = "sfixed(", ")"
                elif vhd.trunc or ori.trunc:
                    # raw bits read as two's complement, as sfixba(bits) does
                    pre, suf = "t_s2f(signed(", "), %s, %s)" % \
                                             (vhdl(vhd.size[0]), vhdl(vhd.size[1]))
                else:
                    pre, suf = "c_s2f(signed(", "), %s, %s, %s, %s)" % \
                                             (vhdl(vhd.size[0]), vhdl(vhd.size[1]),
                                              vhd.overflow, vhd.rounding)
            elif isinstance(ori, vhd_std_logic):
                pre, suf = "c_l2f(", ", %s, %s)" % (vhdl(vhd.size[0]),
                                                    vhdl(vhd.size[1]))
            elif isinstance(ori, vhd_string):
                pre, suf = "c_str2f(", ", %s, %s)" % \
                                       (vhdl(vhd.size[0]), vhdl(vhd.size[1]))
            elif isinstance(ori, vhd_real):
                # rounded as Python rounds a float (to_sfixed is not)
                pre, suf = "c_r2f(", ", %s, %s, %s, %s)" % \
                    (vhdl(vhd.size[0]), vhdl(vhd.size[1]), vhd.overflow,
                     vhd.rounding)
            else:
                if vhd.trunc or ori.trunc:
                    pre, suf = "t_i2f(", ", %s, %s)" % (vhdl(vhd.size[0]),
                                                        vhdl(vhd.size[1]))
                else:
                    pre, suf = "c_i2f(", ", %s, %s, %s, %s)" % \
                                         (vhdl(vhd.size[0]), vhdl(vhd.size[1]), vhd.overflow, vhd.rounding)
        elif isinstance(vhd, vhd_vector):
            if isinstance(ori, vhd_unsigned):
                if vhd.size > ori.size:
                    pre, suf = "std_logic_vector(resize(", ", %s))" % vhdl(vhd.size)
                elif vhd.size == ori.size:
                    pre, suf = "std_logic_vector(", ")"
                else:
                    self.raiseError(node, _error.InconsistentType, f"Vector size mismatch {vhd.size} < {ori.size}")
            elif isinstance(ori, vhd_signed):
                if vhd.size > ori.size:
                    pre, suf = "std_logic_vector(resize(", ", %s))" % vhdl(vhd.size)
                elif vhd.size == ori.size:
                    pre, suf = "std_logic_vector(", ")"
                else:
                    self.raiseError(node, _error.InconsistentType, f"Vector size mismatch {vhd.size} < {ori.size}")
            elif isinstance(ori, vhd_sfixed):
                # raw bits take the bits of an sfixba by position, as in
                # simulation: its integer bits, sign-extended or cut to
                # the width of the target; the fraction bits are dropped
                pre, suf = "std_logic_vector(t_f2s(", ", %s))" % vhdl(vhd.size)
            elif isinstance(ori, vhd_vector):
                if vhd.size != ori.size:
                    self.raiseError(node, _error.InconsistentType, f"Vector size mismatch: {vhd.size} != {ori.size}")
            elif isinstance(ori, vhd_std_logic):
                if vhd.size != 1:
                    self.raiseError(node, _error.InconsistentType, "Vector size mismatch, should be 1")
                pre, suf = "(others => ", ")"
            elif isinstance(ori, vhd_nat):
                pre, suf = "std_logic_vector(c_n2u(", ", %s))" % vhdl(vhd.size)
            elif isinstance(ori, vhd_int):
                pre, suf = "std_logic_vector(c_i2s(", ", %s))" % vhdl(vhd.size)
            elif isinstance(ori, vhd_real):
                vhdOri = node.vhdOri
                if isinstance(vhdOri, vhd_sfixed):
                    l = vhdOri.size[0] - vhdOri.size[1] + 1
                    if vhd.size != l:
                        self.raiseError(node, _error.InconsistentType, "Sizes diverge: %d != %d" % (vhd.size, l))
                    else:
                        pre, suf = "std_logic_vector(to_sfixed(", ", %s, %s))" % (vhdOri.size[0],
                                                                                  vhdOri.size[1])
                else:
                    self.raiseError(node, _error.InconsistentType, "Unable to convert real to bitarray")
            else:
                pre, suf = "std_logic_vector(", ")"
        elif isinstance(vhd, vhd_boolean):
            if isinstance(ori, vhd_std_logic):
                pre, suf = "(", " = '1')"
            elif not isinstance(ori, vhd_boolean):
                pre, suf = "bool(", ")"
        elif isinstance(vhd, vhd_std_logic):
            if not isinstance(ori, vhd_std_logic):
                pre, suf = "stdl(", ")"
        elif isinstance(vhd, vhd_string):
            if isinstance(ori, vhd_enum):
                pre, suf = "%s'image(" % ori._type._name, ")"

        return pre, suf

    def writeIntSize(self, n):
        # write size for large integers (beyond 32 bits signed)
        # with some safety margin
        if n >= 2 ** 30:
            size = int(math.ceil(math.log(n + 1, 2))) + 1  # sign bit!
            self.write("%s'sd" % size)

    def write_declaration(self, obj, name, kind="", direction="", endchar=";",
                          constr=True):
        if isinstance(obj, EnumItemType):
            tipe = obj._type._name
        elif isinstance(obj, _Ram):
            tipe = "t_array_%s" % name
            elt = inferVhdlObj(obj.elObj).toStr(True)
            self.write("type %s is array(0 to %s) of %s;" %
                       (tipe, obj.depth - 1, elt))
            self.writeline()
        else:
            vhd = inferVhdlObj(obj)
            if isinstance(vhd, vhd_enum):
                tipe = obj._val._type._name
            else:
                tipe = vhd.toStr(constr)
        if kind:
            kind += " "
        if direction:
            direction += " "
        self.write("%s%s: %s%s%s" % (kind, name, direction, tipe, endchar))

    def write_declarations(self, node):
        if self.tree.hasPrint:
            self.writeline()
            self.write("variable print: line;")
        for name, obj in self.tree.vardict.items():
            if isinstance(obj, _loopInt):
                continue  # hack for loop vars
            if not check_correct_identifier(name):
                self.raiseError(node, _error.ReservedWord, f"Identifier: {name}")
            self.writeline()
            self.write_declaration(obj, name, kind="variable")

    def indent(self):
        self.ind += ' ' * 4

    def dedent(self):
        self.ind = self.ind[:-4]

    def wideConst(self, node):
        """ An int literal expression an integer cannot hold: a signed
        literal of its width. """
        pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
        self.write(pre)
        self.write(node.vhdOri.literal(node.wideConst, prefixed=True))
        self.write(suf)

    def visit_BinOp(self, node):
        if hasattr(node, 'wideConst'):
            self.wideConst(node)
            return
        if isinstance(node.op, (ast.LShift, ast.RShift)):
            self.shiftOp(node)
        elif isinstance(node.op, (ast.BitAnd, ast.BitOr, ast.BitXor)):
            self.BitOp(node)
        elif isinstance(node.op, ast.Mod) and \
                (self.context == _context.PRINT) and \
                isinstance(node.left, ast.Constant) and \
                isinstance(node.left.value, str):
            # "format" % args; a modulo among print's arguments is a modulo
            self.visit(node.left)
            self.write(", ")
            self.visit(node.right)
        else:
            self.BinOp(node)

    def inferBinaryOpCast(self, node, left, right, op):
        if isinstance(left.vhd, vhd_sfixed) or \
                isinstance(right.vhd, vhd_sfixed):
            vhd_sfixed.inferBinaryOpCast(node, left, right, op)
        elif isinstance(left.vhd, vhd_vector) or \
                isinstance(right.vhd, vhd_vector):
            vhd_vector.inferBinaryOpCast(node, left, right, op)
        pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
        if pre == "":
            pre, suf = "(", ")"
        return pre, suf

    def BinOp(self, node):
        pre, suf = self.inferBinaryOpCast(node, node.left, node.right, node.op)
        self.write(pre)
        if self._floorsLikePython(node):
            self.write("t_floordiv(")
            self.visit(node.left)
            self.write(", ")
            self.visit(node.right)
            self.write(")")
        else:
            self.visit(node.left)
            self.write(" %s " % opmap[type(node.op)])
            self.visit(node.right)
        self.write(suf)

    @staticmethod
    def _floorsLikePython(node):
        """ int and intbv // floors, as in Python; VHDL's "/" truncates.
        uintba and sintba keep VHDL's "/", as their Python model does;
        sfixba // is the floor of the exact quotient. """
        if not isinstance(node.op, ast.FloorDiv):
            return False
        if isinstance(node.vhdOri, vhd_sfixed):
            # sfixba floors the exact quotient as well
            return True
        if _isNumeric(_valueOf(node.left.obj)) or \
                _isNumeric(_valueOf(node.right.obj)):
            return False
        return isinstance(node.vhdOri, (vhd_int, vhd_signed)) and \
            not isinstance(node.vhdOri, vhd_sfixed)

    def inferShiftOpCast(self, node, left, right, op):
        if isinstance(left.vhd, vhd_sfixed):
            vhd_sfixed.inferShiftOpCast(node, left, right, op)
        # raw bits (a plain bitarray) are not widened before the shift
        if isinstance(left.vhd, vhd_vector) and \
                not getattr(node, 'rawBits', False):
            vhd_vector.inferShiftOpCast(node, left, right, op)
        pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
        return pre, suf

    def shiftOp(self, node):
        pre, suf = self.inferShiftOpCast(node, node.left, node.right, node.op)
        self.write(pre)
        self.write("%s(" % opmap[type(node.op)])
        self.visit(node.left)
        self.write(", ")
        self.visit(node.right)
        self.write(")")
        self.write(suf)

    def BitOp(self, node):
        ori = node.vhdOri
        if isinstance(node.op, ast.BitAnd):
            ori = node.left.vhdOri & node.right.vhdOri
        elif isinstance(node.op, ast.BitOr):
            ori = node.left.vhdOri | node.right.vhdOri
        elif isinstance(node.op, ast.BitXor):
            ori = node.left.vhdOri ^ node.right.vhdOri
        if _mixesUintbaSintba(node):
            # the operation is already signed (see inferBitOpType)
            ori = copy(node.vhdOri)
        ori.trunc = True
        pre, suf = self.inferCast(node, node.vhd, ori)
        preori, sufori = self.inferCast(node, ori, node.vhdOri)
        self.write(pre)
        self.write(preori)
        self.write("(")
        self.visit(node.left)
        self.write(" %s " % opmap[type(node.op)])
        self.visit(node.right)
        self.write(")")
        self.write(sufori)
        self.write(suf)

    def visit_BoolOp(self, node):
        if isinstance(node.vhd, vhd_std_logic):
            self.write("stdl")
        self.write("(")
        self.visit(node.values[0])
        for n in node.values[1:]:
            self.write(" %s " % opmap[type(node.op)])
            self.visit(n)
        self.write(")")

    def visit_UnaryOp(self, node):
        if hasattr(node, 'wideConst'):
            self.wideConst(node)
            return
        if isinstance(node.op, ast.USub) and \
                _isNum(node.operand):
            n = node.operand.value
            newnode = copy(node.operand)
            newnode.value = -n
            newnode.vhd = node.vhd
            newnode.vhdOri = node.vhdOri
            self.visit(newnode)
            return
        pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
        self.write(pre)
        self.write("(")
        if not isinstance(node.op, ast.UAdd):
            self.write(opmap[type(node.op)])
        self.visit(node.operand)
        self.write(")")
        self.write(suf)

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Store):
            self.setAttr(node)
        else:
            self.getAttr(node)

    def setAttr(self, node):
        if node.attr != 'next':
            self.raiseError(node, _error.UnsupportedAttribute, f"Signal attribute for {ast.dump(node)} is not next")
        self.SigAss = True
        if isinstance(node.value, ast.Name):
            sig = self.tree.symdict[node.value.id]
            if hasattr(sig, '_name'):
                self.SigAss = sig._name
            else:
                self.raiseError(node, _error.UnsupportedAttribute, f"Signal name for {node.value.id} not found")
        self.visit(node.value)
        node.obj = self.getObj(node.value)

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
        if isinstance(node.value.vhd, vhd_array):
            obj = getattr(obj, node.attr)
        if isinstance(obj, _Signal):
            if node.attr == 'next':
                self.SigAss = obj._name
                self.visit(node.value)
            elif node.attr == 'posedge':
                self.write("rising_edge(")
                self.visit(node.value)
                self.write(")")
            elif node.attr == 'negedge':
                self.write("falling_edge(")
                self.visit(node.value)
                self.write(")")
            elif node.attr == 'val':
                pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
                self.write(pre)
                self.visit(node.value)
                self.write(suf)
        if isinstance(obj, (_Signal, intbv, bitarray)):
            if node.attr in numeric_attributes_dict:
                pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
                self.write(pre)
                value = attr_width(obj, node.attr)
                if value is None:
                    value = node.obj
                if names_of(value):
                    expr = vhdl(value)
                    if re.fullmatch(r"[\w']+", expr) is None:
                        expr = "(%s)" % expr
                    self.write(expr)
                elif value < 0:
                    self.write("(%s)" % value)
                else:
                    self.write("%s" % value)
                self.write(suf)
        if isinstance(obj, EnumType):
            assert hasattr(obj, node.attr)
            e = getattr(obj, node.attr)
            self.write(e._toVHDL())
        if isinstance(obj, (int, float)):
            # Num
            s = node.vhd.literal(obj, prefixed=True)
            self.write(s)

    def visit_Assert(self, node):
        # XXX
        self.write("assert ")
        self.visit(node.test)
        self.indent()
        self.writeline()
        if self.tree.verbose_vhdl:
            if isinstance(node.msg, ast.JoinedStr):
                self.write('report ')
                self.visit(node.msg)
                self.write('')
            elif isinstance(node.msg, ast.Constant):
                self.write('report ')
                self.visit(node.msg)
                self.write('')
            else:
                self.write('report "*** AssertionError ***"')
        else:
            lineno = self.getLineNo(node)
            self.write(
                f'report "AssertionError: File ""{self.tree.sourcefile}"", line {self.tree.lineoffset + lineno}"')
        self.writeline()
        self.write("severity error;")
        self.dedent()

    def visit_Assign(self, node):
        lhs = node.targets[0]
        rhs = node.value
        # shortcut for expansion of ROM in case statement
        if isinstance(node.value, ast.ListComp):
            # skip list comprehension assigns for now
            return
        # default behavior
        if isinstance(lhs.vhd, vhd_type):
            rhs.vhd = lhs.vhd
        convOpen, convClose = "", ""
        # self.isLhs = True
        self.visit(lhs)
        # self.isLhs = False
        if self.SigAss:
            self.write(' <= ')
            if hasattr(lhs, "id") and lhs.id in self.tree.vardict:
                msg = "Variable treated as signal (%s)" % lhs.id
                if isinstance(self.SigAss, str):
                    msg += ", or incorrect attribute used for signal (%s)" % \
                           self.SigAss
                self.raiseError(node, _error.NotASignal, msg)
            self.SigAss = False
        else:
            self.write(' := ')
        self.write(convOpen)
        # node.expr.target = obj = self.getObj(node.nodes[0])
        if isinstance(lhs, ast.Subscript):
            rhs.vhd.trunc = True
        self.visit(rhs)
        self.write(convClose)
        self.write(';')

    def visit_AugAssign(self, node):
        # XXX apparently no signed context required for augmented assigns
        left, op, right = node.target, node.op, node.value
        isFunc = False
        pre, suf = "", ""
        if isinstance(op, (ast.Add, ast.Sub, ast.Mult, ast.Mod,
                           ast.FloorDiv, ast.Div)):
            pre, suf = self.inferBinaryOpCast(node, left, right, op)
        elif isinstance(op, (ast.LShift, ast.RShift)):
            isFunc = True
            pre, suf = self.inferShiftOpCast(node, left, right, op)
        elif isinstance(op, (ast.BitAnd, ast.BitOr, ast.BitXor)):
            pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
        self.visit(left)
        self.write(" := ")
        self.write(pre)
        floors = not isFunc and self._floorsLikePython(node)
        if isFunc:
            self.write("%s(" % opmap[type(op)])
        elif floors:
            self.write("t_floordiv(")
        left_pre, left_suf = self.inferCast(node, left.vhd, left.vhdOri)
        self.write(left_pre)
        self.visit(left)
        self.write(left_suf)
        if isFunc or floors:
            self.write(", ")
        else:
            self.write(" %s " % opmap[type(op)])
        self.visit(right)
        if isFunc or floors:
            self.write(")")
        self.write(suf)
        self.write(";")

    def visit_Break(self, node):
        self.write("exit;")

    def visit_Call(self, node):
        if hasattr(node, 'forced'):
            sig, kind = node.forced
            target, vhd = _externalName(sig)
            self.write("%s <= " % target)
            if kind == 'release':
                self.write("release;")
                return
            self.write("force ")
            arg = node.args[0]
            arg.vhd = vhd
            self.visit(arg)
            self.write(";")
            return
        if isinstance(node.func, ast.Name):
            fn = node.func
            if fn.id == 'print':
                self.visit_Print(node)
                return
        else:
            fn = node.func
        # assert isinstance(fn, astNode.Name)
        f = self.getObj(fn)

        if f is print:
            self.visit_Print(node)
            return

        fname = ''
        pre, suf = '', ''
        opening, closing = '(', ')'
        sep = ", "
        if f is bool:
            opening, closing = '', ''
            arg = node.args[0]
            arg.vhd = node.vhd
        elif f is len:
            val = self.getVal(node)
            self.require(node, val is not None, "cannot calculate len")
            pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
            self.write(pre)
            self.write(int(val))
            self.write(suf)
            return
        elif f is now:
            pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
            self.write(pre)
            self.write(f"(now / {self.tree.timescale})")
            self.write(suf)
            return
        elif f is ord:
            opening, closing = '', ''
            if _isStr(node.args[0]):
                if len(node.args[0].value) > 1:
                    self.raiseError(node, _error.UnsupportedType,
                                    "Strings with length > 1")
                else:
                    node.args[0].value = ord(node.args[0].value)
        elif f is int and getattr(node, 'wideInt', False):
            # wider than an integer: a signed vector of the value's width
            opening, closing = '', ''
            pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
            arg = node.args[0]
            if isinstance(arg.vhdOri, vhd_sfixed):
                # rounds as to_integer(sfixed) does
                opening, closing = "to_signed(", ", %d)" % len(node.obj)
                arg.vhd = arg.vhdOri
        elif f is int:
            opening, closing = '', ''
            pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
            # convert number argument to integer
            if _isNum(node.args[0]):
                node.args[0].value = int(node.args[0].value)
        elif f is float:
            opening, closing = '', ''
            # convert number argument to integer
            if _isNum(node.args[0]):
                node.args[0].value = float(node.args[0].value)
        elif inspect.isclass(f) and issubclass(f, (intbv, bitarray)):
            pre, post = "", ""
            arg = node.args[0]
            if type(node.vhd) is vhd_vector:
                pre, post = self.inferCast(node, node.vhd, node.vhdOri)
                arg.vhd = node.vhdOri
            else:
                arg.vhd = node.vhd
            self.write(pre)
            self.visit(arg)
            self.write(post)
            return
        elif f in raw_bits_methods:
            # .signed()/.unsigned(): raw bits, the same or with a leading 0
            arg = fn.value
            pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
            width = node.vhdOri.size
            self.write(pre)
            if width > arg.vhd.size:
                self.write("std_logic_vector(resize(unsigned(")
                self.visit(arg)
                self.write(f"), {width}))")
            elif type(arg.vhd) is vhd_vector:
                self.visit(arg)
            else:
                self.write("std_logic_vector(")
                self.visit(arg)
                self.write(")")
            self.write(suf)
            return
        elif f in to_signed_methods or f in to_unsigned_methods:
            # to_signed()/to_unsigned(): the number as signed/unsigned
            # (an sfixba's to_unsigned() became .abs() in the analyzer)
            arg = node.args[0]
            pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
            self.write(pre)
            if f in to_signed_methods:
                if isinstance(arg.vhd, (vhd_signed, vhd_sfixed)):
                    self.visit(arg)
                elif isinstance(arg.vhd, vhd_unsigned):
                    self.write("signed(resize(")
                    self.visit(arg)
                    self.write(f", {node.vhdOri.size}))")
                else:
                    self.write("signed(")
                    self.visit(arg)
                    self.write(")")
            else:
                if isinstance(arg.vhd, vhd_unsigned):
                    self.visit(arg)
                else:
                    self.write("unsigned(")
                    self.visit(arg)
                    self.write(")")
            self.write(suf)
            return
        elif f == intbv.signed:
            # note equality comparison; this call comes from a getattr
            arg = fn.value
            pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
            opening, closing = '', ''
            # a plain bitarray may be a std_logic_vector: cast it as well
            if isinstance(arg.vhd, vhd_unsigned):
                opening, closing = "signed(", ")"
            self.write(pre)
            self.write(opening)
            self.visit(arg)
            self.write(closing)
            self.write(suf)
            return
        elif (type(f) is type) and issubclass(f, Exception):
            self.write(f.__name__)
        elif f in (posedge, negedge):
            opening, closing = ' ', ''
            self.write(f.__name__)
        elif f is delay:
            self.visit(node.args[0])
            self.write(f" * {self.tree.timescale}")
            return
        elif f is concat:
            pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
            opening, closing = "unsigned'(", ")"
            if getattr(node, 'fixedBits', None):
                opening = "to_sfixed(std_logic_vector(unsigned'("
                closing = ")), %s, 0)" % (node.fixedBits - 1)
            sep = " & "
        elif hasattr(node, 'tree'):
            pre, suf = self.inferCast(node, node.vhd, node.tree.vhd)
            fname = node.tree.name
        elif f in numeric_functions_dict:
            pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
            fname = numeric_functions_dict[f]
        else:
            pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
        if node.args:
            self.write(pre)
            # TODO rewrite making use of fname variable
            self.write(fname)
            self.write(opening)
            self.visit(node.args[0])
            if f is sfixba.resize:
                self.write(sep)
                if isinstance(node.args[1].vhd, vhd_nat):
                    self.write('integer(')
                elif isinstance(node.args[1].vhd, vhd_int):
                    self.write('(')
                self.visit(node.args[1])
                if isinstance(node.args[1].vhd, vhd_int):
                    self.write(')-1')
                if len(node.args) > 2:
                    self.write(sep)
                    self.visit(node.args[2])
                modes = _resizeModes(node.args)
                if modes:
                    self.write(sep + modes)
            else:
                for arg in node.args[1:]:
                    self.write(sep)
                    self.visit(arg)
            self.write(closing)
            self.write(suf)
        if hasattr(node, 'tree'):
            if node.tree.kind == _kind.TASK:
                Visitor = _ConvertTaskVisitor
            else:
                Visitor = _ConvertFunctionVisitor
            if not hasattr(node.tree, 'constdict'):
                node.tree.constdict = self.tree.constdict
            if hasattr(self, 'funcBuf'):
                v = Visitor(node.tree, self.funcBuf)
                node.tree.verbose_vhdl = self.tree.verbose_vhdl
                v.visit(node.tree)
            else:
                self.raiseError(node, f"Unable to generate code for {ast.dump(node)}")

    def visit_Compare(self, node):
        n = node.vhd
        ns = node.vhd.size
        pre, suf = "(", ")"
        if isinstance(n, vhd_std_logic):
            pre = "stdl("
        elif isinstance(n, vhd_unsigned):
            pre, suf = "to_unsigned(", ", %s)" % ns
        elif isinstance(n, vhd_signed):
            pre, suf = "to_signed(", ", %s)" % ns
        elif isinstance(n, vhd_sfixed):
            pre, suf = "to_sfixed(", ", %s, %s)" % ns
        op, right = node.ops[0], node.comparators[0]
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
                    right.id in self.constdict:
                c = self.constdict[right.id]
                n = c.name
                items = c.mem
                t_pre, t_suf = self.inferCast(right, right.vhd.type,
                                              right.vhdOri.type)
                c.used = True
                isRomInfo = True
            else:
                self.raiseError(node, _error.UnsupportedType,
                                f"Conversion {ast.dump(node)} not supported")
            operand = " %s" % opmap[ast.Or]
            self.write(in_pre)
            for idx, item in enumerate(items):
                if idx + 1 >= len(items):
                    operand = ""
                self.write(pre)
                self.visit(node.left)
                self.write(" %s " % opmap[ast.Eq])
                if isRomInfo:
                    self.write(t_pre)
                    self.write("%s(%d)" % (n, idx))
                    self.write(t_suf)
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

    def visit_Constant(self, node):
        if hasattr(node, 'wideConst'):
            self.wideConst(node)
            return
        if node.value is None:
            # NameConstant
            node.id = str(node.value)
            self.getName(node)
        elif isinstance(node.value, bool):
            # NameConstant
            node.id = str(node.value)
            self.getName(node)
        elif isinstance(node.value, (int, float)):
            # Num
            s = node.vhd.literal(node.value, prefixed=True)
            self.write(s)
        elif isinstance(node.value, str):
            # Str
            typemark = 'string'
            if isinstance(node.vhd, vhd_unsigned):
                typemark = 'unsigned'
            if '"' in node.value:
                node.value = node.value.replace('"', '""')
            if '\n' in node.value:
                substrings = node.value.split('\n')
                if substrings:
                    self.write(f"{typemark}'(\"{substrings[0]}\")")
                    for substring in substrings[1:]:
                        self.write(f" & LF")
                        if substring:
                            self.write(f" & {typemark}'(\"{substring}\")")
                else:
                    self.write(f" LF")
            else:
                self.write(f"{typemark}'(\"{node.value}\")")

    def visit_Continue(self, node, *args):
        self.write("next;")

    def visit_Expr(self, node):
        expr = node.value
        # docstrings on unofficial places
        if _isStr(expr):
            doc = _makeDoc(expr.value, self.ind)
            self.write(doc)
            return
        # skip extra semicolons
        if _isNum(expr):
            return
        self.visit(expr)
        # ugly hack to detect an orphan "task" call
        if isinstance(expr, ast.Call) and hasattr(expr, 'tree'):
            self.write(';')

    def visit_FormattedValue(self, node):
        if node.conversion in (-1, 115):
            if node.format_spec is None:
                if isinstance(node.vhdOri, vhd_int):
                    pre, suf = "integer'image(", ")"
                elif isinstance(node.vhdOri, vhd_boolean):
                    pre, suf = "to_string(", ")"
                elif isinstance(node.vhdOri, vhd_std_logic):
                    pre, suf = "to_string(", " = std_logic'('1'))"
                elif not isinstance(node.vhdOri, vhd_string):
                    pre, suf = "to_string(", ")"
                else:
                    pre, suf = "string'(", ")"
            elif isinstance(node.format_spec, ast.JoinedStr):
                parts = node.format_spec.values
                if len(parts) != 1 or not _isStr(parts[0]):
                    self.raiseError(node, _error.UnsupportedType,
                                    "computed format specification")
                format_spec = parts[0].value
                ori = node.vhdOri
                fspec = _F_SPEC.match(format_spec)
                if format_spec in ('b', 'o', 'x'):
                    # the bits, as Python gives them
                    if isinstance(ori, (vhd_string, vhd_int, vhd_boolean,
                                        vhd_std_logic)):
                        self.raiseError(node, _error.UnsupportedType,
                                        f"Integer formatting not supported "
                                        f"for type {type(ori)}")
                    pre = {'b': "to_bstring(", 'o': "to_ostring(",
                           'x': "to_hstring("}[format_spec]
                    suf = ")"
                elif format_spec == 'd':
                    # raw bits and an sfixba have no integer value
                    if type(ori) is vhd_vector or \
                            isinstance(ori, (vhd_string, vhd_boolean,
                                             vhd_sfixed)):
                        self.raiseError(node, _error.UnsupportedType,
                                        f"Integer formatting not supported "
                                        f"for type {type(ori)}")
                    elif isinstance(ori, vhd_int):
                        pre, suf = "integer'image(", ")"
                    else:
                        pre, suf = "integer'image(to_integer(", "))"
                elif fspec is not None and isinstance(ori, vhd_sfixed):
                    width, precision = fspec.groups()
                    pre = "t_fstring("
                    suf = ", %d, %d)" % (
                        -1 if precision is None else int(precision),
                        int(width or 0))
                else:
                    self.raiseError(node, _error.UnsupportedType,
                                    f"Format {format_spec} not supported")
            else:
                self.raiseError(node, _error.UnsupportedType,
                                f"Conversion {node.conversion} not supported")
            self.write(pre)
            self.visit(node.value)
            self.write(suf)

        else:
            self.raiseError(node, _error.UnsupportedType,
                            f"Conversion {node.conversion} not supported")

    def visit_IfExp(self, node):
        # propagate the node's vhd attribute
        node.body.vhd = node.orelse.vhd = node.vhd
        self.write('tern_op(')
        self.write('cond => ')
        if isinstance(node.test.vhd, vhd_std_logic):
            self.write("((")
        self.visit(node.test)
        if isinstance(node.test.vhd, vhd_std_logic):
            self.write(") = '1')")
        self.write(', if_true => ')
        self.visit(node.body)
        self.write(', if_false => ')
        self.visit(node.orelse)
        self.write(')')

    def visit_JoinedStr(self, node):
        if node.values:
            self.visit(node.values[0])
            for value in node.values[1:]:
                self.write(" & ")
                self.visit(value)

    def visit_For(self, node):
        self.labelStack.append(node.breakLabel)
        self.labelStack.append(node.loopLabel)
        var = node.target.id
        # Take care of wildcard name '_'
        if var == '_':
            var = 'i'
            while var in self.tree.symdict or var in self.tree.constdict or var in self.tree.sigdict:
                var += 'i'
            if "_" in self.tree.vardict:
                v = self.tree.vardict['_']
            self.tree.vardict[var] = v
        cf = node.iter
        f = self.getObj(cf.func)
        args = cf.args
        assert len(args) <= 3
        self.require(node, len(args) < 3, "explicit step not supported")
        if f is range:
            op = 'to'
            if len(args) == 1:
                start, stop, step = None, args[0], None
            elif len(args) == 2:
                start, stop, step = args[0], args[1], None
            else:
                start, stop, step = args
        else:  # downrange
            op = 'downto'
            if len(args) == 1:
                start, stop, step = args[0], None, None
            elif len(args) == 2:
                start, stop, step = args[0], args[1], None
            else:
                start, stop, step = args
        assert step is None
        for bound in (start, stop):
            if isinstance(getattr(bound, 'obj', None), _PyInt):
                # a wide Python int as a loop bound: to an integer
                bound.vhd = vhd_int()
        # #        if node.breakLabel.isActive:
        # #             self.write("begin: %s" % node.breakLabel)
        # #             self.writeline()
        # #         if node.loopLabel.isActive:
        # #             self.write("%s: " % node.loopLabel)
        self.write("for %s in " % var)
        if start is None:
            self.write("0")
        else:
            self.write("integer(")
            self.visit(start)
            if f is downrange:
                self.write("-1")
            self.write(")")
        self.write(" %s " % op)
        self.write("integer(")
        if stop is None:
            self.write("0")
        else:
            self.visit(stop)
            if f is range:
                self.write("-1")
        self.write(")")
        self.write(" loop")
        self.indent()
        self.visit_stmt(node.body)
        self.dedent()
        self.writeline()
        self.write("end loop;")
        self.labelStack.pop()
        self.labelStack.pop()

    def visit_FunctionDef(self, node):
        raise AssertionError("To be implemented in subclass")

    def visit_If(self, node):
        if node.ignore:
            return
        # only map to VHDL case if it's a full case
        if node.isFullCase:
            self.mapToCase(node)
        else:
            self.mapToIf(node)

    def mapToCase(self, node):
        var = node.caseVar
        obj = self.getObj(var)
        self.write("case ")
        self.visit(var)
        self.write(" is")
        self.indent()
        for i, (test, suite) in enumerate(node.tests):
            comment = ""
            pre = "when"
            suf = " |"
            for idx, (_, item) in enumerate(test.case):
                if isinstance(item, EnumItemType):
                    itemRepr = item._toVHDL()
                elif hasattr(obj, '_nrbits'):
                    if isinstance(item, str):
                        if item in self.constdict:
                            self.constdict[item].used = True
                            itemRepr = item
                        else:
                            self.raiseError(node, _error.UnknownSymbol, item)
                    else:
                        itemRepr = self.BitRepr(item, obj)
                else:
                    itemRepr = i
                if idx + 1 >= len(test.case):
                    suf = " =>%s" % comment
                self.writeline()
                self.write("%s %s%s" % (pre, itemRepr, suf))
                pre = "    "
            self.indent()
            self.visit_stmt(suite)
            self.dedent()
        if node.else_:
            self.writeline()
            self.write("when others =>")
            self.indent()
            self.visit_stmt(node.else_)
            self.dedent()
        else:
            self.writeline()
            self.write("when others =>")
            self.indent()
            self.writeline()
            self.write("null;")
            self.dedent()
        self.dedent()
        self.writeline()
        self.write("end case;")

    def mapToIf(self, node):
        first = True
        for test, suite in node.tests:
            if first:
                ifstring = "if "
                first = False
            else:
                ifstring = "elsif "
                self.writeline()
            self.write(ifstring)
            self.visit(test)
            self.write(" then")
            self.indent()
            self.visit_stmt(suite)
            self.dedent()
        if node.else_:
            self.writeline()
            edges = self.getEdge(node)
            if edges is not None:
                edgeTests = [e._toVHDL() for e in edges]
                self.write("elsif ")
                self.write(" or ".join(edgeTests))
                self.write(" then")
            else:
                self.write("else")
            self.indent()
            self.visit_stmt(node.else_)
            self.dedent()
        self.writeline()
        self.write("end if;")

    def visit_ListComp(self, node):
        pass  # do nothing

    def visit_Module(self, node):
        for stmt in node.body:
            self.visit(stmt)

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Store):
            self.setName(node)
        else:
            self.getName(node)

    def setName(self, node):
        if not check_correct_identifier(node.id):
            self.raiseError(node, _error.ReservedWord, node.id)
        self.write(node.id)

    def getName(self, node):
        constdict = self.tree.constdict
        n = node.id
        if n == 'False':
            if isinstance(node.vhd, vhd_std_logic):
                assert node.vhd.size == 1
                s = "'0'"
            elif isinstance(node.vhd, vhd_vector):
                assert node.vhd.size == 1
                s = '"0"'
            else:
                s = "False"
        elif n == 'True':
            if isinstance(node.vhd, vhd_std_logic):
                s = "'1'"
                if node.vhd.size != 1:
                    self.raiseError(node, _error.InconsistentBitWidth)
            elif isinstance(node.vhd, vhd_vector):
                s = '"1"'
                if node.vhd.size != 1:
                    self.raiseError(node, _error.InconsistentBitWidth)
            else:
                s = "True"
        elif n == 'None':
            if isinstance(node.vhd, vhd_std_logic):
                s = "'Z'"
            else:
                if type(node.vhd.size) is tuple:
                    length = node.vhd.size[0] - node.vhd.size[1] + 1
                else:
                    length = node.vhd.size
                s = '"%s"' % ('Z' * length)
        elif n in self.tree.vardict:
            if not check_correct_identifier(n):
                self.raiseError(node, _error.ReservedWord, n)
            s = n
            obj = self.tree.vardict[n]
            ori = inferVhdlObj(obj)
            pre, suf = self.inferCast(node, node.vhd, ori)
            s = "%s%s%s" % (pre, s, suf)

        elif n in self.tree.argnames:
            if not check_correct_identifier(n):
                self.raiseError(node, _error.ReservedWord, n)
            assert n in self.tree.symdict
            # ori = inferVhdlObj(obj)
            pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
            s = "%s%s%s" % (pre, n, suf)
        elif n in self.tree.symdict:
            obj = self.tree.symdict[n]
            s = n
            if isinstance(node.vhdOri, vhd_int):
                pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
                if n in constdict:
                    if not check_correct_identifier(n):
                        self.raiseError(node, _error.ReservedWord, n)
                    if obj == constdict[n].value:
                        s = constdict[n].name
                        if abs(obj) < (1 << 31):
                            s = "%s%s%s" % (pre, s, suf)
                            constdict[n].used = True
                        else:
                            if isinstance(node.vhd, (vhd_unsigned, vhd_signed, vhd_sfixed)):
                                s = node.vhd.literal(obj)
                            else:
                                self.raiseError(node, _error.UnsupportedType, "int cannot be represented")
                    else:
                        # this generator's value differs from the entity
                        # constant of that name: write its own value
                        if abs(obj) < (1 << 31):
                            s = "%s%d%s" % (pre, obj, suf)
                        else:
                            if isinstance(node.vhd, (vhd_unsigned, vhd_signed, vhd_sfixed)):
                                s = node.vhd.literal(obj)
                            else:
                                self.raiseError(node, _error.UnsupportedType, "int cannot be represented")
                else:
                    if abs(obj) < (1 << 31):
                        s = "%s%d%s" % (pre, obj, suf)
                    else:
                        if isinstance(node.vhd, (vhd_unsigned, vhd_signed, vhd_sfixed)):
                            s = node.vhd.literal(obj)
                        else:
                            self.raiseError(node, _error.UnsupportedType, "int cannot be represented")
            elif isinstance(node.vhdOri, (vhd_boolean, vhd_std_logic, vhd_real,
                                          vhd_vector, vhd_sfixed)):
                pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
                if n in constdict:
                    if not check_correct_identifier(n):
                        self.raiseError(node, _error.ReservedWord, n)
                    if obj == constdict[n].value:
                        s = "%s%s%s" % (pre, constdict[n].name, suf)
                        constdict[n].used = True
                    else:
                        obj = self.tree.constdict[n]
                        s = node.vhdOri.literal(obj)
                        s = "%s%s%s" % (pre, s, suf)
                else:
                    # the value, in decimal (str(intbv) is hex)
                    s = str(obj._val) if isinstance(obj, intbv) else str(obj)
                    s = "%s%s%s" % (pre, s, suf)
            elif isinstance(obj, _Signal):
                n = str(obj)
                if not check_correct_identifier(n):
                    self.raiseError(node, _error.ReservedWord, n)
                # ori = inferVhdlObj(obj)
                pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
                s = "%s%s%s" % (pre, n, suf)
                obj.used = True
            elif _isMem(obj):
                m = _getMemInfo(obj)
                assert m.name
                s = m.name
                if not check_correct_identifier(s):
                    self.raiseError(node, _error.ReservedWord, s)
                m.used = True
            elif _isRom(obj):
                m = _getRomInfo(obj)
                if not m.name:
                    self.raiseError(f"Not VHDL name give: {m.orig_name}")
                s = m.name
                if not check_correct_identifier(s):
                    self.raiseError(node, _error.ReservedWord, s)
                m.used = True
            elif isinstance(obj, EnumItemType):
                if n in constdict and obj == constdict[n].value:
                    s = constdict[n].name
                    if not check_correct_identifier(s):
                        self.raiseError(node, _error.ReservedWord, s)
                    constdict[n].used = True
                else:
                    s = obj._toVHDL()
            elif (type(obj) is type) and issubclass(obj, Exception):
                s = n
            elif isinstance(obj, slice):
                s = vhd_slice(obj.start, obj.stop).toStr()
            else:
                self.raiseError(node, _error.UnsupportedType,
                                "%s, %s" % (n, type(obj)))
        else:
            raise ToVHDLError(_error.NotSupported, "name ref: %s" % n)
        self.write(s)

    def visit_Pass(self, node):
        self.write("null;")

    def visit_Print(self, node):
        argnr = 0
        if self.tree.verbose_vhdl:
            for s in node.format:
                if isinstance(s, str):
                    self.write('write(print, string\'("%s"));' % s.replace('"', '""'))
                else:
                    a = node.args[argnr]
                    argnr += 1
                    hexa = False
                    wide = _wideDecimal(a, s.conv)
                    if wide:
                        # more than an integer holds: decimal digits of
                        # a signed vector, as Python prints the number
                        a.vhd = vhd_signed(wide)
                        self.write("write(print, t_dstring(")
                        self.context = _context.PRINT
                        self.visit(a)
                        self.context = None
                        self.write(")")
                        if s.justified == 'LEFT':
                            self.write(", justified=>LEFT")
                        if s.width:
                            self.write(", field=>%s" % s.width)
                        self.write(");")
                        self.writeline()
                        continue
                    if s.conv is int:
                        a.vhd = vhd_int()
                    else:
                        if isinstance(a.vhdOri, vhd_std_logic):
                            a.vhd = vhd_boolean()
                        elif isinstance(a.vhdOri, vhd_enum):
                            a.vhd = vhd_string()
                        elif isinstance(a.vhdOri, vhd_vector) and \
                                _isIntbv(a.obj):
                            # str(intbv) is hex: print the bits as unsigned
                            # hex, as Verilog's %h (numeric's bitarray
                            # types print their bits, as str() does)
                            hexa = True
                            a.vhd = vhd_unsigned(a.vhdOri.size)
                    self.write("write(print, ")
                    if hexa:
                        self.write("to_hstring(")
                    self.context = _context.PRINT
                    self.visit(a)
                    self.context = None
                    if hexa:
                        self.write(")")
                    if s.justified == 'LEFT':
                        self.write(", justified=>LEFT")
                    if s.width:
                        self.write(", field=>%s" % s.width)
                    self.write(")")
                    self.write(';')
                self.writeline()
        else:
            lineno = self.getLineNo(node)
            self.write(f'write(print, string\'('
                       f'"Print at File ""{self.tree.sourcefile}"", line {self.tree.lineoffset + lineno}"));')
            self.writeline()
        self.write("writeline(output, print);")

    def visit_Raise(self, node):
        self.write('finish_simulation;')

    def visit_Return(self, node):
        pass

    def visit_Subscript(self, node):
        if isinstance(node.slice, ast.Slice):
            self.accessSlice(node)
        else:
            self.accessIndex(node)

    def accessSlice(self, node):
        if isinstance(node.value, ast.Call) and \
                issubclass(node.value.func.obj, (intbv, bitarray)) and \
                _isConstant(node.value.args[0], self.tree.symdict):
            c = self.getVal(node)._val
            pre, post = "", ""
            if isinstance(node.vhd, vhd_unsigned):
                if node.vhd.size <= 30:
                    pre, post = "to_unsigned(", ", %s)" % node.vhd.size
                else:
                    pre, post = "unsigned'(", ")"
                    c = '"%s"' % bin(c, node.vhd.size)
            elif isinstance(node.vhd, vhd_signed):
                if node.vhd.size <= 30:
                    pre, post = "to_signed(", ", %s)" % node.vhd.size
                else:
                    pre, post = "signed'(", ")"
                    c = '"%s"' % bin(c, node.vhd.size)
            elif isinstance(node.vhd, vhd_sfixed):
                pre, post = "c_str2f(", ", %s, %s)" % \
                                        (node.vhd.size[0], node.vhd.size[1])
                c = '"%s"' % bin(c, node.vhd.size[0] - node.vhd.size[1] + 1)
            self.write(pre)
            self.write("%s" % c)
            self.write(post)
            return
        pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
        if isinstance(node.value.vhd, vhd_signed) and \
                isinstance(node.ctx, ast.Load) and \
                node.value.vhd.from_intbv:
            pre = pre + "unsigned("
            suf = ")" + suf
        elif isinstance(node.value.vhd, vhd_sfixed) and \
                isinstance(node.ctx, ast.Load):
            pre = pre + "slice("
            suf = ")" + suf
        self.write(pre)
        self.visit(node.value)
        lower, upper = node.slice.lower, node.slice.upper
        # special shortcut case for [:] slice
        self.write("(")
        size = node.value.vhd.size
        if type(size) is tuple:
            high = size[0]
            low = size[1]
        else:
            high = size - 1
            low = 0

        if lower is None:
            self.write(vhdl(high))
        else:
            self.write("integer(")
            self.visit(lower)
            self.write("-1)")
        self.write(" downto ")
        if upper is None:
            self.write(vhdl(low))
        else:
            self.visit(upper)
        self.write(")")
        self.write(suf)

    def accessIndex(self, node):
        pre, suf = self.inferCast(node, node.vhd, node.vhdOri)
        self.write(pre)
        self.visit(node.value)

        if isinstance(node.slice.vhd, vhd_slice):
            self.write(node.slice.vhd.toStr())
            self.write(suf)
        else:
            self.write("(")
            # assert len(node.subs) == 1
            if not isinstance(node.slice.vhd, (vhd_int, vhd_nat)):
                self.write("to_integer(")
            if isinstance(node.slice, (ast.Name, ast.Constant, ast.BinOp, ast.UnaryOp, ast.Call)):
                self.visit(node.slice)
            else:
                self.visit(node.slice.value)
            if not isinstance(node.slice.vhd, (vhd_int, vhd_nat)):
                self.write(")")
            self.write(")")
            self.write(suf)

    def visit_stmt(self, body):
        for stmt in body:
            self.writeline()
            self.visit(stmt)
            # ugly hack to detect an orphan "task" call
            if isinstance(stmt, ast.Call) and hasattr(stmt, 'tree'):
                self.write(';')

    def visit_Tuple(self, node):
        assert self.context is not None
        sep = ", "
        tpl = node.elts
        self.visit(tpl[0])
        for elt in tpl[1:]:
            self.write(sep)
            self.visit(elt)

    def visit_While(self, node):
        self.labelStack.append(node.breakLabel)
        self.labelStack.append(node.loopLabel)
        self.write("while ")
        self.visit(node.test)
        self.write(" loop")
        self.indent()
        self.visit_stmt(node.body)
        self.dedent()
        self.writeline()
        self.write("end loop")
        self.write(";")
        self.labelStack.pop()
        self.labelStack.pop()

    def visit_Yield(self, node):
        self.write("wait ")
        yieldObj = self.getObj(node.value)
        if isinstance(yieldObj, delay):
            self.write("for ")
        elif isinstance(yieldObj, _WaiterList):
            self.write("until ")
        else:
            self.write("on ")
        self.context = _context.YIELD
        self.visit(node.value)
        self.context = _context.UNKNOWN
        self.write(";")

    def manageEdges(self, ifnode, senslist):
        """ Helper method to convert MyHDL style template into VHDL style"""
        first = senslist[0]
        if isinstance(first, _WaiterList):
            bt = _WaiterList
        elif isinstance(first, _Signal):
            bt = _Signal
        elif isinstance(first, delay):
            bt = delay
        assert bt
        for e in senslist:
            if not isinstance(e, bt):
                self.raiseError(ifnode, "base type error in sensitivity list")
        if len(senslist) >= 2 and bt == _WaiterList:
            # ifnode = node.code.nodes[0]
            # print ifnode
            assert isinstance(ifnode, ast.If)
            asyncEdges = []
            for test, _ in ifnode.tests:
                e = self.getEdge(test)
                if e is None:
                    self.raiseError(ifnode, "No proper edge value test")
                asyncEdges.append(e)
            if not ifnode.else_:
                self.raiseError(ifnode, "No separate else clause found")
            edges = []
            for s in senslist:
                for e in asyncEdges:
                    if s is e:
                        break
                else:
                    edges.append(s)
            ifnode.edge = edges
            senslist = [s.sig for s in senslist]
        return senslist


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
        senslist = y.senslist
        senslist = sorted(list(self.manageEdges(w.body[1], senslist)), key=lambda sig: str(sig))
        singleEdge = (len(senslist) == 1) and isinstance(senslist[0],
                                                         _WaiterList)
        self.write("%s: process (" % self.tree.name)
        if singleEdge:
            self.write(senslist[0].sig)
        else:
            for e in senslist[:-1]:
                self.write(e)
                self.write(', ')
            self.write(senslist[-1])
        self.write(") is")
        self.indent()
        self.write_declarations(node)
        self.dedent()
        self.writeline()
        self.write("begin")
        self.indent()
        if singleEdge:
            self.writeline()
            self.write("if %s then" % senslist[0]._toVHDL())
            self.indent()
        # assert isinstance(w.body, ast.stmt)
        for stmt in w.body[1:]:
            self.writeline()
            self.visit(stmt)
        self.dedent()
        if singleEdge:
            self.writeline()
            self.write("end if;")
            self.dedent()
        self.writeline()
        self.write("end process %s;" % self.tree.name)
        self.writeline(1)


class _ConvertInitialVisitor(_ConvertVisitor):

    def __init__(self, tree, blockBuf, funcBuf):
        _ConvertVisitor.__init__(self, tree, blockBuf)
        self.funcBuf = funcBuf

    def visit_FunctionDef(self, node):
        self.writeDoc(node)
        self.write("%s: process is" % self.tree.name)
        self.indent()
        self.write_declarations(node)
        self.dedent()
        self.writeline()
        self.write("begin")
        self.indent()
        self.visit_stmt(node.body)
        self.writeline()
        self.write("wait;")
        self.dedent()
        self.writeline()
        self.write("end process %s;" % self.tree.name)
        self.writeline(1)


class _ConvertAlwaysCombVisitor(_ConvertVisitor):

    def __init__(self, tree, blockBuf, funcBuf):
        _ConvertVisitor.__init__(self, tree, blockBuf)
        self.funcBuf = funcBuf

    def visit_FunctionDef(self, node):
        # a local function works nicely too
        def compressSensitivityList(senslist):
            ''' reduce spelled out list items like [*name*(0), *name*(1),
            ..., *name*(n)] to just *name*'''
            r = []
            for item in senslist:
                name = item._name.split('(', 1)[0]
                if name not in r:
                    # note that the list now contains names
                    # and not Signals, but we are interested
                    # in the strings anyway ...
                    r.append(name)
            return r

        self.writeDoc(node)
        senslist = sorted(list(compressSensitivityList(self.tree.senslist)), key=lambda sig: str(sig))
        self.write("%s: process (" % self.tree.name)
        for e in senslist[:-1]:
            self.write(e)
            self.write(', ')
        self.write(senslist[-1])
        self.write(") is")
        self.indent()
        self.write_declarations(node)
        self.dedent()
        self.writeline()
        self.write("begin")
        self.indent()
        self.visit_stmt(node.body)
        self.dedent()
        self.writeline()
        self.write("end process %s;" % self.tree.name)
        self.writeline(1)


class _ConvertSimpleAlwaysCombVisitor(_ConvertVisitor):

    def __init__(self, tree, blockBuf, funcBuf):
        _ConvertVisitor.__init__(self, tree, blockBuf)
        self.funcBuf = funcBuf

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Store):
            self.SigAss = True
            if isinstance(node.value, ast.Name):
                sig = self.tree.symdict[node.value.id]
                self.SigAss = sig._name
            self.visit(node.value)
        else:
            self.getAttr(node)

    def visit_FunctionDef(self, node, *args):
        self.writeDoc(node)
        self.visit_stmt(node.body)
        self.writeline(1)


class _ConvertAlwaysDecoVisitor(_ConvertVisitor):

    def __init__(self, tree, blockBuf, funcBuf):
        _ConvertVisitor.__init__(self, tree, blockBuf)
        self.funcBuf = funcBuf

    def visit_FunctionDef(self, node, *args):
        self.writeDoc(node)
        assert self.tree.senslist
        senslist = self.tree.senslist
        senslist = sorted(list(self.manageEdges(node.body[-1], senslist)), key=lambda sig: str(sig))
        singleEdge = (len(senslist) == 1) and isinstance(senslist[0],
                                                         _WaiterList)
        self.write("%s: process (" % self.tree.name)
        if singleEdge:
            self.write(senslist[0].sig)
        else:
            for e in senslist[:-1]:
                self.write(e)
                self.write(', ')
            self.write(senslist[-1])
        self.write(") is")
        self.indent()
        self.write_declarations(node)
        self.dedent()
        self.writeline()
        self.write("begin")
        self.indent()
        if singleEdge:
            self.writeline()
            self.write("if %s then" % senslist[0]._toVHDL())
            self.indent()
        self.visit_stmt(node.body)
        self.dedent()
        if singleEdge:
            self.writeline()
            self.write("end if;")
            self.dedent()
        self.writeline()
        self.write("end process %s;" % self.tree.name)
        self.writeline(1)


def _convertInitVal(reg, init):
    pre, suf = '', ''
    if isinstance(reg, _Signal):
        tipe = inferVhdlObj(reg._init)
        if get_width(reg) is not None:
            tipe = inferVhdlObj(reg)
        if not reg._numeric:
            pre, suf = 'std_logic_vector(', ')'
    else:
        assert isinstance(reg, (intbv, bitarray))
        tipe = inferVhdlObj(reg)
    if isinstance(tipe, (vhd_vector, vhd_sfixed)) and names_of(tipe.size):
        value = init
        if isinstance(tipe, vhd_vector) and not isinstance(init, (int, float)):
            value = int(init)
        literal = tipe.literal(value)
        if isinstance(tipe, (vhd_unsigned, vhd_signed, vhd_sfixed)) or \
                not pre:
            return '%s%s%s' % (pre, literal, suf)
        return literal
    if isinstance(tipe, (vhd_boolean, vhd_std_logic)):
        v = "'1'" if init else "'0'"
    elif isinstance(tipe, vhd_unsigned):
        vhd_tipe = tipe.toStr(False)
        if abs(init) < 2 ** 31:
            v = '%sto_%s(%d, %s)%s' % (pre, vhd_tipe, init, tipe.size, suf)
        else:
            v = '%s%s\'("%s")%s' % (pre, vhd_tipe, bin(init, tipe.size), suf)
    elif isinstance(tipe, vhd_signed):
        vhd_tipe = tipe.toStr(False)
        if abs(init) < 2 ** 31:
            v = '%sto_%s(%d, %s)%s' % (pre, vhd_tipe, init, tipe.size, suf)
        else:
            v = '%s%s\'("%s")%s' % (pre, vhd_tipe, bin(init, tipe.size), suf)
    elif isinstance(tipe, vhd_sfixed):
        vhd_tipe = tipe.toStr(False)
        high = tipe.size[0]
        low = tipe.size[1]
        v = '%sc_str2f("%s", %s, %s)%s' % (pre,
                                           bin(init.internal,
                                               tipe.size[0] -
                                               tipe.size[1] + 1),
                                           high, low, suf)
    elif isinstance(tipe, vhd_vector):
        vhd_tipe = tipe.toStr(False)
        v = '%s%s\'(%s)%s' % (pre, vhd_tipe, tipe.literal(init), suf)
    else:
        assert isinstance(tipe, vhd_enum)
        v = init._toVHDL()
    return v


class _ConvertAlwaysSeqVisitor(_ConvertVisitor):

    def __init__(self, tree, blockBuf, funcBuf):
        _ConvertVisitor.__init__(self, tree, blockBuf)
        self.funcBuf = funcBuf

    def visit_FunctionDef(self, node, *args):
        self.writeDoc(node)
        assert self.tree.senslist
        senslist = self.tree.senslist
        edge = senslist[0]
        reset = self.tree.reset
        isasync = reset is not None and reset.isasync
        sigregs = self.tree.sigregs
        varregs = self.tree.varregs
        self.write("%s: process (" % self.tree.name)
        self.write(edge.sig)
        if isasync:
            self.write(', ')
            self.write(reset)
        self.write(") is")
        self.indent()
        self.write_declarations(node)
        self.dedent()
        self.writeline()
        self.write("begin")
        self.indent()
        if not isasync:
            self.writeline()
            self.write("if %s then" % edge._toVHDL())
            self.indent()
        if reset is not None:
            self.writeline()
            self.write("if (%s = '%s') then" % (reset, int(reset.active)))
            self.indent()
            sorted_names = sorted(sigregs, key=str)
            for s in sorted_names:
                self.writeline()
                self.write("%s <= %s;" % (s, _convertInitVal(s, s._init)))
            sorted_names = sorted(varregs, key=lambda v: v[0])
            for v in sorted_names:
                n, reg, init = v
                self.writeline()
                self.write("%s := %s;" % (n, _convertInitVal(reg, init)))
            self.dedent()
            self.writeline()
            if isasync:
                self.write("elsif %s then" % edge._toVHDL())
            else:
                self.write("else")
            self.indent()
        self.visit_stmt(node.body)
        self.dedent()
        if reset is not None:
            self.writeline()
            self.write("end if;")
            self.dedent()
        if not isasync:
            self.writeline()
            self.write("end if;")
            self.dedent()
        self.writeline()
        self.write("end process %s;" % self.tree.name)
        self.writeline(1)


class _ConvertFunctionVisitor(_ConvertVisitor):

    def __init__(self, tree, funcBuf):
        _ConvertVisitor.__init__(self, tree, funcBuf)
        self.returnObj = tree.returnObj
        self.returnLabel = _Label("RETURN")

    def writeOutputDeclaration(self):
        self.write(self.tree.vhd.toStr(constr=False))

    def writeInputDeclarations(self):
        endchar = ""
        for name in self.tree.argnames:
            self.write(endchar)
            endchar = ";"
            obj = self.tree.symdict[name]
            self.writeline()
            self.write_declaration(obj, name, direction="in", constr=False,
                                   endchar="")

    def visit_FunctionDef(self, node):
        self.write("function %s(" % self.tree.name)
        self.indent()
        self.writeInputDeclarations()
        self.writeline()
        self.write(") return ")
        self.writeOutputDeclaration()
        self.write(" is")
        self.write_declarations(node)
        self.dedent()
        self.writeline()
        self.write("begin")
        self.indent()
        self.visit_stmt(node.body)
        self.dedent()
        self.writeline()
        self.write("end function %s;" % self.tree.name)
        self.writeline(1)

    def visit_Return(self, node):
        self.write("return ")
        node.value.vhd = self.tree.vhd
        self.visit(node.value)
        self.write(";")


class _ConvertTaskVisitor(_ConvertVisitor):

    def __init__(self, tree, funcBuf):
        _ConvertVisitor.__init__(self, tree, funcBuf)
        self.returnLabel = _Label("RETURN")

    def writeInterfaceDeclarations(self):
        endchar = ""
        for name in self.tree.argnames:
            self.write(endchar)
            endchar = ";"
            obj = self.tree.symdict[name]
            output_port = name in self.tree.outputs
            input_port = name in self.tree.inputs
            inout_port = input_port and output_port
            direction = (inout_port and "inout") or \
                        (output_port and "out") or "in"
            self.writeline()
            self.write_declaration(obj, name, direction=direction,
                                   constr=False, endchar="")

    def visit_FunctionDef(self, node):
        self.write("procedure %s" % self.tree.name)
        if self.tree.argnames:
            self.write("(")
            self.indent()
            self.writeInterfaceDeclarations()
            self.write(")")
        self.write(" is")
        self.write_declarations(node)
        self.dedent()
        self.writeline()
        self.write("begin")
        self.indent()
        self.visit_stmt(node.body)
        self.dedent()
        self.writeline()
        self.write("end procedure %s;" % self.tree.name)
        self.writeline(1)


# type inference


def _sizeDiffers(a, b):
    """Whether a cast is needed between sizes a and b.

    With symbolic widths the cast also depends on the expressions: two
    widths equal for one instance may differ for another, and the text of
    both instances must be the same.
    """
    if int(a) != int(b):
        return True
    return bool(names_of(a, b)) and vhdl(a) != vhdl(b)


def _symbolicLiteral(form, value, size, low, high):
    """A literal of symbolic width: form % (value, width), or None.

    None when the width has no expression (the bit string is written, as
    without generics) or the value does not fit the integer argument of the
    conversion function (low <= value < high).
    """
    if not names_of(size):
        return None
    try:
        v = int(value)
    except (TypeError, ValueError):
        return None
    if not (low <= v < high):
        return None
    return form % (v, vhdl(size))


def _symbolicFixedLiteral(value, size):
    """to_sfixed(value, high, low) for symbolic bounds, or None."""
    if not names_of(size):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    # A decimal literal only when the float is exact; otherwise the caller
    # writes the exact bit string.
    if isinstance(value, int) and abs(value) >= (1 << 53):
        return None
    high, low = getattr(value, 'high', None), getattr(value, 'low', None)
    if not isinstance(value, (int, float)) and \
            (not _is_int(high) or not _is_int(low) or high - low > 53):
        return None
    if v.is_integer() and abs(v) < (1 << 31):
        text = "%d" % int(v)
    else:
        text = repr(v)
        if "e" in text and "." not in text.split("e")[0]:
            mantissa, exponent = text.split("e")
            text = "%s.0e%s" % (mantissa, exponent)
    return "to_sfixed(%s, %s, %s)" % (text, vhdl(size[0]), vhdl(size[1]))


def _resizeModes(args):
    """ The overflow and round styles of sfixba.resize(), as the
    simulation takes them: resize(high, low) the object's, resize(fmt) the
    format's, resize(high, low, maths) the given ones. Empty for
    fixed_pkg's defaults (saturate and round). """
    if len(args) == 4:
        maths = _valueOf(getattr(args[3], 'obj', None))
    elif len(args) == 3:
        maths = _valueOf(getattr(args[0], 'obj', None))
    else:
        maths = _valueOf(getattr(args[1], 'obj', None))
    if not isinstance(maths, (fixmath, sfixba)):
        return ""
    if maths.overflow == fixmath.overflows.saturate and \
            maths.rounding == fixmath.roundings.round:
        return ""
    return "%s, %s" % (
        "fixed_wrap" if maths.overflow == fixmath.overflows.wrap
        else "fixed_saturate",
        "fixed_truncate" if maths.rounding == fixmath.roundings.truncate
        else "fixed_round")


def _wideDecimal(node, conv):
    """ The signed width of a value print gives in decimal that an integer
    cannot hold, else 0: a wide Python int, or a numeric value printed
    with %d. """
    obj = _valueOf(getattr(node, 'obj', None))
    if isinstance(obj, _PyInt):
        return len(obj)
    if conv is int and _isNumeric(obj) and type(obj) is not bitarray:
        bits = _signedBits(node)
        return bits if bits > 32 else 0
    return 0


def _wrapsAtWidth(node):
    """True when an arithmetic expression node has a uintba, sintba or
    sfixba value: it wraps at the width of its operands, as numeric_std
    and fixed_pkg do, so the operands are not widened to the target first
    (an intbv does not wrap, and is)."""
    obj = getattr(node, 'obj', None)
    if isinstance(obj, _Signal):
        obj = obj._init
    return _isNumeric(obj) and type(obj) is not bitarray


def _mixesUintbaSintba(node):
    """True for a bitwise operation of a uintba with a sintba: the
    simulation reads the uintba as a sintba one bit wider, so the
    operation and its result are signed."""
    left, right = node.left.vhdOri, node.right.vhdOri
    mixed = (isinstance(left, vhd_unsigned) and
             isinstance(right, vhd_signed)) or \
        (isinstance(left, vhd_signed) and isinstance(right, vhd_unsigned))
    return mixed and not (_isRawBits(node.left) or _isRawBits(node.right))


def _isRawBits(node):
    """True when an expression node holds raw bits: a plain bitarray
    (a concat result, a ConcatSignal, or a variable or signal of that
    type), not a numeric type nor an intbv."""
    obj = getattr(node, 'obj', None)
    if isinstance(obj, _Signal):
        obj = obj._init
    return type(obj) is bitarray


class vhd_type:
    def __init__(self, size=0):
        self._name = ''
        self.size = size
        self.trunc = False
        self.from_intbv = False

    def __str__(self):
        return self._name

    def __repr__(self):
        return "%s(%s)" % (type(self).__name__, self.size)

    def maybeNegative(self):
        return False

    def inferBinaryOpCast(self, node, left, right, op):
        pass

    def _not_implemented(self, other):
        return NotImplemented


class vhd_int(vhd_type):
    MAX_SIZE = 64

    def __init__(self, size=-1):
        vhd_type.__init__(self, size)
        self._name = 'int'

    def toStr(self, constr=True):
        return "integer"

    def literal(self, value, prefixed=False):
        limit = 1 << 31
        if value >= limit or value < -limit:
            raise ToVHDLError("Not representable integer value: %d" % value)
        n = abs(int(value))
        s = str(n)
        pre, suf = '', ''
        if value < 0:
            pre, suf = '(-', ')'
        for i in range(4, 31):
            if n == (1 << i):
                s = "%s(2**%s)%s" % (pre, i, suf)
                break
            if n == (1 << i) - 1:
                s = "%s((2**%s)-1)%s" % (pre, i, suf)
                break
        else:
            s = "%s%s%s" % (pre, n, suf)

        return s

    def _direct(self, other):
        if isinstance(other, vhd_int):
            return vhd_int()
        else:
            return NotImplemented

    __add__ = __sub__ = __mul__ = __floordiv__ = __mod__ = __pow__ = _direct
    __radd__ = __rsub__ = __rmul__ = __rfloordiv__ = __rmod__ = _direct
    __rpow__ = _direct
    __truediv__ = __rtruediv = vhd_type._not_implemented
    __and__ = __rand__ = __or__ = __ror__ = vhd_type._not_implemented
    __xor__ = __rxor__ = vhd_type._not_implemented

    def __abs__(self):
        return vhd_int()

    def __pos__(self):
        return vhd_int()

    def __neg__(self):
        return vhd_int()

    def __inv__(self):
        return NotImplemented

    def maybeNegative(self):
        return True


class vhd_nat(vhd_int):
    def __init__(self, size=1):
        vhd_type.__init__(self, size)
        self._name = 'nat'

    def toStr(self, constr=True):
        return "natural"

    def literal(self, value, prefixed=False):
        limit = 1 << 31
        if value >= limit or value < 0:
            raise ToVHDLError("Not representable natural value: %d" % value)
        s = str(int(value))
        for i in range(4, 31):
            if abs(value) == 1 << i:
                s = "(2**%s)" % i
                break
            if abs(value) == (1 << i) - 1:
                s = "((2**%s)-1)" % i
                break

        return s

    def _direct(self, other):
        if isinstance(other, vhd_nat):
            return vhd_nat()
        else:
            return NotImplemented

    __add__ = __sub__ = __mul__ = __floordiv__ = __mod__ = __pow__ = _direct
    __radd__ = __rsub__ = __rmul__ = __rfloordiv__ = vhd_type._not_implemented
    __rpow__ = vhd_type._not_implemented
    __truediv__ = __rtruediv = __rmod__ = vhd_type._not_implemented
    __and__ = __rand__ = __or__ = __ror__ = vhd_type._not_implemented
    __xor__ = __rxor__ = vhd_type._not_implemented

    def __abs__(self):
        return vhd_nat()

    def __pos__(self):
        return vhd_nat()

    def __neg__(self):
        return vhd_int()

    def __inv__(self):
        return NotImplemented

    def maybeNegative(self):
        return False


class vhd_real(vhd_type):
    def __init__(self, size=-1):
        vhd_type.__init__(self, size)
        self._name = 'real'

    def toStr(self, constr=True):
        return "real"

    def literal(self, value, prefixed=False):
        return str(float(value))

    def _direct(self, other):
        if isinstance(other, (vhd_real, vhd_int)):
            return vhd_real()
        else:
            return NotImplemented

    __add__ = __sub__ = __mul__ = __truediv__ = __mod__ = __pow__ = _direct
    __radd__ = __rsub__ = __rmul__ = __rtruediv__ = __rmod__ = _direct
    __rpow__ = _direct
    __floordiv__ = __floordiv = _direct
    __and__ = __rand__ = __or__ = __ror__ = vhd_type._not_implemented
    __xor__ = __rxor__ = vhd_type._not_implemented

    def __abs__(self):
        return vhd_real()

    def __pos__(self):
        return vhd_real()

    def __neg__(self):
        return vhd_real()

    def __inv__(self):
        return NotImplemented

    def maybeNegative(self):
        return True


class vhd_physical(vhd_type):
    def __init__(self):
        vhd_type.__init__(self)
        self._name = 'physical'

    def _direct(self, other):
        if isinstance(other, type(self)):
            return copy(self)
        else:
            return NotImplemented

    def _physical(self, other):
        if isinstance(other, (type(self), vhd_int, vhd_real)):
            return copy(self)
        else:
            return NotImplemented

    __add__ = __sub__ = __radd__ = __rsub__ = _physical
    __mul__ = __rmul__ = __floordiv__ = __truediv__ = __mod__ = _physical
    __pow__ = __rpow__ = vhd_type._not_implemented
    __rfloordiv__ = __rtruediv = __rmod__ = vhd_type._not_implemented
    __and__ = __rand__ = __or__ = __ror__ = vhd_type._not_implemented
    __xor__ = __rxor__ = vhd_type._not_implemented

    def __abs__(self):
        return copy(self)

    def __pos__(self):
        return copy(self)

    def __neg__(self):
        return copy(self)

    def __inv__(self):
        return NotImplemented

    def maybeNegative(self):
        return True


class vhd_time(vhd_physical):
    def __init__(self):
        vhd_type.__init__(self)
        self._name = "time"

    def toStr(self, constr=True):
        return "time"


class vhd_string(vhd_type):
    def __init__(self):
        vhd_type.__init__(self)
        self._name = 'string'


class vhd_enum(vhd_type):
    def __init__(self, tipe):
        vhd_type.__init__(self)
        self._type = tipe
        self._name = f"enum_{tipe._name}"

    def literal(self, value, prefixed=False):
        return str(value)

    def toStr(self, constr=True):
        if constr:
            return self._type._toVHDL()
        else:
            return self._type._name


class vhd_std_logic(vhd_type):
    def __init__(self, size=0):
        vhd_type.__init__(self)
        self.size = 1
        self._name = "std_logic"

    def toStr(self, constr=True):
        return 'std_logic'

    def literal(self, value, prefixed=False):
        if isinstance(value, (intbv, uintba)):
            value = value[0]
        s = str(int(bool(value)))

        return "'%s'" % s

    def _logical(self, other):
        if isinstance(other, (vhd_std_logic, vhd_boolean)):
            return vhd_std_logic()
        else:
            return NotImplemented

    __add__ = __sub__ = __mul__ = __floordiv__ = __truediv__ = \
        vhd_type._not_implemented
    __mod__ = vhd_type._not_implemented
    __radd__ = __rsub__ = __rmul__ = __rfloordiv__ = vhd_type._not_implemented
    __rtruediv__ = __rmod__ = vhd_type._not_implemented
    __and__ = __rand__ = __or__ = __ror__ = _logical
    __xor__ = __rxor__ = _logical

    def __abs__(self):
        return NotImplemented

    def __pos__(self):
        return NotImplemented

    def __neg__(self):
        return NotImplemented

    def __inv__(self):
        return self


class vhd_boolean(vhd_type):
    def __init__(self, size=0):
        vhd_type.__init__(self)
        self.size = 1

    def literal(self, value, prefixed=False):
        return "%s" % bool(value)

    def toStr(self, constr=True):
        return 'boolean'

    def _logical(self, other):
        if isinstance(other, vhd_boolean):
            return vhd_boolean()
        else:
            return NotImplemented

    __add__ = __sub__ = __mul__ = __floordiv__ = __truediv__ = \
        vhd_type._not_implemented
    __mod__ = vhd_type._not_implemented
    __radd__ = __rsub__ = __rmul__ = __rfloordiv__ = \
        vhd_type._not_implemented
    __rtruediv__ = __rmod__ = vhd_type._not_implemented
    __and__ = __rand__ = __or__ = __ror__ = _logical
    __xor__ = __rxor__ = _logical

    def __abs__(self):
        return NotImplemented

    def __pos__(self):
        return NotImplemented

    def __neg__(self):
        return NotImplemented

    def __inv__(self):
        return self


class vhd_vector(vhd_type):
    def __init__(self, size: int | tuple = 0):
        vhd_type.__init__(self, size)
        self._name = 'std_logic_vector_%s' % size

    def toStr(self, constr=True):
        if constr:
            return "std_logic_vector(%s downto 0)" % vhdl(self.size - 1)
        else:
            return "std_logic_vector"

    def _logical(self, other):
        if isinstance(other, vhd_int):
            result = copy(self)
        elif isinstance(other, vhd_vector):
            high = max(other.size, self.size)
            result = type(self)(high)
        else:
            return NotImplemented
        result.trunc = True
        return result

    def literal(self, value, prefixed=False):
        if value is None:
            return "(others => 'Z')"
        symbolic = _symbolicLiteral("std_logic_vector(to_unsigned(%s, %s))",
                                    value, self.size, 0, 1 << 31)
        if symbolic is not None:
            return symbolic
        else:
            if isinstance(value, int):
                value = bitarray(value, self.size, 0)
            return '"%s"' % str(value)

    __add__ = __sub__ = __mul__ = __floordiv__ = vhd_type._not_implemented
    __truediv__ = __mod__ = vhd_type._not_implemented
    __radd__ = __rsub__ = __rmul__ = __rfloordiv__ = vhd_type._not_implemented
    __rtruediv__ = __rmod__ = vhd_type._not_implemented
    __and__ = __or__ = __xor__ = _logical
    __rand__ = __ror__ = __rxor__ = vhd_type._not_implemented

    def __abs__(self):
        return NotImplemented

    def __pos__(self):
        return NotImplemented

    def __neg__(self):
        return NotImplemented

    def __inv__(self):
        return self

    def __len__(self):
        if self.size is None:
            return 0
        return self.size

    @staticmethod
    def inferBinaryOpCast(node, left, right, op):
        if _wrapsAtWidth(node):
            # the result is cast to the target after the operation
            return
        ns, os = node.vhd.size, node.vhdOri.size
        if type(ns) is tuple:
            ns = ns[0] + 1
        ds = ns - os
        if ds > 0:
            if isinstance(left.vhd, vhd_vector) and \
                    isinstance(right.vhd, vhd_vector):
                if isinstance(op, (ast.Add, ast.Sub)):
                    left.vhd.size = ns
                    # in general, resize right also
                    # for a simple name, resizing is not necessary
                    if not isinstance(right, ast.Name):
                        right.vhd.size = ns
                    node.vhdOri.size = ns
                elif isinstance(op, ast.Mod):
                    right.vhd.size = ns
                    node.vhdOri.size = ns
                elif isinstance(op, ast.FloorDiv):
                    left.vhd.size = ns
                    node.vhdOri.size = ns
                elif isinstance(op, ast.Mult):
                    left.vhd.size += ds
                    node.vhdOri.size = ns
                else:
                    raise ToVHDLError(_error.NotSupported,
                                      "unexpected op %s" % op)
            elif isinstance(left.vhd, vhd_vector) and \
                    isinstance(right.vhd, vhd_int):
                if isinstance(op, (ast.Add, ast.Sub, ast.Mod, ast.FloorDiv)):
                    left.vhd.size = ns
                    node.vhdOri.size = ns
                elif isinstance(op, ast.Mult):
                    left.vhd.size += ds
                    node.vhdOri.size = 2 * left.vhd.size
                else:
                    raise ToVHDLError(_error.NotSupported,
                                      "unexpected op %s" % op)
            elif isinstance(left.vhd, vhd_int) and \
                    isinstance(right.vhd, vhd_vector):
                if isinstance(op, (ast.Add, ast.Sub, ast.Mod, ast.FloorDiv)):
                    right.vhd.size = ns
                    node.vhdOri.size = ns
                elif isinstance(op, ast.Mult):
                    node.vhdOri.size = 2 * right.vhd.size
                else:
                    raise ToVHDLError(_error.NotSupported,
                                      "unexpected op %s" % op)

    @staticmethod
    def inferShiftOpCast(node, left, right, op):
        if _wrapsAtWidth(node):
            return
        ns, os = node.vhd.size, node.vhdOri.size
        ds = ns - os
        if ds > 0:
            left.vhd.size = ns
            node.vhdOri.size = ns


class vhd_unsigned(vhd_vector):
    def __init__(self, size=0):
        vhd_type.__init__(self, size)
        self._name = 'unsigned_%s' % size

    def literal(self, value, prefixed=True):
        if value is None:
            return "(others => 'Z')"
        symbolic = _symbolicLiteral("to_unsigned(%s, %s)", value, self.size,
                                    0, 1 << 31)
        if symbolic is not None:
            return symbolic
        elif prefixed:
            return 'unsigned\'("%s")' % bin(value, self.size)
        else:
            return '"%s"' % bin(value, self.size)

    def toStr(self, constr=True):
        if constr:
            return "unsigned(%s downto 0)" % vhdl(self.size - 1)
        else:
            return "unsigned"

    def __add__(self, other):
        if isinstance(other, vhd_nat):
            return copy(self)
        elif isinstance(other, vhd_int):
            return vhd_signed(self.size)
        elif isinstance(other, vhd_unsigned):
            return vhd_unsigned(max(self.size, other.size))
        else:
            return NotImplemented

    def __radd__(self, other):
        if isinstance(other, vhd_nat):
            return copy(self)
        elif isinstance(other, vhd_int):
            return vhd_signed(self.size)
        else:
            return NotImplemented

    def __sub__(self, other):
        if isinstance(other, vhd_nat):
            return copy(self)
        elif isinstance(other, vhd_int):
            return vhd_signed(self.size)
        elif isinstance(other, vhd_unsigned):
            return vhd_unsigned(max(self.size, other.size))
        else:
            return NotImplemented

    def __rsub__(self, other):
        if isinstance(other, vhd_nat):
            return copy(self)
        elif isinstance(other, vhd_int):
            return vhd_signed(self.size)
        else:
            return NotImplemented

    def __mul__(self, other):
        if isinstance(other, vhd_nat):
            return vhd_unsigned(2 * self.size)
        elif isinstance(other, vhd_int):
            return vhd_signed(2 * self.size)
        elif isinstance(other, vhd_unsigned):
            return vhd_unsigned(self.size + other.size)
        else:
            return NotImplemented

    def __rmul__(self, other):
        if isinstance(other, vhd_nat):
            return vhd_unsigned(2 * self.size)
        elif isinstance(other, vhd_int):
            return vhd_signed(2 * self.size)
        else:
            return NotImplemented

    def __floordiv__(self, other):
        if isinstance(other, vhd_nat):
            return copy(self)
        elif isinstance(other, vhd_int):
            return vhd_signed(self.size)
        elif isinstance(other, vhd_unsigned):
            return copy(self)
        else:
            return NotImplemented

    def __rfloordiv__(self, other):
        if isinstance(other, vhd_nat):
            return copy(self)
        elif isinstance(other, vhd_int):
            return vhd_signed(self.size)
        else:
            return NotImplemented

    __truediv__ = __rtruediv__ = vhd_type._not_implemented

    def __mod__(self, other):
        if isinstance(other, vhd_nat):
            return copy(self)
        elif isinstance(other, vhd_int):
            return vhd_signed(self.size)
        elif isinstance(other, vhd_unsigned):
            return copy(other)
        else:
            return NotImplemented

    def __rmod__(self, other):
        if isinstance(other, vhd_nat):
            return copy(self)
        elif isinstance(other, vhd_int):
            return vhd_signed(self.size)
        else:
            return NotImplemented

    def __abs__(self):
        return NotImplemented

    def __pos__(self):
        return copy(self)

    def __neg__(self):
        return vhd_signed(self.size + 1)


class vhd_signed(vhd_vector):
    def __init__(self, size=0):
        vhd_type.__init__(self, size)
        self._name = 'signed_%s' % size

    def literal(self, value, prefixed=True):
        if value is None:
            return "(others => 'Z')"
        symbolic = _symbolicLiteral("to_signed(%s, %s)", value, self.size,
                                    -(1 << 31), 1 << 31)
        if symbolic is not None:
            return symbolic
        elif prefixed:
            return 'signed\'("%s")' % bin(value, self.size)
        else:
            return '"%s"' % bin(value, self.size)

    def toStr(self, constr=True):
        if constr:
            return "signed(%s downto 0)" % vhdl(self.size - 1)
        else:
            return "signed"

    def __add__(self, other):
        if isinstance(other, vhd_int):
            return copy(self)
        elif isinstance(other, vhd_signed):
            return vhd_signed(max(self.size, other.size))
        else:
            return NotImplemented

    def __radd__(self, other):
        if isinstance(other, vhd_int):
            return copy(self)
        else:
            return NotImplemented

    def __sub__(self, other):
        if isinstance(other, vhd_int):
            return copy(self)
        elif isinstance(other, vhd_signed):
            return vhd_signed(max(self.size, other.size))
        else:
            return NotImplemented

    def __rsub__(self, other):
        if isinstance(other, vhd_int):
            return copy(self)
        else:
            return NotImplemented

    def __mul__(self, other):
        if isinstance(other, vhd_int):
            return vhd_signed(2 * self.size)
        elif isinstance(other, vhd_signed):
            return vhd_signed(self.size + other.size)
        else:
            return NotImplemented

    def __rmul__(self, other):
        if isinstance(other, vhd_int):
            return vhd_signed(2 * self.size)
        else:
            return NotImplemented

    def __floordiv__(self, other):
        if isinstance(other, vhd_int):
            return copy(self)
        elif isinstance(other, vhd_signed):
            return copy(self)
        else:
            return NotImplemented

    def __rfloordiv__(self, other):
        if isinstance(other, vhd_int):
            return copy(self)
        else:
            return NotImplemented

    __truediv__ = __rtruediv__ = vhd_type._not_implemented

    def __mod__(self, other):
        if isinstance(other, vhd_int):
            return copy(self)
        elif isinstance(other, vhd_signed):
            return copy(other)
        else:
            return NotImplemented

    def __rmod__(self, other):
        if isinstance(other, vhd_int):
            return copy(self)
        else:
            return NotImplemented

    def __abs__(self):
        return copy(self)

    def __pos__(self):
        return copy(self)

    def __neg__(self):
        return copy(self)

    def maybeNegative(self):
        return True


class vhd_sfixed(vhd_type):
    def __init__(self, size=(0, 0),
                 fixed_wrap=False, fixed_truncate=False, guard_bits=3):
        # The initial values are based on the Vhdl Fixed Point standard.
        vhd_type.__init__(self, size)
        if size[0] < 0:
            high = "n%d" % (-size[0])
        elif size[0] > 0:
            high = "p%d" % (size[0])
        else:
            high = "0"

        if size[1] < 0:
            low = "n%d" % (-size[1])
        elif size[1] > 0:
            low = "p%d" % (size[1])
        else:
            low = "0"

        self._name = "sfixed_%s_%s" % (high, low)
        self.overflow = "fixed_wrap" if fixed_wrap else "fixed_saturate"
        self.rounding = "fixed_truncate" if fixed_truncate else "fixed_round"
        self._guard_bits = guard_bits

    def literal(self, value, prefixed=True):
        if value is None:
            return "(others => 'Z')"
        symbolic = _symbolicFixedLiteral(value, self.size)
        if symbolic is not None:
            return symbolic
        elif prefixed:
            return 'c_str2f("%s", %s, %s)' % \
                (bin(sfixba(value, self.size[0] + 1,
                            self.size[1]).scalb(-self.size[1]),
                     self.size[0] - self.size[1] + 1),
                 self.size[0], self.size[1])
        else:
            return '"%s"' % bin(sfixba(value, self.size[0] + 1, self.size[1]).scalb(-self.size[1]),
                                self.size[0] - self.size[1] + 1)

    def toStr(self, constr=True):
        if constr:
            return "sfixed(%s downto %s)" % (vhdl(self.size[0]),
                                             vhdl(self.size[1]))
        else:
            return "sfixed"

    def __add__(self, other):
        if isinstance(other, (vhd_int, vhd_real)):
            return vhd_sfixed((self.size[0] + 1, self.size[1]))
        elif isinstance(other, vhd_vector):
            return vhd_sfixed((max(self.size[0], other.size - 1) + 1,
                               self.size[1]))
        elif isinstance(other, vhd_sfixed):
            return vhd_sfixed((max(self.size[0], other.size[0]) + 1,
                               min(self.size[1], other.size[1])))
        else:
            return NotImplemented

    __radd__ = __add__

    def __sub__(self, other):
        if isinstance(other, (vhd_int, vhd_real)):
            return vhd_sfixed((self.size[0] + 1, self.size[1]))
        elif isinstance(other, vhd_vector):
            return vhd_sfixed((max(self.size[0], other.size - 1) + 1,
                               self.size[1]))
        elif isinstance(other, vhd_sfixed):
            return vhd_sfixed((max(self.size[0], other.size[0]) + 1,
                               min(self.size[1], other.size[1])))
        else:
            return NotImplemented

    __rsub__ = __sub__

    def __mul__(self, other):
        if isinstance(other, (vhd_int, vhd_real)):
            return vhd_sfixed((2 * self.size[0] + 1, 2 * self.size[1]))
        elif isinstance(other, vhd_vector):
            return vhd_sfixed((self.size[0] + other.size - 1, self.size[1]))
        elif isinstance(other, vhd_sfixed):
            return vhd_sfixed((self.size[0] + other.size[0] + 1,
                               self.size[1] + other.size[1]))
        else:
            return NotImplemented

    __rmul__ = __mul__

    def __floordiv__(self, other):
        if isinstance(other, (vhd_int, vhd_real)):
            return vhd_sfixed((self.size[0] - self.size[1] + 1,
                               self.size[1] - self.size[0]))
        elif isinstance(other, vhd_vector):
            return vhd_sfixed((self.size[0] + 1,
                               self.size[1] - other.size + 1))
        elif isinstance(other, vhd_sfixed):
            return vhd_sfixed((self.size[0] - other.size[1] + 1,
                               self.size[1] - other.size[0]))
        else:
            return NotImplemented

    __rfloordiv__ = __floordiv__

    def __truediv__(self, other):
        if isinstance(other, (vhd_int, vhd_real)):
            return vhd_sfixed((self.size[0] + 1,
                               self.size[1] - self.size[0]))
        elif isinstance(other, vhd_vector):
            return vhd_sfixed((self.size[0] + 1,
                               self.size[1] - other.size + 1))
        elif isinstance(other, vhd_sfixed):
            return vhd_sfixed((self.size[0] - other.size[1] + 1,
                               self.size[1] - other.size[0]))
        else:
            return NotImplemented

    __rtruediv__ = __truediv__

    def __mod__(self, other):
        if isinstance(other, (vhd_int, vhd_real)):
            return vhd_sfixed((self.size[0], min(self.size[1], 0)))
        elif isinstance(other, vhd_vector):
            return vhd_sfixed((other.size - 1,
                               min(self.size[1], 0)))
        elif isinstance(other, vhd_sfixed):
            return vhd_sfixed((other.size[0],
                               min(self.size[1], other.size[1])))
        else:
            return NotImplemented

    __rmod__ = __mod__

    def _logical(self, other):
        high = None
        low = None
        if isinstance(other, vhd_unsigned):
            high = max(other.size - 1, self.size[0])
            low = min(0, self.size[1])
        elif isinstance(other, vhd_signed):
            high = max(other.size - 1, self.size[0])
            low = min(0, self.size[1])
        elif isinstance(other, vhd_sfixed):
            high = max(other.size[0], self.size[0])
            low = min(other.size[1], self.size[1])
        else:
            return NotImplemented
        result = vhd_sfixed((high, low))
        self.trunc = True
        other.trunc = True
        result.trunc = True
        return result

    __and__ = __or__ = __xor__ = _logical
    __rand__ = __ror__ = __rxor__ = _logical

    def __abs__(self):
        return vhd_sfixed((self.size[0] + 1, self.size[1]))

    def __pos__(self):
        return self

    def __neg__(self):
        return vhd_sfixed((self.size[0] + 1, self.size[1]))

    def __inv__(self):
        return copy(self)

    def maybeNegative(self):
        return True

    def __len__(self):
        if self.size is None:
            return 0
        elif type(self.size) is tuple:
            return self.size[0] - self.size[1] + 1
        return self.size

    @staticmethod
    def inferBinaryOpCast(node, left, right, op):
        ns_low = os_low = 0
        ns_high, os_high = node.vhd.size, node.vhdOri.size
        if type(ns_high) is tuple:
            ns_low = ns_high[1]
            ns_high = ns_high[0]
        if type(os_high) is tuple:
            os_low = os_high[1]
            os_high = os_high[0]
        ds_high = ns_high - os_high
        ds_low = ns_low - os_low
        if ds_high <= 0:
            ds_high = 0
            ns_high = os_high
        if ds_low >= 0:
            ds_low = 0
            ns_low = os_low
        if isinstance(left.vhd, vhd_sfixed):
            if isinstance(right.vhd, vhd_sfixed):
                pass
            elif isinstance(right.vhd, (vhd_int, vhd_real)):
                if isinstance(op, (ast.Add, ast.Sub)):
                    left.vhd.size = (ns_high - 1, ns_low)
                elif isinstance(op, ast.FloorDiv):
                    # t_floordiv reads the number in the sfixed's own
                    # format, as the simulation does
                    pass
                elif isinstance(op, (ast.Mod, ast.Div)):
                    left.vhd.size = (ns_high, ns_low)
                elif isinstance(op, ast.Mult):
                    left.vhd.size = (left.vhd.size[0] + ds_high,
                                     left.vhd.size[1] + ds_low)
                else:
                    raise ToVHDLError(_error.NotSupported,
                                      "unexpected op %s" % op)
            else:
                raise AssertionError("unexpected operand %s" % right.vhd)
        elif isinstance(right.vhd, vhd_sfixed):
            if isinstance(left.vhd, (vhd_int, vhd_real)):
                if isinstance(op, (ast.Add, ast.Sub)):
                    right.vhd.size = (ns_high - 1, ns_low)
                elif isinstance(op, ast.FloorDiv):
                    # t_floordiv reads the number in the sfixed's own
                    # format, as the simulation does
                    pass
                elif isinstance(op, (ast.Mod, ast.Div)):
                    right.vhd.size = (ns_high, ns_low)
                elif isinstance(op, ast.Mult):
                    right.vhd.size = (right.vhd.size[0] + ds_high,
                                      right.vhd.size[1] + ds_low)
                else:
                    raise ToVHDLError(_error.NotSupported,
                                      "unexpected op %s" % op)
            else:
                raise ToVHDLError(_error.NotSupported,
                                  "unexpected operand %s for %s" %
                                  (op, left.vhd))
        if isinstance(op, ast.Add):
            node.vhdOri = left.vhd + right.vhd
        elif isinstance(op, ast.Sub):
            node.vhdOri = left.vhd - right.vhd
        elif isinstance(op, ast.Mult):
            node.vhdOri = left.vhd * right.vhd
        elif isinstance(op, ast.FloorDiv):
            node.vhdOri = left.vhd // right.vhd
        elif isinstance(op, ast.Div):
            node.vhdOri = left.vhd / right.vhd
        elif isinstance(op, ast.Mod):
            node.vhdOri = left.vhd % right.vhd
        elif isinstance(op, ast.Pow):
            node.vhdOri = left.vhd ** right.vhd
        else:
            raise ToVHDLError(_error.NotSupported, "Unknown op %s" % op)

    @staticmethod
    def inferShiftOpCast(node, left, right, op):
        ns, os = node.vhd.size, node.vhdOri.size
        ds_high = ns[0] - os[0]
        ds_low = ns[1] - os[1]
        if ds_high > 0:
            left_high = ns[0]
        else:
            left_high = left.vhd.size[0]
        if ds_low < 0:
            left_low = ns[1]
        else:
            left_low = left.vhd.size[1]
        left.vhd.size = (left_high, left_low)
        node.vhdOri.size = (left_high, left_low)


class vhd_array:
    def __init__(self, length, tipe, open_list=False):
        # An element of symbolic width (generics), or a list a child takes
        # as an open-element port, gives an array type with an open
        # element, shared by every width (VHDL-2008); its signals give the
        # element range (see subtype).
        self.open_element = isinstance(tipe, (vhd_vector, vhd_sfixed)) and \
            (bool(names_of(tipe.size)) or open_list)
        if self.open_element:
            self._name = "t_array_%s_%s" % (length, tipe.toStr(False))
        else:
            self._name = "t_array_%s_%s" % (length, tipe)
        self.high = length - 1
        self.type = tipe

    def subtype(self):
        """The subtype of a signal of this type (element range if open)."""
        if not self.open_element:
            return self._name
        element = self.type.toStr(True)
        return "%s(open)%s" % (self._name, element[element.index("("):])

    def literal(self, values, prefixed=False):
        return [self.type.literal(value, prefixed) for value in values]

    def toStr(self, constr=True):
        if constr:
            t = self.type
            if isinstance(t, vhd_enum) or self.open_element:
                return "type %s is array(0 to %s) of %s" % \
                    (self._name, self.high, self.type.toStr(False))
            else:
                return "type %s is array(0 to %s) of %s" % \
                    (self._name, self.high, self.type.toStr(True))
        else:
            return self._name

    def maybeNegative(self):
        return self.type.maybeNegative()


class _loopInt(int):
    pass


def inferVhdlClass(obj):
    vhd = None
    if (isinstance(obj, _Signal) and obj._type is intbv) or \
            isinstance(obj, intbv):
        if obj.min is None or obj.min < 0:
            vhd = vhd_signed
        else:
            vhd = vhd_unsigned
    elif (isinstance(obj, _Signal) and _isNumericType(obj._type)) or \
            _isNumeric(obj):
        if isinstance(obj, _Signal):
            if isinstance(obj, _TristateSignal):
                obj = obj._orival
            elif isinstance(obj, _TristateDriver):
                obj = obj._sig._orival
            else:
                obj = obj._init
        if isinstance(obj, uintba):
            vhd = vhd_unsigned
        elif isinstance(obj, sintba):
            vhd = vhd_signed
        elif isinstance(obj, sfixba):
            vhd = vhd_sfixed
        elif _isNumeric(obj):
            vhd = vhd_vector
    elif (isinstance(obj, _Signal) and obj._type is bool) or \
            isinstance(obj, bool):
        vhd = vhd_std_logic
    elif (isinstance(obj, _Signal) and isinstance(obj._init, EnumItemType)) or \
            isinstance(obj, EnumItemType):
        vhd = vhd_enum
    elif isinstance(obj, int):
        if obj >= 0:
            vhd = vhd_nat
        else:
            vhd = vhd_int
    elif isinstance(obj, float):
        vhd = vhd_real
    elif isinstance(obj, (_MemInfo, _RomInfo, _Rom)):
        vhd = vhd_array
    elif isinstance(obj, slice):
        vhd = vhd_slice
    return vhd


def inferVhdlObj(obj):
    vhd = inferVhdlClass(obj)
    if vhd is None:
        return vhd
    elif issubclass(vhd, (vhd_unsigned, vhd_signed)):
        sizes = get_width(obj)
        vhd = vhd(size=sizes[0] if sizes else len(obj))
        if (isinstance(obj, _Signal) and obj._type is intbv) or \
                isinstance(obj, intbv):
            vhd.from_intbv = True
    elif issubclass(vhd, vhd_sfixed):
        high = getattr(obj, 'high', False)
        low = getattr(obj, 'low', False)
        sizes = get_width(obj)
        if sizes and len(sizes) == 2:
            high, low = sizes
        # vhd_sfixed represents the vhdl element, so the sizes are
        # represented in the same format.
        fixed_truncate = getattr(obj, 'rounding', fixmath.roundings.round)
        fixed_wrap = getattr(obj, 'overflow', fixmath.overflows.saturate)
        fixed_guard_bits = getattr(obj, 'guard_bits', 3)

        vhd = vhd_sfixed(size=(high - 1, low),
                         fixed_truncate=
                         fixed_truncate == fixmath.roundings.truncate,
                         fixed_wrap=
                         fixed_wrap == fixmath.overflows.wrap,
                         guard_bits=
                         fixed_guard_bits
                         )
    elif issubclass(vhd, vhd_vector):
        low = getattr(obj, 'low', None)
        if low is not None and low < 0:
            raise ToVHDLError("Vector low cannot be negative")
        sizes = get_width(obj)
        vhd = vhd_vector(size=sizes[0] if sizes else len(obj))
    elif issubclass(vhd, vhd_std_logic):
        vhd = vhd()
    elif issubclass(vhd, vhd_enum):
        if isinstance(obj, _Signal):
            tipe = obj._val._type
        else:
            tipe = obj._type
        vhd = vhd(tipe)
    elif issubclass(vhd, (vhd_int, vhd_real)):
        vhd = vhd()
    elif issubclass(vhd, vhd_array):
        vhd = vhd(obj.depth, inferVhdlObj(obj.elObj),
                  is_open_list(getattr(obj, 'mem', None)))
    elif issubclass(vhd, vhd_slice):
        vhd = vhd(obj.start, obj.stop)
    else:
        raise ToVHDLError('Unknown Type: %s' % vhd)
    return vhd


def maybeNegative(vhd):
    return vhd.maybeNegative()


class _AnnotateTypesVisitor(ast.NodeVisitor, _ConversionMixin):

    def __init__(self, tree):
        self.tree = tree

    def visit_FunctionDef(self, node):
        # don't visit arguments and decorators
        for stmt in node.body:
            self.visit(stmt)

    def visit_Attribute(self, node):
        self.generic_visit(node)
        if node.attr == 'min':
            if isinstance(node.value.vhd, (vhd_signed, vhd_sfixed)):
                node.vhd = vhd_int(-1)
            else:
                node.vhd = vhd_nat(0)
        elif node.attr == 'max':
            node.vhd = vhd_nat(1)
        elif node.attr in ('high', 'low'):
            node.vhd = vhd_int(-1)
        elif node.attr == 'is_signed':
            node.vhd = vhd_boolean()
        elif isinstance(node.value.vhd, vhd_array):
            node.vhd = copy(node.value.vhd.type)
        elif node.value.vhd is None:
            if not hasattr(node, 'obj'):
                self.raiseError(node, _error.UnsupportedAttribute,
                                "Attribute: %s" % node.attr)
            if isinstance(node.obj, EnumItemType):
                node.vhd = vhd_enum(node.obj)
                if node.attr.lower() in self.tree.vardict:
                    self.raiseError(node, _error.ShadowingEnum,
                                    f"Label: {node.attr}")
                elif node.attr.lower() in self.tree.sigdict:
                    self.raiseError(node, _error.ShadowingEnum,
                                    f"Label: {node.attr}")
                elif not check_correct_identifier(node.attr):
                    self.raiseError(node, _error.ReservedWord,
                                    f"Enumeration label: {node.attr}")
        else:
            node.vhd = copy(node.value.vhd)
        node.vhdOri = copy(node.vhd)

    def visit_Assign(self, node):
        self.generic_visit(node)
        # f[:] = x copies x's bits into f. When x is an sfixba of f's own
        # format, its bits are its value in that format: type the target
        # with the format, so no cast reinterprets them as an integer.
        for target in node.targets:
            if isinstance(target, ast.Subscript) and \
                    isinstance(target.slice, ast.Slice) and \
                    target.slice.lower is None and \
                    target.slice.upper is None and \
                    isinstance(getattr(target.value, 'vhd', None),
                               vhd_sfixed) and \
                    isinstance(getattr(node.value, 'vhd', None),
                               vhd_sfixed) and \
                    tuple(node.value.vhd.size) == \
                    tuple(target.value.vhd.size):
                target.vhd = copy(target.value.vhd)
                target.vhdOri = copy(target.vhd)

    def visit_Assert(self, node):
        self.visit(node.test)
        node.test.vhd = vhd_boolean()
        if isinstance(node.msg, ast.JoinedStr):
            self.visit(node.msg)
            node.msg.vhd = vhd_string()
        elif isinstance(node.msg, ast.Constant):
            self.visit(node.msg)
            node.msg.vhd = vhd_string()

    def visit_AugAssign(self, node):
        self.visit(node.target)
        self.visit(node.value)
        node.left, node.right = node.target, node.value
        if isinstance(node.op, (ast.BitOr, ast.BitAnd, ast.BitXor)):
            self.inferBitOpType(node)
        elif isinstance(node.op, (ast.RShift, ast.LShift)):
            self.inferShiftType(node)
        else:
            self.inferBinOpType(node)
        node.vhd = copy(node.target.vhdOri)

    def visit_Call(self, node):
        if hasattr(node, 'forced'):
            for arg in node.args:
                self.visit(arg)
            node.vhd = node.vhdOri = None
            return
        fn = node.func
        # assert isinstance(fn, astNode.Name)
        f = self.getObj(fn)
        node.vhd = inferVhdlObj(node.obj)
        self.generic_visit(node)
        if f is concat:
            s = 0
            for a in node.args:
                if _isStr(a):
                    a.vhd = vhd_unsigned(a.vhd.size)
                elif isinstance(a.vhd, vhd_signed):
                    a.vhd = vhd_unsigned(a.vhd.size)
                elif isinstance(a.vhd, vhd_sfixed):
                    # the bits of an sfixba, not its value
                    a.vhd = vhd_unsigned(a.vhd.size[0] - a.vhd.size[1] + 1)
                    a.bitsOf = True
                elif type(a.vhd) is vhd_vector:
                    # raw bits (std_logic_vector), e.g. a ConcatSignal
                    a.vhd = vhd_unsigned(a.vhd.size)
                s += a.vhd.size
            if isinstance(node.obj, sfixba):
                # an sfixba first gives an sfixba: the bits read as an
                # sfixed with no fraction
                node.vhd = vhd_sfixed((s - 1, 0))
                node.fixedBits = s
            else:
                node.vhd = vhd_unsigned(s)
                # raw bits: a signed target reads them as two's complement
                node.rawConcat = type(node.obj) is bitarray
        elif f is bool:
            node.vhd = vhd_boolean()
        elif f is int and getattr(node, 'wideInt', False):
            node.vhd = vhd_signed(len(node.obj))
            node.args[0].vhd = vhd_signed(len(node.obj))
        elif f in (int, ord):
            node.vhd = vhd_int()
            node.args[0].vhd = vhd_int()
        elif f is float:
            node.vhd = vhd_real()
            node.args[0].vhd = vhd_real()
        elif f in (intbv, modbv):
            node.vhd = vhd_int()
        elif f in numeric_types:
            node.vhd = inferVhdlObj(node.obj)
            if isinstance(node.vhd, vhd_sfixed):
                self.tree.hasFixedPoint = True
        elif f is len:
            node.vhd = vhd_int()
        elif f is now:
            node.vhd = vhd_nat()
        elif f in raw_bits_methods:
            # raw bits: a std_logic_vector of the width of the result
            node.vhd = vhd_vector(len(node.obj))
        elif f in to_signed_methods or f in to_unsigned_methods:
            node.vhd = inferVhdlObj(node.obj)
        elif f == intbv.signed:
            # note equality comparison; this comes from a getattr
            node.vhd = vhd_signed(fn.value.vhd.size)
        elif hasattr(node, 'tree'):
            v = _AnnotateTypesVisitor(node.tree)
            v.visit(node.tree)
            node.vhd = node.tree.vhd = inferVhdlObj(node.tree.returnObj)
        node.vhdOri = copy(node.vhd)

    def inferCompareType(self, node, left, right):
        attributes = ('max', 'min')
        l = left.vhd
        r = right.vhd

        # Case for the in operator
        if isinstance(r, vhd_array):
            r = r.type

        if isinstance(l, vhd_sfixed):
            if isinstance(r, vhd_signed):
                r = vhd_sfixed((r.size - 1, 0))
            elif isinstance(r, vhd_unsigned):
                r = vhd_sfixed((r.size, 0))
            elif isinstance(r, vhd_sfixed):
                pass
            elif isinstance(r, vhd_vector):
                if len(l) != len(r):
                    self.raiseError(node, _error.InconsistentType,
                                    "Vector cannot be compared to an sfixed with different size")
                else:
                    l = vhd_vector(r.size)
            elif isinstance(r, vhd_real) and isinstance(right, ast.Constant):
                value = sfixba(right.value)
                r = vhd_sfixed((value.high, value.low))
            elif isinstance(r, vhd_int):
                if isinstance(right, ast.Constant):
                    r = vhd_sfixed((sintba(right.value).high, 0))
                else:
                    r = vhd_sfixed((r.MAX_SIZE, 0))

            if isinstance(l, vhd_sfixed) and isinstance(r, vhd_sfixed):
                high = l.size[0]
                r_high = r.size[0]
                low = l.size[1]
                r_low = r.size[1]

                if r_high > high:
                    high = r_high
                if r_low < low:
                    low = r_low
                l = vhd_sfixed((high, low))
                r = vhd_sfixed((high, low))

        elif isinstance(r, vhd_sfixed):
            if isinstance(l, vhd_signed):
                l = vhd_sfixed((l.size - 1, 0))
            elif isinstance(l, vhd_unsigned):
                l = vhd_sfixed((l.size, 0))
            elif isinstance(l, vhd_sfixed):
                pass
            elif isinstance(l, vhd_vector):
                if len(l) != len(r):
                    self.raiseError(node, _error.InconsistentType,
                                    "Vector cannot be compared to an sfixed with different size")
                else:
                    r = vhd_vector(l.size)
            elif isinstance(l, vhd_real) and isinstance(left, ast.Constant):
                value = sfixba(left.value)
                l = vhd_sfixed((value.high, value.low))
            elif isinstance(l, vhd_int):
                if isinstance(left, ast.Constant):
                    l = vhd_sfixed((sintba(left.value).high, 0))
                else:
                    l = vhd_sfixed((l.MAX_SIZE, 0))

            if isinstance(l, vhd_sfixed) and isinstance(r, vhd_sfixed):
                high = l.size[0]
                r_high = r.size[0]
                low = l.size[1]
                r_low = r.size[1]

                if r_high > high:
                    high = r_high
                if r_low < low:
                    low = r_low
                l = vhd_sfixed((high, low))
                r = vhd_sfixed((high, low))

        elif isinstance(l, vhd_std_logic) or \
                isinstance(r, vhd_std_logic):
            l = r = vhd_std_logic()
        elif isinstance(l, vhd_signed):
            if isinstance(r, vhd_unsigned):
                r = vhd_signed(r.size + 1)
            elif isinstance(r, (vhd_signed, vhd_sfixed)):
                pass
            elif isinstance(r, vhd_vector):
                if l.size <= r.size:
                    l = vhd_vector(r.size)
                else:
                    self.raiseError(node, _error.InconsistentType,
                                    "Vector cannot be compared to a signed with bigger size")
            elif isinstance(r, vhd_int):
                if isinstance(right, ast.Constant):
                    r = vhd_signed(sintba(right.value).high)
                elif isinstance(right, ast.Attribute) and right.attr in attributes:
                    if isinstance(right.value.vhd, vhd_signed):
                        r = vhd_signed(right.value.vhd.size + 1)
                    elif isinstance(right.value.vhd, vhd_unsigned):
                        r = vhd_signed(right.value.vhd.size + 2)
                else:
                    r = vhd_signed(r.MAX_SIZE)

            if isinstance(l, vhd_signed) and isinstance(r, vhd_signed):
                high = l.size
                r_high = r.size

                if r_high > high:
                    high = r_high
                l = vhd_signed(high)
                r = vhd_signed(high)

        elif isinstance(r, vhd_signed):
            if isinstance(l, vhd_unsigned):
                l = vhd_signed(l.size + 1)
            elif isinstance(l, (vhd_signed, vhd_sfixed)):
                pass
            elif isinstance(l, vhd_vector):
                if r.size <= l.size:
                    r = vhd_vector(l.size)
                else:
                    self.raiseError(node, _error.InconsistentType,
                                    "Vector cannot be compared to a signed with bigger size")
            elif isinstance(l, vhd_int):
                if isinstance(left, ast.Constant):
                    l = vhd_signed(sintba(left.value).high)
                elif isinstance(left, ast.Attribute) and left.attr in attributes:
                    if isinstance(left.value.vhd, vhd_signed):
                        l = vhd_signed(left.value.vhd.size + 1)
                    elif isinstance(left.value.vhd, vhd_unsigned):
                        l = vhd_signed(left.value.vhd.size + 2)
                else:
                    l = vhd_signed(l.MAX_SIZE)

            if isinstance(l, vhd_signed) and isinstance(r, vhd_signed):
                high = l.size
                r_high = r.size

                if r_high > high:
                    high = r_high
                l = vhd_signed(high)
                r = vhd_signed(high)

        elif isinstance(l, vhd_unsigned):
            # It is important to distinguish between vhd_nat and vhd_int to
            # avoid unnecessary type casting that generates issues with ifs
            if isinstance(r, vhd_nat):
                if isinstance(right, ast.Constant):
                    r = vhd_unsigned(uintba(right.value).high)
                elif isinstance(right, ast.Attribute) and right.attr in attributes:
                    # Max case
                    r = vhd_unsigned(right.value.vhd.size + 1)
                else:
                    r = vhd_unsigned(r.MAX_SIZE)
            elif isinstance(r, vhd_int):
                l = vhd_signed(l.size + 1)
                if isinstance(right, ast.Constant):
                    r = vhd_signed(sintba(right.value).high)
                elif isinstance(right, ast.Attribute) and right.attr in attributes:
                    # Max case plus sign
                    r = vhd_signed(right.value.vhd.size + 2)
                else:
                    r = vhd_signed(r.MAX_SIZE)
            elif isinstance(r, (vhd_unsigned, vhd_signed, vhd_sfixed)):
                pass
            elif isinstance(r, vhd_vector):
                if l.size <= r.size:
                    l = vhd_vector(r.size)
                else:
                    self.raiseError(node, _error.InconsistentType,
                                    "Vector cannot be compared to an unsigned with bigger size")
            elif maybeNegative(r):
                l = vhd_signed(l.size + 1)

            high = l.size
            r_high = r.size

            if r_high > high:
                high = r_high
            if isinstance(l, vhd_signed) and isinstance(r, vhd_signed):
                l = vhd_signed(high)
                r = vhd_signed(high)
            elif isinstance(l, vhd_unsigned) and isinstance(r, vhd_unsigned):
                l = vhd_unsigned(high)
                r = vhd_unsigned(high)

        elif isinstance(r, vhd_unsigned):
            if isinstance(l, vhd_nat):
                if isinstance(left, ast.Constant):
                    l = vhd_unsigned(uintba(left.value).high)
                elif isinstance(left, ast.Attribute) and left.attr in attributes:
                    # Max case
                    l = vhd_unsigned(left.value.vhd.size + 1)
                else:
                    l = vhd_unsigned(l.MAX_SIZE)
            elif isinstance(l, vhd_int):
                r = vhd_signed(r.size + 1)
                if isinstance(left, ast.Constant):
                    l = vhd_signed(sintba(left.value).high)
                elif isinstance(left, ast.Attribute) and left.attr in attributes:
                    # Max case plus sign
                    l = vhd_signed(left.value.vhd.size + 2)
                else:
                    l = vhd_signed(l.MAX_SIZE)
            elif isinstance(l, (vhd_unsigned, vhd_signed, vhd_sfixed)):
                pass
            elif isinstance(l, vhd_vector):
                if r.size <= l.size:
                    r = vhd_vector(l.size)
                else:
                    self.raiseError(node, _error.InconsistentType,
                                    f"Vector cannot be compared to an unsigned with bigger size: {l.size}, {r.size}")
            elif maybeNegative(l):
                r = vhd_signed(r.size + 1)

            high = l.size
            r_high = r.size

            if isinstance(l, vhd_signed) and isinstance(r, vhd_signed):
                l = vhd_signed(high)
                r = vhd_signed(high)
            elif isinstance(l, vhd_unsigned) and isinstance(r, vhd_unsigned):
                l = vhd_unsigned(high)
                r = vhd_unsigned(high)

        elif isinstance(l, vhd_vector):
            if len(node.ops) == 1 and isinstance(node.ops[0], (ast.Eq, ast.NotEq)):
                if isinstance(r, vhd_vector):
                    if l.size != r.size:
                        self.raiseError(node, _error.InconsistentType,
                                        f"Vector cannot be compared to a vector with different size {l.size} != "
                                        f"{r.size}")
                elif isinstance(r, vhd_int):
                    r = l
                else:
                    self.raiseError(node, _error.InconsistentType,
                                    f"Vector cannot be compared with {type(r)}")
            else:
                self.raiseError(node, _error.InconsistentType, f"Vector cannot be compared with {type(r)}")
        elif isinstance(r, vhd_vector):
            if len(node.ops) == 1 and isinstance(node.ops[0], (ast.Eq, ast.NotEq)):
                if isinstance(l, vhd_vector):
                    if l.size != r.size:
                        self.raiseError(node, _error.InconsistentType,
                                        f"Vector cannot be compared to a vector with different size {l.size} != "
                                        f"{r.size}")
                elif isinstance(l, vhd_int):
                    l = r
                else:
                    self.raiseError(node, _error.InconsistentType,
                                    f"Vector cannot be compared with {type(l)}")
            else:
                self.raiseError(node, _error.InconsistentType, f"Vector cannot be compared with {type(l)}")

        left.vhd = l
        # Case for the in operator
        if isinstance(right.vhd, vhd_array):
            right.vhd.type = r
        else:
            right.vhd = r

    def visit_Compare(self, node):
        node.vhd = vhd_boolean()
        self.generic_visit(node)
        left, right = node.left, node.comparators[0]
        if left.vhd is None:
            self.raiseError(node, _error.UnsupportedType, "None cannot be compared: %s" % ast.dump(node))
        if isinstance(node.ops[0], (ast.In, ast.NotIn)):
            values = node.comparators[0]
            if isinstance(values, ast.Tuple):
                for right in values.elts:
                    self.inferCompareType(node, left, right)
                node.vhdOri = copy(node.vhd)
                return
            elif isinstance(values, ast.Name) and \
                    isinstance(values.vhdOri, vhd_array):
                right = values
            else:
                self.raiseError(node, _error.UnsupportedType, "In is not a valid operand: %s" % ast.dump(node))
        self.inferCompareType(node, left, right)
        node.vhdOri = copy(node.vhd)

    def visit_Constant(self, node):
        if hasattr(node, 'wideConst'):
            node.vhd = vhd_signed(len(node.obj))
            node.vhdOri = copy(node.vhd)
            return
        if node.value is None:
            # NameConstant
            node.vhd = inferVhdlObj(node.value)
        elif isinstance(node.value, bool):
            # NameConstant
            node.vhd = inferVhdlObj(node.value)
        elif isinstance(node.value, int):
            # Num
            if node.value < 0:
                node.vhd = vhd_int()
            else:
                node.vhd = vhd_nat()
        elif isinstance(node.value, float):
            node.vhd = vhd_real()
        elif isinstance(node.value, str):
            # Str
            node.vhd = vhd_string()
        node.vhdOri = copy(node.vhd)

    def visit_For(self, node):
        var = node.target.id
        # make it possible to detect loop variable
        self.tree.vardict[var] = _loopInt(-1)
        self.generic_visit(node)

    def visit_FormattedValue(self, node):
        self.generic_visit(node)
        node.vhd = vhd_string()
        node.vhdOri = node.value.vhd

    def visit_JoinedStr(self, node):
        self.generic_visit(node)
        node.vhd = vhd_string()
        node.vhdOri = copy(node.vhd)

    def visit_Name(self, node):
        if node.id in self.tree.vardict:
            node.obj = self.tree.vardict[node.id]
        try:
            node.vhd = inferVhdlObj(node.obj)
        except Exception as error:
            self.raiseError(node, _error.UnsupportedType, str(error))
        node.vhdOri = copy(node.vhd)

    def visit_BinOp(self, node):
        if hasattr(node, 'wideConst'):
            node.vhd = vhd_signed(len(node.obj))
            node.vhdOri = copy(node.vhd)
            return
        self.generic_visit(node)
        if isinstance(node.op, (ast.LShift, ast.RShift)):
            self.inferShiftType(node)
        elif isinstance(node.op, (ast.BitAnd, ast.BitOr, ast.BitXor)):
            self.inferBitOpType(node)
            # format string
        elif isinstance(node.op, ast.Mod) and _isStr(node.left):
            pass
        else:
            self.inferBinOpType(node)

    def inferShiftType(self, node):
        if _isRawBits(node.left):
            # raw bits shift within their own width, as in simulation:
            # shift the unsigned view, then cast the result to the target
            node.rawBits = True
            if not isinstance(node.left.vhd, vhd_unsigned):
                node.left.vhd = vhd_unsigned(node.left.vhd.size)
        if not isinstance(node.left.vhd, vhd_sfixed):
            # an sfixba shift result is assigned like any sfixba value:
            # it saturates and rounds into the target, as in simulation
            node.left.vhd.trunc = True
        node.vhd = copy(node.left.vhd)
        node.right.vhd = vhd_nat()
        node.vhdOri = copy(node.vhd)

    def inferBitOpType(self, node):
        left = node.left.vhdOri
        right = node.right.vhdOri
        if isinstance(left, vhd_int):
            if isinstance(right, vhd_vector):
                left = copy(right)
            else:
                self.raiseError(node, _error.UnsupportedType, "Bitwise operation not supported for int")
        if isinstance(right, vhd_int):
            if isinstance(left, vhd_vector):
                right = copy(left)
            else:
                self.raiseError(node, _error.UnsupportedType, "Bitwise operation not supported for int")
        high = 0
        if (isinstance(left, vhd_unsigned) & isinstance(right, vhd_signed)) or \
                (isinstance(left, vhd_signed) & isinstance(right, vhd_unsigned)):
            if not _mixesUintbaSintba(node):
                high = 1
            else:
                # a uintba with a sintba: the uintba is read as a signed
                # one bit wider and the result is signed, as in simulation
                if isinstance(left, vhd_unsigned):
                    left = vhd_signed(left.size + 1)
                else:
                    right = vhd_signed(right.size + 1)
        if isinstance(node.op, ast.BitAnd):
            obj = left & right
        elif isinstance(node.op, ast.BitOr):
            obj = left | right
        elif isinstance(node.op, ast.BitXor):
            obj = left ^ right
        obj_result = copy(obj)
        obj_result.trunc = True
        if isinstance(obj.size, tuple):
            obj.size = (obj.size[0] + high, obj.size[1])
        else:
            obj.size += high
        obj.trunc = True
        node.vhdOri = node.left.vhd = node.right.vhd = obj
        node.vhd = obj_result

    def inferBinOpType(self, node):
        left, op, right = node.left, node.op, node.right
        if isinstance(left.vhd, (vhd_boolean, vhd_std_logic)):
            left.vhd = vhd_unsigned(1)
        if isinstance(right.vhd, (vhd_boolean, vhd_std_logic)):
            right.vhd = vhd_unsigned(1)
        if isinstance(left.vhd, vhd_sfixed):
            if isinstance(right.vhd, vhd_nat):
                right.vhd = vhd_int(-1)
            elif isinstance(right.vhd, vhd_unsigned):
                right.vhd = vhd_sfixed((right.vhd.size, 0))
            elif isinstance(right.vhd, vhd_signed):
                right.vhd = vhd_sfixed((right.vhd.size - 1, 0))
        elif isinstance(right.vhd, vhd_sfixed):
            if isinstance(left.vhd, vhd_nat):
                left.vhd = vhd_int(-1)
            elif isinstance(left.vhd, vhd_unsigned):
                left.vhd = vhd_sfixed((left.vhd.size, 0))
            elif isinstance(left.vhd, vhd_signed):
                left.vhd = vhd_sfixed((left.vhd.size - 1, 0))
        elif isinstance(left.vhd, vhd_signed):
            if isinstance(right.vhd, vhd_unsigned):
                right.vhd = vhd_signed(right.vhd.size + 1)
        elif isinstance(right.vhd, vhd_signed):
            if isinstance(left.vhd, vhd_unsigned):
                left.vhd = vhd_signed(left.vhd.size + 1)
        elif isinstance(left.vhd, vhd_unsigned):
            if isinstance(right.vhd, vhd_nat):
                # a uintba minus a natural wraps, as in numeric_std
                if isinstance(op, ast.Sub) and not _wrapsAtWidth(node):
                    left.vhd = vhd_signed(left.vhd.size + 1)
            elif isinstance(right.vhd, vhd_int):
                left.vhd = vhd_signed(left.vhd.size + 1)
        elif isinstance(right.vhd, vhd_unsigned):
            if isinstance(right.vhd, vhd_nat):
                pass
            elif isinstance(right.vhd, vhd_int):
                right.vhd = vhd_signed(right.vhd.size + 1)
        elif isinstance(left.vhd, vhd_real):
            if isinstance(right.vhd, vhd_int):
                right.vhd = vhd_real(-1)
        elif isinstance(right.vhd, vhd_real):
            if isinstance(left.vhd, vhd_int):
                left.vhd = vhd_real(-1)

        if isinstance(op, ast.Add):
            node.vhd = left.vhd + right.vhd
        elif isinstance(op, ast.Sub):
            node.vhd = left.vhd - right.vhd
        elif isinstance(op, ast.Mult):
            node.vhd = left.vhd * right.vhd
        elif isinstance(op, ast.FloorDiv):
            node.vhd = left.vhd // right.vhd
        elif isinstance(op, ast.Div):
            node.vhd = left.vhd / right.vhd
        elif isinstance(op, ast.Mod):
            node.vhd = left.vhd % right.vhd
        elif isinstance(op, ast.Pow):
            node.vhd = left.vhd ** right.vhd
        else:
            raise ToVHDLError(_error.NotSupported, "Unknown op %s" % op)

        node.vhdOri = copy(node.vhd)

    def visit_BoolOp(self, node):
        self.generic_visit(node)
        for n in node.values:
            n.vhd = vhd_boolean()
        node.vhd = vhd_boolean()
        node.vhdOri = copy(node.vhd)

    def visit_If(self, node):
        if node.ignore:
            return
        self.generic_visit(node)
        for test, _ in node.tests:
            test.vhd = vhd_boolean()

    def visit_IfExp(self, node):
        self.generic_visit(node)
        node.test.vhd = vhd_boolean()

    def visit_ListComp(self, node):
        pass  # do nothing

    def visit_Subscript(self, node):
        if isinstance(node.slice, ast.Slice):
            self.accessSlice(node)
        else:
            self.accessIndex(node)

    def accessSlice(self, node):
        self.generic_visit(node)
        lower = node.value.vhd.size
        if isinstance(lower, tuple):
            upper = lower[1]
            lower = lower[0] + 1
        else:
            upper = 0
        t = type(node.value.vhd)
        # node.expr.vhd = vhd_unsigned(node.expr.vhd.size)
        if node.slice.lower:
            node.slice.lower.vhd = vhd_int()
            lower = self.getVal(node.slice.lower)
        if node.slice.upper:
            node.slice.upper.vhd = vhd_int()
            upper = self.getVal(node.slice.upper)
        if node.value.vhd.from_intbv and not isinstance(node.ctx, ast.Store):
            node.vhd = vhd_unsigned(lower - upper)
        else:
            if issubclass(t, vhd_sfixed):
                node.vhd = t((lower - upper - 1, 0))
            else:
                node.vhd = t(lower - upper)

        node.vhdOri = copy(node.vhd)

    def accessIndex(self, node):
        self.generic_visit(node)
        if isinstance(node.slice.vhd, vhd_slice):
            t = type(node.value.vhd)
            lower = node.slice.vhd.start
            upper = node.slice.vhd.stop
            if node.value.vhd.from_intbv and not isinstance(node.ctx, ast.Store):
                node.vhd = vhd_unsigned(lower - upper)
            else:
                if issubclass(t, vhd_sfixed):
                    node.vhd = t((lower - upper - 1, 0))
                else:
                    node.vhd = t(lower - upper)
        else:
            node.vhd = vhd_std_logic()  # XXX default
            if isinstance(node.slice, (ast.Name, ast.Constant, ast.BinOp, ast.UnaryOp, ast.Call)):
                self.visit(node.slice)
            else:
                node.slice.value.vhd = vhd_int()
            obj = node.value.obj
            if isinstance(obj, list):
                assert len(obj)
                node.vhd = inferVhdlObj(obj[0])
            elif isinstance(obj, _Ram):
                node.vhd = inferVhdlObj(obj.elObj)
            elif isinstance(obj, _Rom):
                node.vhd = inferVhdlObj(obj.rom[0])
            elif isinstance(obj, (intbv, bitarray)):
                node.vhd = vhd_std_logic()
        node.vhdOri = copy(node.vhd)

    def visit_UnaryOp(self, node):
        if hasattr(node, 'wideConst'):
            node.vhd = vhd_signed(len(node.obj))
            node.vhdOri = copy(node.vhd)
            return
        self.visit(node.operand)
        node.vhd = copy(node.operand.vhd)
        if isinstance(node.op, ast.Not):
            # postpone this optimization until initial values are written
            # if isinstance(node.operand.vhd, vhd_std_logic):
            #     node.vhd = vhd_std_logic()
            # else:
            #     node.vhd = node.operand.vhd = vhd_boolean()
            node.vhd = node.operand.vhd = vhd_boolean()
        elif isinstance(node.op, ast.USub):
            node.vhd = -node.vhd
            if node.vhd is NotImplemented:
                print(node.vhd)
                print(ast.dump(node))
        elif isinstance(node.op, ast.Invert):
            if isinstance(node.vhd, (vhd_int, vhd_real)):
                raise ToVHDLError(_error.NotSupported,
                                  "Cannot invert natural or "
                                  "integer values")
        if isinstance(getattr(node, 'obj', None), _PyInt) and \
                not isinstance(node.op, ast.Not):
            # a wide Python int: the operand at the result's width, so
            # that negating the most negative value does not overflow
            node.operand.vhd = vhd_signed(len(node.obj))
            node.vhd = vhd_signed(len(node.obj))
        node.vhdOri = copy(node.vhd)

    def visit_While(self, node):
        self.generic_visit(node)
        node.test.vhd = vhd_boolean()


def _annotateTypes(genlist):
    for tree in genlist:
        if isinstance(tree, _UserVhdlCode):
            continue
        v = _AnnotateTypesVisitor(tree)
        v.visit(tree)
