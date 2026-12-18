"""Symbolic widths for the VHDL width generics.

With ``toVHDL.use_generics`` the widths of a sub-entity are written as
expressions of the block's integer arguments (``WIDTH + 1``) instead of
numbers, so instances that differ only in widths share one entity.

A width is a ``_Width``: an ``int`` with the value of the width, which
behaves as that number everywhere (``str``, ``==``, ``hash``, type names), and
which also carries the VHDL expression that gives it. Arithmetic with ints
keeps the expression; anything else falls back to a plain ``int``, and the
width is then written as a number, as without generics.
"""

# Precedence of the top-level operator of an expression.
_ADD = 1    # a + b, a - b, -a
_MUL = 2    # a * b
_ATOM = 3   # name, number, function call


class _Width(int):
    """An int that also carries the VHDL expression that gives its value."""

    def __new__(cls, value, expr, names=frozenset(), prec=_ATOM):
        self = int.__new__(cls, value)
        self.expr = expr
        self.names = frozenset(names)
        self.prec = prec
        return self

    def __getnewargs__(self):
        return (int(self), self.expr, self.names, self.prec)

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self

    def __add__(self, other):
        return _add(self, other)

    def __radd__(self, other):
        return _add(other, self)

    def __sub__(self, other):
        return _sub(self, other)

    def __rsub__(self, other):
        return _sub(other, self)

    def __mul__(self, other):
        return _mul(self, other)

    def __rmul__(self, other):
        return _mul(other, self)

    def __neg__(self):
        if not isinstance(self, _Width):
            return -int(self)
        return _Width(-int(self), "-" + _paren(self, _ATOM), self.names, _ADD)

    def __pos__(self):
        return self


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _parts(x):
    """Expression, precedence and names of an int or a _Width."""
    if isinstance(x, _Width):
        return x.expr, x.prec, x.names
    x = int(x)
    return str(x), (_ATOM if x >= 0 else _ADD), frozenset()


def _paren(x, prec):
    """The expression of x, in parentheses if it binds less than prec."""
    expr, p, _ = _parts(x)
    return expr if p >= prec else "(%s)" % expr


def _add(a, b):
    if not (_is_int(a) and _is_int(b)):
        return NotImplemented
    value = int(a) + int(b)
    if not isinstance(b, _Width):
        if int(b) == 0:
            return a
        if int(b) < 0:
            return _Width(value, "%s - %d" % (_paren(a, _ADD), -int(b)),
                          _parts(a)[2], _ADD)
    if not isinstance(a, _Width) and int(a) == 0:
        return b
    names = _parts(a)[2] | _parts(b)[2]
    return _Width(value, "%s + %s" % (_paren(a, _ADD), _paren(b, _MUL)),
                  names, _ADD)


def _sub(a, b):
    if not (_is_int(a) and _is_int(b)):
        return NotImplemented
    value = int(a) - int(b)
    if not isinstance(b, _Width):
        if int(b) == 0:
            return a
        if int(b) < 0:
            return _Width(value, "%s + %d" % (_paren(a, _ADD), -int(b)),
                          _parts(a)[2], _ADD)
    names = _parts(a)[2] | _parts(b)[2]
    return _Width(value, "%s - %s" % (_paren(a, _ADD), _paren(b, _MUL)),
                  names, _ADD)


def _mul(a, b):
    if not (_is_int(a) and _is_int(b)):
        return NotImplemented
    value = int(a) * int(b)
    for x, y in ((a, b), (b, a)):
        if not isinstance(y, _Width):
            if int(y) == 1:
                return x
            if int(y) == 0:
                return 0
    names = _parts(a)[2] | _parts(b)[2]
    return _Width(value, "%s * %s" % (_paren(a, _MUL), _paren(b, _ATOM)),
                  names, _MUL)


def vhdl(size):
    """The VHDL text of a size: its expression, or the number."""
    if isinstance(size, _Width):
        return size.expr
    return str(int(size))


def names_of(*sizes):
    """The generic names used by the given sizes."""
    names = frozenset()
    for s in sizes:
        if isinstance(s, (tuple, list)):
            names |= names_of(*s)
        elif isinstance(s, _Width):
            names |= s.names
    return names


