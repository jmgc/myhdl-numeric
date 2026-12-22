""" vhdl_instance: a block that stands for an existing VHDL entity.

The block's vhdl_instance attribute is either an instance label, or a
dict with the keys:

    label         the instance label (default u_<function name>)
    entity        the entity name (default: the function name, or the only
                  entity in `source`)
    architecture  the architecture (default: the only one in `source`,
                  else MyHDL)
    library       the library the entity is analysed into (default work)
    source        a VHDL file, or a list of them, relative to the Python
                  file of the block, to read the entity header from

With a source the convertor reads the entity's generics and ports and:
marks the signals of out and inout ports as driven, so the model needs no
`driven` attribute; maps the block's parameters to generics of the same
name; converts between std_logic_vector ports and unsigned, signed or
sfixed signals in the port map; and reports, as conversion errors, ports
that do not match the block's signal arguments in name, direction, type
or width. Without a source nothing can be checked: the instance is
written as given.
"""

import inspect
import os

from .._Signal import _Signal
from ..numeric._sfixba import sfixba
from ..numeric._sintba import sintba
from ..numeric._uintba import uintba
from .._intbv import intbv
from ._vhdl_header import read_vhdl, VhdlHeaderError

_VECTOR_MARKS = ('std_logic_vector', 'std_ulogic_vector')
_BIT_MARKS = ('std_logic', 'std_ulogic')


def _error_(msg):
    from .. import ToVHDLError
    return ToVHDLError("vhdl_instance: " + msg)


