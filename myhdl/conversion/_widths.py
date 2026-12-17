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