def _extreme(a, b, pick, func):
    if not isinstance(a, _Width) and not isinstance(b, _Width):
        return pick(a, b)
    if isinstance(a, _Width) and isinstance(b, _Width) and a.expr == b.expr:
        return a
    value = pick(int(a), int(b))
    return _Width(value, "%s(%s, %s)" % (func, vhdl(a), vhdl(b)),
                  names_of(a, b), _ATOM)


def width_max(a, b):
    """max(a, b), written as maximum(a, b) when a width is symbolic."""
    return _extreme(a, b, max, "maximum")


def width_min(a, b):
    """min(a, b), written as minimum(a, b) when a width is symbolic."""
    return _extreme(a, b, min, "minimum")


# Reading widths from the source of a block

import ast
import inspect

_BINOPS = {ast.Add: lambda a, b: a + b,
           ast.Sub: lambda a, b: a - b,
           ast.Mult: lambda a, b: a * b,
           ast.FloorDiv: lambda a, b: int(a) // int(b)}


def symbolic(node, values, generics):
    """Evaluate an integer expression of the source, keeping generic names.

    A name in generics (python name -> generic name) becomes a _Width with
    the value from values; any other integer name becomes its value. Only
    numbers, names, + - * //, unary - and len(name) are read: anything else
    gives None.
    """
    if isinstance(node, ast.Constant):
        v = node.value
        return v if _is_int(v) else None
    if isinstance(node, ast.Name):
        if node.id not in values:
            return None
        v = values[node.id]
        if not _is_int(v):
            return None
        if isinstance(v, _Width):
            return v
        if node.id in generics:
            name = generics[node.id]
            return _Width(int(v), name, {name})
        return int(v)
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        a = symbolic(node.left, values, generics)
        b = symbolic(node.right, values, generics)
        if a is None or b is None:
            return None
        return _BINOPS[type(node.op)](a, b)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        a = symbolic(node.operand, values, generics)
        return None if a is None else -a
    if isinstance(node, ast.Attribute) and node.attr in ('high', 'low'):
        # sig.high, sig.low of a signal whose width is registered
        sig = _resolve(node.value, values)
        if sig is None:
            return None
        w = attr_width(sig, node.attr)
        if w is not None:
            return w
        v = getattr(sig, node.attr, None)
        return int(v) if _is_int(v) else None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and \
            node.func.id == 'len' and len(node.args) == 1:
        obj = _resolve(node.args[0], values)
        sizes = get_width(obj) if obj is not None else None
        if sizes is not None and len(sizes) == 1:
            return sizes[0]
        try:
            return len(obj) if obj is not None else None
        except TypeError:
            return None
    return None


def attr_width(obj, attr):
    """obj.high or obj.low from the registered width of obj, or None.

    Only when the registered size has the same value as the attribute, so a
    bit array whose low bound is not 0 keeps its plain value.
    """
    sizes = get_width(obj)
    if not sizes:
        return None
    if attr == 'high':
        w = sizes[0]
    elif attr == 'low':
        w = sizes[1] if len(sizes) == 2 else 0
    else:
        return None
    try:
        value = getattr(obj, attr)
    except AttributeError:
        return None
    if not _is_int(value) or int(value) != int(w):
        return None
    return w


def _resolve(node, values):
    """The object a name or an attribute chain (a.b.c) refers to, or None."""
    if isinstance(node, ast.Name):
        return values.get(node.id)
    if isinstance(node, ast.Attribute):
        base = _resolve(node.value, values)
        return None if base is None else getattr(base, node.attr, None)
    return None


def _call_name(node):
    """The name of the called function: Name or attribute (myhdl.uintba)."""
    if isinstance(node, ast.Call):
        f = node.func
        if isinstance(f, ast.Name):
            return f.id
        if isinstance(f, ast.Attribute):
            return f.attr
    return None


def _arg(call, index, keyword):
    if len(call.args) > index:
        return call.args[index]
    for kw in call.keywords:
        if kw.arg == keyword:
            return kw.value
    return None


def _value_sizes(node, values, generics):
    """The symbolic sizes of a value constructor, or None.

    intbv(v)[hi:lo] and modbv(...)[hi:lo] -> (hi - lo,);
    uintba(v, high[, low]) and sintba(...) -> (high - low,);
    sfixba(v, high, low) -> (high, low).
    """
    if isinstance(node, ast.Subscript) and \
            _call_name(node.value) in ('intbv', 'modbv') and \
            isinstance(node.slice, ast.Slice) and node.slice.step is None:
        # intbv(v)[hi:lo]: the first index is the high one
        if node.slice.lower is None:
            return None
        hi = symbolic(node.slice.lower, values, generics)
        lo = 0 if node.slice.upper is None else \
            symbolic(node.slice.upper, values, generics)
        if hi is None or lo is None:
            return None
        return (hi - lo,)
    name = _call_name(node)
    if name in ('uintba', 'sintba', 'sfixba', 'bitarray'):
        hi_node = _arg(node, 1, 'high')
        lo_node = _arg(node, 2, 'low')
        if hi_node is None:
            return None
        hi = symbolic(hi_node, values, generics)
        lo = 0 if lo_node is None else symbolic(lo_node, values, generics)
        if hi is None or lo is None:
            return None
        if name == 'sfixba':
            if lo_node is None:
                return None
            return (hi, lo)
        return (hi - lo,)
    return None


def _signal_sizes(node, values, generics):
    """Sizes of Signal(<value constructor>), or None."""
    if _call_name(node) == 'Signal' and node.args:
        return _value_sizes(node.args[0], values, generics)
    return None


def _real_sizes(obj, sizes):
    """The sizes of a real signal, in the form of sizes."""
    if len(sizes) == 2:
        return (getattr(obj, 'high', None), getattr(obj, 'low', None))
    try:
        return (len(obj),)
    except TypeError:
        return None


def _function_body(func):
    from myhdl._util import _makeAST
    try:
        tree = _makeAST(func)
    except (OSError, TypeError, SyntaxError):
        return []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return node.body
    return []


def _known_sizes(obj, known):
    entry = known.get(id(obj))
    if entry is not None and entry[0] is obj:
        return entry[1]
    return get_width(obj)


def _operand(node, values, known):
    """The registered sizes and the value of a signal operand, or None.

    sig, sig.val, a.b.sig, and lst[i] (any index) of a list whose elements
    all have the same registered sizes.
    """
    if isinstance(node, ast.Attribute) and node.attr == 'val':
        node = node.value
    if isinstance(node, ast.Subscript):
        lst = _resolve(node.value, values)
        if not isinstance(lst, list) or not lst:
            return None
        sizes = [_known_sizes(o, known) for o in lst]
        if any(s is None for s in sizes) or \
                len({tuple(vhdl(x) for x in s) for s in sizes}) != 1:
            return None
        return sizes[0], getattr(lst[0], '_val', None)
    obj = _resolve(node, values)
    if obj is None:
        return None
    sizes = _known_sizes(obj, known)
    if sizes is None:
        return None
    return sizes, getattr(obj, '_val', None)


def _expr_sizes(node, values, known):
    """Sizes of an expression of signal values: copies, +, -, unary -, abs.

    The rules of the numeric types: uintba/sintba keep the longer length;
    sfixba gets one more high bit and the lower low bound.
    """
    if isinstance(node, ast.Call) and len(node.args) == 1 and \
            not node.keywords and _call_name(node) == 'abs':
        a = _expr_sizes(node.args[0], values, known)
        if a is None:
            return None
        sizes, val = a
        if type(val).__name__ == 'sfixba':
            return (sizes[0] + 1, sizes[1]), val
        return a
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        a = _expr_sizes(node.operand, values, known)
        if a is None:
            return None
        sizes, val = a
        if type(val).__name__ == 'sfixba':
            return (sizes[0] + 1, sizes[1]), val
        return a
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
        a = _expr_sizes(node.left, values, known)
        b = _expr_sizes(node.right, values, known)
        if a is None or b is None:
            return None
        (sa, va), (sb, vb) = a, b
        if type(va) is not type(vb) or len(sa) != len(sb):
            return None
        kind = type(va).__name__
        if kind == 'sfixba':
            return (width_max(sa[0], sb[0]) + 1, width_min(sa[1], sb[1])), va
        if kind in ('uintba', 'sintba') and len(sa) == 1:
            return (width_max(sa[0], sb[0]),), va
        return None
    return _operand(node, values, known)


def body_widths(func, values, generics):
    """The widths of the signals a block body declares, as expressions.

    For each top-level 'name = Signal(<ctor>)' or
    'name = [Signal(<ctor>) for ...]' of the body of func, the symbolic
    size tuple, kept only when it uses a generic (or a port) and gives the
    size of the real signal values[name]. Signal(<expression>) of signals
    with registered sizes (copies, list elements, + - abs) is read too,
    with the sizes found so far in the body.
    """
    result = {}
    known = {}
    for stmt in _function_body(func):
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and
                isinstance(stmt.targets[0], ast.Name)):
            continue
        name = stmt.targets[0].id
        value = stmt.value
        if isinstance(value, ast.ListComp):
            sizes = _signal_body_sizes(value.elt, values, generics, known)
            objs = values.get(name)
            if sizes is None or not isinstance(objs, list) or not objs:
                continue
        else:
            sizes = _signal_body_sizes(value, values, generics, known)
            if sizes is None or name not in values:
                continue
            objs = [values[name]]
        if not names_of(sizes):
            continue
        if all(_real_sizes(o, sizes) == tuple(int(s) for s in sizes)
               for o in objs):
            result[name] = sizes
            for o in objs:
                known[id(o)] = (o, sizes)
    return result