class InstanceInfo:
    """ What the convertor needs to instantiate an existing entity. """

    def __init__(self, ext):
        self.ext = ext
        cfg = ext.code
        if isinstance(cfg, str):
            cfg = {'label': cfg}
        elif not isinstance(cfg, dict):
            raise _error_("expected a label or a dict, got %r" % (cfg,))
        unknown = set(cfg) - {'label', 'entity', 'architecture', 'library',
                              'source'}
        if unknown:
            raise _error_("unknown keys %s for %s" %
                          (", ".join(sorted(unknown)), ext.funcname))
        self.label = cfg.get('label') or 'u_' + ext.funcname
        self.library = cfg.get('library') or 'work'
        self.header = None
        sources = cfg.get('source')
        if sources:
            self.header = self._read(sources, cfg.get('entity'))
            self.entity = self.header.name
        else:
            self.entity = cfg.get('entity') or ext.funcname
        self.architecture = cfg.get('architecture') or \
            self._default_architecture()
        self.generic_map = []        # (name, VHDL value)
        self.formal = {}             # MyHDL port name -> VHDL port name
        self.conversion = {}         # MyHDL port name -> (in, out) functions

    # --- reading the source ---------------------------------------------

    def _read(self, sources, entity):
        if isinstance(sources, str):
            sources = [sources]
        base = os.path.dirname(self.ext.sourcefile or '')
        found = {}
        for src in sources:
            path = src if os.path.isabs(src) else os.path.join(base, src)
            try:
                with open(path) as f:
                    text = f.read()
            except OSError as e:
                raise _error_("cannot read %s: %s" % (path, e.strerror))
            try:
                ents = read_vhdl(text)
            except VhdlHeaderError as e:
                raise _error_("cannot read the entity header in %s (%s); "
                              "is it encrypted or preprocessed? Leave out "
                              "'source' to instantiate it unchecked"
                              % (path, e))
            for key, ent in ents.items():
                if key in found:
                    found[key].architectures.extend(ent.architectures)
                else:
                    found[key] = ent
        want = (entity or self.ext.funcname).lower()
        if want in found:
            return found[want]
        if entity is None and len(found) == 1:
            return next(iter(found.values()))
        raise _error_("no entity %s in %s; it declares: %s" %
                      (entity or self.ext.funcname, ", ".join(sources),
                       ", ".join(e.name for e in found.values()) or
                       "no entity"))

    def _default_architecture(self):
        if self.header is None:
            return 'MyHDL'
        archs = self.header.architectures
        if len(archs) == 1:
            return archs[0]
        if not archs:
            raise _error_("no architecture of %s in its source: give "
                          "'architecture'" % self.entity)
        raise _error_("%s has several architectures (%s): choose one with "
                      "'architecture'" % (self.entity, ", ".join(archs)))

    # --- the block's arguments ------------------------------------------

    def _arguments(self):
        """ The block's arguments: name -> value. """
        args = inspect.getfullargspec(self.ext.func).args
        ns = self.ext.namespace
        return {a: ns[a] for a in args if a in ns}

    def _signal_args(self):
        return {n: v for n, v in self._arguments().items()
                if isinstance(v, _Signal)}

    def mark_driven(self):
        """ Mark the signals of out and inout ports as driven: the model
        need not do it, and the parent then sees them as outputs. """
        if self.header is None:
            return
        sigs = {n.lower(): s for n, s in self._signal_args().items()}
        for port in self.header.ports:
            sig = sigs.get(port.name.lower())
            if sig is not None and port.direction in ('out', 'inout',
                                                      'buffer'):
                if not sig._driven:
                    sig.driven = 'wire'

    # --- checks and maps ------------------------------------------------

    def bind(self, entity):
        """ Check the ports of vhd entity `entity` (the block as the
        convertor sees it) against the VHDL header; build the generic map,
        the formal names and the port conversions. """
        if self.header is None:
            return
        header = self.header
        generics = self._generics()
        vports = {p.name.lower(): p for p in header.ports}
        sig_args = {n.lower(): n for n in self._signal_args()}
        where = "%s (entity %s)" % (self.ext.funcname, header.name)

        for lname, arg in sig_args.items():
            if lname not in vports:
                raise _error_("%s: signal argument %s is not a port of the "
                              "entity" % (where, arg))
        for lname, vport in vports.items():
            if lname not in sig_args and vport.direction == 'in' and \
                    vport.default is None:
                raise _error_("%s: in port %s has no default and no signal "
                              "argument of that name" % (where, vport.name))

        for port_name in entity.ports_list:
            port = entity.ports_dict[port_name]
            vport = vports.get(port_name.lower())
            if vport is None:
                raise _error_("%s: %s is not a port of the entity"
                              % (where, port_name))
            self.formal[port_name] = vport.name
            self._check_direction(where, port, vport)
            self._check_type(where, port, vport, generics)

    def _generics(self):
        """ Generic values from the block's parameters of the same name;
        builds the generic map. """
        args = {n.lower(): (n, v) for n, v in self._arguments().items()}
        values = {}
        for g in self.header.generics:
            arg = args.get(g.name.lower())
            if arg is not None and not isinstance(arg[1], _Signal):
                value = arg[1]
                if isinstance(value, bool):
                    text = 'true' if value else 'false'
                elif isinstance(value, int):
                    text = str(value)
                elif isinstance(value, str):
                    text = '"%s"' % value.replace('"', '""')
                else:
                    raise _error_("%s: parameter %s for generic %s is a %s; "
                                  "only int, bool and str are supported"
                                  % (self.ext.funcname, arg[0], g.name,
                                     type(value).__name__))
                values[g.name] = value
                self.generic_map.append((g.name, text))
            elif g.default is None:
                raise _error_("%s: generic %s of %s has no default and the "
                              "block has no parameter of that name"
                              % (self.ext.funcname, g.name, self.entity))
        return values

    @staticmethod
    def _check_direction(where, port, vport):
        mine = port.direction
        theirs = vport.direction
        if theirs == 'buffer':
            theirs = 'out'
        if mine == theirs or theirs == 'inout':
            return
        if mine == 'out' and theirs == 'in':
            raise _error_("%s: the model drives %s, an in port of the entity"
                          % (where, vport.name))
        raise _error_("%s: %s is %s in the entity, %s in the model"
                      % (where, vport.name, theirs, mine))

    def _check_type(self, where, port, vport, generics):
        sig = port.signal
        if not isinstance(sig, _Signal):
            raise _error_("%s: port %s: lists of signals are not supported"
                          % (where, vport.name))
        val = sig._init
        mark = vport.type_mark
        kind = _kind(val)
        ok = {'bit': _BIT_MARKS, 'unsigned': ('unsigned',) + _VECTOR_MARKS,
              'signed': ('signed',) + _VECTOR_MARKS,
              'sfixed': ('sfixed',) + _VECTOR_MARKS}.get(kind, ())
        if mark not in ok:
            raise _error_("%s: port %s is %s in the entity; the signal is %s"
                          % (where, vport.name, mark, _describe(val)))
        if kind != 'bit' and mark in _VECTOR_MARKS:
            if port.direction == 'inout':
                raise _error_("%s: inout port %s: no conversion between %s "
                              "and %s" % (where, vport.name, mark, kind))
            self.conversion[port.name] = (mark, kind)
        bounds = vport.bounds(generics)
        if bounds is None or kind == 'bit':
            return                  # leave it to the simulator
        width = abs(bounds[0] - bounds[1]) + 1
        if kind == 'sfixed' and mark == 'sfixed':
            mine = (val.high - 1, val.low)
            if bounds != mine:
                raise _error_("%s: port %s is sfixed(%d downto %d) in the "
                              "entity, sfixed(%d downto %d) in the model"
                              % ((where, vport.name) + bounds + mine))
        elif width != len(val):
            raise _error_("%s: port %s has %d bits in the entity, %d in the "
                          "model" % (where, vport.name, width, len(val)))


def _kind(val):
    if isinstance(val, bool):
        return 'bit'
    if isinstance(val, sfixba):
        return 'sfixed'
    if isinstance(val, uintba):
        return 'unsigned'
    if isinstance(val, sintba):
        return 'signed'
    if isinstance(val, intbv):
        return 'signed' if val.min is not None and val.min < 0 \
            else 'unsigned'
    return None


def _describe(val):
    if isinstance(val, bool):
        return 'bool (std_logic)'
    kind = _kind(val)
    if kind is None:
        return type(val).__name__
    return '%s, %s (%d bits)' % (type(val).__name__, kind, len(val))