def _signal_body_sizes(node, values, generics, known):
    """Sizes of Signal(<ctor>) or Signal(<expression of signals>)."""
    sizes = _signal_sizes(node, values, generics)
    if sizes is None and _call_name(node) == 'Signal' and \
            len(node.args) == 1:
        found = _expr_sizes(node.args[0], values, known)
        if found is not None:
            sizes = tuple(found[0])
    return sizes


def _copied_sizes(node, values):
    """Sizes of a copy of a signal: sig, sig.val or uintba(sig.val)."""
    if isinstance(node, ast.Call) and len(node.args) == 1 and \
            not node.keywords and _call_name(node) in \
            ('uintba', 'sintba', 'sfixba', 'bitarray', 'intbv', 'modbv'):
        node = node.args[0]
    if isinstance(node, ast.Attribute) and node.attr == 'val':
        node = node.value
    if isinstance(node, ast.Name) and node.id in values:
        return get_width(values[node.id])
    return None


def value_widths(node, obj, values, generics):
    """Symbolic sizes of a value constructor node that built obj, or None.

    Used for variables in generators: tmp = intbv(0)[width:] gives
    (WIDTH,) when width is a generic and the sizes match obj.
    """
    sizes = _value_sizes(node, values, generics)
    if sizes is None:
        sizes = _copied_sizes(node, values)
    if sizes is None or not names_of(sizes):
        return None
    if _real_sizes(obj, sizes) != tuple(int(x) for x in sizes):
        return None
    return sizes


def body_interface_widths(func, values, generics):
    """Widths of the signals of interfaces a block body creates.

    For 'name = Cls(args)' in the body, the 'self.attr = Signal(<ctor>)'
    statements of Cls.__init__ are read with the arguments of the call.
    Returns [(signal, sizes)], checked against the real signals.
    """
    result = []
    module = getattr(func, '__globals__', {})
    for stmt in _function_body(func):
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and
                isinstance(stmt.targets[0], ast.Name) and
                isinstance(stmt.value, ast.Call) and
                isinstance(stmt.value.func, ast.Name)):
            continue
        obj = values.get(stmt.targets[0].id)
        cls = values.get(stmt.value.func.id, module.get(stmt.value.func.id))
        if not isinstance(cls, type) or not isinstance(obj, cls) or \
                not hasattr(obj, '__dict__'):
            continue
        init = cls.__init__
        try:
            signature = inspect.signature(init)
        except (TypeError, ValueError):
            continue
        args = [symbolic(a, values, generics) for a in stmt.value.args]
        kwargs = {kw.arg: symbolic(kw.value, values, generics)
                  for kw in stmt.value.keywords if kw.arg is not None}
        try:
            bound = signature.bind(obj, *args, **kwargs).arguments
        except TypeError:
            continue
        init_values = {k: v for k, v in bound.items() if v is not None}
        for node in _function_body(init):
            if not (isinstance(node, ast.Assign) and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Attribute) and
                    isinstance(node.targets[0].value, ast.Name) and
                    node.targets[0].value.id == 'self'):
                continue
            sizes = _signal_sizes(node.value, init_values, {})
            sig = getattr(obj, node.targets[0].attr, None)
            if sizes is None or sig is None or not names_of(sizes):
                continue
            if _real_sizes(sig, sizes) == tuple(int(x) for x in sizes):
                result.append((sig, sizes))
    return result


def generic_names(argnames, values, taken):
    """Generic names of the integer arguments.

    Upper case and a legal VHDL identifier; '_G' is added while the name is
    taken (case ignored) or already used by another argument.
    """
    from ._toVHDL import make_correct_identifier
    taken = {t.upper() for t in taken}
    result = {}
    for n in argnames:
        v = values.get(n)
        if _is_int(v):
            g = make_correct_identifier(n.upper(), 'G')
            while g in taken:
                g += '_G'
            taken.add(g)
            result[n] = g
    return result


# Registry of the symbolic widths of signals, per entity.
#
# A signal declared in a parent and passed to a child as a port has the
# parent's width expression, which uses the parent's generics: it must not be
# used in the child. So widths are registered per owner (the entity whose
# body declares the signal) and looked up only for the current owner.
# _Signal has __slots__, so the widths cannot be stored on the signal.

_registry = {}
_current = None


_open_lists = {}


def reset_widths():
    """Forget all registered widths and calls (start of a conversion)."""
    global _current
    _registry.clear()
    _calls.clear()
    _open_lists.clear()
    _current = None


def mark_open_list(lst):
    """The array type of lst has an open element: a child port takes it.

    Its type must be the same in every entity that uses the list, so the
    parent declares it with the open-element type too.
    """
    _open_lists[id(lst)] = lst


def is_open_list(lst):
    entry = _open_lists.get(id(lst))
    return entry is not None and entry is lst


def set_width(owner, sig, sizes):
    """Register the symbolic sizes of sig, declared in the body of owner."""
    _registry.setdefault(id(owner), (owner, {}))[1][id(sig)] = (sig, sizes)


def use_widths(owner):
    """Make owner the entity whose widths get_width returns (None: none)."""
    global _current
    if owner is None:
        _current = None
    else:
        _current = id(owner)
        _registry.setdefault(_current, (owner, {}))


def get_width(sig):
    """The symbolic sizes of sig in the current entity, or None."""
    if _current is None or _current not in _registry:
        return None
    entry = _registry[_current][1].get(id(sig))
    if entry is None or entry[0] is not sig:
        return None
    return entry[1]


def set_current_width(obj, sizes):
    """Register the symbolic sizes of obj under the current entity."""
    if _current is not None:
        _registry[_current][1][id(obj)] = (obj, sizes)


def owner_widths(owner):
    """All the sizes registered for owner."""
    entry = _registry.get(id(owner))
    return [] if entry is None else [s for _, s in entry[1].values()]


class _WidthGeneric:
    """An integer argument of a block written as a VHDL generic."""

    def __init__(self, name, value, arg=None):
        self.name = name
        self.value = value
        self.arg = arg      # the python argument name


# Port widths.
#
# The ports of a sub-entity with generics are unconstrained; inside the
# entity their widths are written with attributes of the port (din'length).
# The port's VHDL name is known only when the entity is written, so the
# expression holds a token that resolve_port_tokens replaces.

import re as _re

PORT = "'port"   # pseudo generic name: marks a size that depends on a port
_TOKEN = _re.compile("\x00P(\\d+):([WHL]):(-?\\d+)\x00")


def _token(sig, kind, value):
    return "\x00P%d:%s:%d\x00" % (id(sig), kind, value)


def port_sizes(sig):
    """Sizes of a port signal written with its attributes, or None."""
    val = getattr(sig, '_val', None)
    high = getattr(val, 'high', None)
    low = getattr(val, 'low', None)
    if val is None or isinstance(val, bool):
        return None
    if type(val).__name__ == 'sfixba':
        return (_Width(high, "%s + 1" % _token(sig, 'H', high - 1),
                       {PORT}, _ADD),
                _Width(low, _token(sig, 'L', low), {PORT}))
    try:
        n = len(val)
    except TypeError:
        return None
    if n <= 0:
        return None
    return (_Width(n, _token(sig, 'W', n), {PORT}),)


def port_token_names(ports):
    """id(signal) -> the VHDL name its tokens resolve to, for ports.

    A list port gives its elements: name'element.
    """
    names = {}
    for p in ports:
        sig = getattr(p, 'signal', None)
        if sig is None:
            continue
        names[id(sig)] = p.name
        for el in getattr(sig, 'mem', None) or ():
            names[id(el)] = p.name + "'element"
    return names


def resolve_port_tokens(text, port_names):
    """Replace the port tokens: id(signal) -> port name; else the number."""
    def sub(m):
        name = port_names.get(int(m.group(1)))
        if name is None:
            return m.group(3)
        return name + {"W": "'length", "H": "'high", "L": "'low"}[m.group(2)]
    return _TOKEN.sub(sub, text)


# Calls in a block body: the arguments a parent gives its sub-blocks.

_UNKNOWN = object()
_calls = {}


def _eval_arg(node, values, generics):
    """An argument of a call: symbolic int, the object it names, or unknown."""
    v = symbolic(node, values, generics)
    if v is not None:
        return v
    if isinstance(node, ast.Name) and node.id in values:
        return values[node.id]
    if isinstance(node, ast.Attribute):
        base = _eval_arg(node.value, values, generics)
        if base is not _UNKNOWN:
            return getattr(base, node.attr, _UNKNOWN)
    return _UNKNOWN


def body_calls(func, values, generics):
    """The calls of the body of func, with their arguments evaluated.

    Each call is (args, kwargs). Integer arguments are symbolic (a _Width
    when they use a generic), the others are the objects they name.
    """
    calls = []
    for stmt in _function_body(func):
        for node in ast.walk(stmt):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                break
            if isinstance(node, ast.Call) and \
                    not any(isinstance(a, ast.Starred) for a in node.args) and \
                    all(kw.arg is not None for kw in node.keywords):
                args = [_eval_arg(a, values, generics) for a in node.args]
                kwargs = {kw.arg: _eval_arg(kw.value, values, generics)
                          for kw in node.keywords}
                calls.append((args, kwargs))
    return calls


def set_calls(owner, calls):
    _calls[id(owner)] = (owner, calls)


def get_calls(owner):
    entry = _calls.get(id(owner))
    return [] if entry is None or entry[0] is not owner else entry[1]


def _same(a, b):
    if _is_int(a) and _is_int(b):
        return int(a) == int(b)
    return a is b


def match_call(calls, func, values):
    """The arguments of the call in calls that created the block func.

    values are the block's frame locals. A call matches when every argument
    it gives is the object (or the integer value) the block received. When
    several calls match, they must give the same expressions.
    """
    try:
        signature = inspect.signature(func)
    except (TypeError, ValueError):
        return None
    matches = []
    for args, kwargs in calls:
        try:
            bound = signature.bind(*args, **kwargs).arguments
        except TypeError:
            continue
        known = {k: v for k, v in bound.items() if v is not _UNKNOWN}
        if not known or any(k not in values or not _same(v, values[k])
                            for k, v in known.items()):
            continue
        matches.append(known)
    if not matches:
        return None
    first = matches[0]
    for m in matches[1:]:
        if {k: vhdl(v) for k, v in m.items() if _is_int(v)} != \
                {k: vhdl(v) for k, v in first.items() if _is_int(v)}:
            return None
    return first
