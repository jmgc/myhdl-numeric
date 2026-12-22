""" Read the entity and architecture headers of existing VHDL code.

Only what vhdl_instance needs: entity names, generics, ports (names,
directions, type marks and index bounds) and architecture names. It is
not a VHDL parser: the bodies are skipped, and a bound that uses
anything but integers and generics is left unknown (None), for the
simulator to check.
"""

import ast
import operator
import re
from dataclasses import dataclass, field


class VhdlHeaderError(Exception):
    pass


_TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<comment>--[^\n]*|/\*.*?\*/)
  | (?P<string>"(?:[^"]|"")*")
  | (?P<char>'.')(?=[^']|$)            # '0' (not the tick of x'high)
  | (?P<ext>\\(?:[^\\]|\\\\)*\\)       # extended identifier
  | (?P<number>\d[\d_]*(?:\#[0-9a-fA-F_.]+\#)?(?:\.\d[\d_]*)?(?:[eE][-+]?\d+)?)
  | (?P<ident>[A-Za-z][A-Za-z0-9_]*)
  | (?P<op>:=|=>|<=|>=|/=|\*\*|[-+*/&(),;:.'<>=|])
""", re.X | re.S)


class _Tok(str):
    """ A token that knows where it is in the source text. """
    __slots__ = ('start', 'end')


def _tokens(text):
    pos, out = 0, []
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if m is None:
            raise VhdlHeaderError("unexpected character %r at offset %d"
                                  % (text[pos], pos))
        pos = m.end()
        kind = m.lastgroup
        if kind in ('ws', 'comment'):
            continue
        tok = _Tok(m.group())
        tok.start, tok.end = m.start(), m.end()
        out.append(tok)
    return out


def _source(toks, text):
    """ The source text that tokens span. """
    return text[toks[0].start:toks[-1].end] if toks else ''



@dataclass
class VhdlGeneric:
    name: str
    type_mark: str
    default: str = None         # VHDL text, or None


@dataclass
class VhdlPort:
    name: str
    direction: str              # in, out, inout, buffer
    type_mark: str              # lower case, without a library prefix
    subtype: list               # the tokens of the subtype indication
    default: str = None         # VHDL text, or None
    generics: list = field(default_factory=list, repr=False)

    def bounds(self, values=None):
        """ (high, low) of an array port, (None, None) for a port without
        an index constraint, None when the bounds cannot be evaluated.
        `values` gives generic values (any case); generics not in it take
        their defaults. """
        toks = self.subtype
        k = 0                       # skip the (selected) type mark
        while k < len(toks) and (toks[k] == '.' or
                                 re.fullmatch(r'\w+', toks[k]) and
                                 toks[k].lower() != 'range'):
            k += 1
        if k >= len(toks) or toks[k] != '(':
            return (None, None)
        inner, _ = _group(toks, k)
        for i, t in enumerate(inner):
            if t.lower() in ('downto', 'to'):
                env = _generic_values(self.generics, values)
                left = _evaluate(inner[:i], env)
                right = _evaluate(inner[i + 1:], env)
                if left is None or right is None:
                    return None
                if t.lower() == 'downto':
                    return (left, right)
                return (right, left)
        return None

    def width(self, values=None):
        """ The number of elements: 1 for a scalar, None if unknown. """
        b = self.bounds(values)
        if b is None:
            return None
        if b == (None, None):
            return 1
        return abs(b[0] - b[1]) + 1


@dataclass
class VhdlEntity:
    name: str
    generics: list = field(default_factory=list)
    ports: list = field(default_factory=list)
    architectures: list = field(default_factory=list)


def _group(toks, i):
    """ The tokens inside the parenthesis at toks[i], and the index after
    its closing parenthesis. """
    assert toks[i] == '('
    depth = 0
    for j in range(i, len(toks)):
        if toks[j] == '(':
            depth += 1
        elif toks[j] == ')':
            depth -= 1
            if depth == 0:
                return toks[i + 1:j], j + 1
    raise VhdlHeaderError("unbalanced parentheses")


def _split(toks, sep):
    """ Split toks at sep tokens outside parentheses. """
    parts, cur, depth = [], [], 0
    for t in toks:
        if t == '(':
            depth += 1
        elif t == ')':
            depth -= 1
        if t == sep and depth == 0:
            parts.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        parts.append(cur)
    return parts


def _interface_list(toks, text):
    """ (names, mode, subtype tokens, default text) for each element. """
    out = []
    for elem in _split(toks, ';'):
        if elem and elem[0].lower() in ('signal', 'constant'):
            elem = elem[1:]
        if ':' not in elem:
            raise VhdlHeaderError("bad interface element: %s"
                                  % " ".join(elem))
        colon = elem.index(':')
        names = [n for n in elem[:colon] if n != ',']
        rest = elem[colon + 1:]
        mode = 'in'
        if rest and rest[0].lower() in ('in', 'out', 'inout', 'buffer',
                                        'linkage'):
            mode, rest = rest[0].lower(), rest[1:]
        default = None
        if ':=' in rest:
            k = rest.index(':=')
            default = _source(rest[k + 1:], text)
            rest = rest[:k]
        out.append((names, mode, rest, default))
    return out


def _type_mark(subtype):
    """ The type mark of a subtype indication: the last name of a selected
    name such as ieee.numeric_std.signed, in lower case. """
    mark = []
    for t in subtype:
        if t == '(' or t.lower() == 'range':
            break
        mark.append(t)
    names = [t for t in mark if t != '.']
    return names[-1].lower() if names else ''


def read_vhdl(text):
    """ The entities declared in VHDL text, by lower-case name, with the
    names of their architectures in the text. """
    toks = _tokens(text)
    low = [t.lower() for t in toks]
    entities = {}
    archs = []
    i = 0
    n = len(toks)
    while i < n:
        if low[i] == 'entity' and i + 2 < n and low[i + 2] == 'is':
            ent, i = _entity(toks, low, i, text)
            entities[ent.name.lower()] = ent
            continue
        if (low[i] == 'architecture' and i + 4 < n and low[i + 2] == 'of'
                and low[i + 4] == 'is'):
            archs.append((toks[i + 3].lower(), toks[i + 1]))
            i += 5
            continue
        i += 1
    for ent_name, arch in archs:
        if ent_name in entities:
            entities[ent_name].architectures.append(arch)
    return entities


def _entity(toks, low, i, text):
    ent = VhdlEntity(toks[i + 1])
    i += 3
    n = len(toks)
    while i < n and low[i] != 'end' and low[i] != 'begin':
        if low[i] in ('generic', 'port') and i + 1 < n and toks[i + 1] == '(':
            inner, j = _group(toks, i + 1)
            if low[i] == 'generic':
                for names, _, sub, default in _interface_list(inner, text):
                    for nm in names:
                        ent.generics.append(
                            VhdlGeneric(nm, _type_mark(sub), default))
            else:
                for names, mode, sub, default in _interface_list(inner,
                                                                 text):
                    for nm in names:
                        ent.ports.append(VhdlPort(nm, mode, _type_mark(sub),
                                                  list(sub), default,
                                                  ent.generics))
            i = j
            if i < n and toks[i] == ';':
                i += 1
            continue
        i += 1
    if i >= n:
        raise VhdlHeaderError("entity %s is not terminated" % ent.name)
    # skip to the end of the entity declaration
    while i < n and toks[i] != ';':
        i += 1
    return ent, i + 1


# --- integer expressions of bounds ------------------------------------

_BINOPS = {ast.Add: operator.add, ast.Sub: operator.sub,
           ast.Mult: operator.mul, ast.FloorDiv: operator.floordiv,
           ast.Mod: operator.mod, ast.Pow: operator.pow}
_UNOPS = {ast.USub: operator.neg, ast.UAdd: operator.pos}


def _generic_values(generics, values):
    env = {}
    given = {k.lower(): v for k, v in (values or {}).items()}
    for g in generics:
        key = g.name.lower()
        if key in given:
            env[key] = given[key]
        elif g.default is not None:
            env[key] = _evaluate(_tokens(g.default), env)
    return env


def _evaluate(toks, env):
    """ The integer value of VHDL expression tokens, or None. """
    py = []
    for t in toks:
        lt = t.lower()
        if lt == 'mod' or lt == 'rem':
            py.append('%')
        elif t == '/':
            py.append('//')
        elif re.fullmatch(r'\d[\d_]*', t):
            py.append(t.replace('_', ''))
        elif re.fullmatch(r'[a-z][a-z0-9_]*', lt):
            v = env.get(lt)
            if not isinstance(v, int):
                return None
            py.append('(%d)' % v)
        elif t in ('+', '-', '*', '**', '(', ')'):
            py.append(t)
        else:
            return None
    try:
        tree = ast.parse(" ".join(py), mode='eval')
        return _eval_node(tree.body)
    except (SyntaxError, ValueError, ZeroDivisionError, TypeError):
        return None


def _eval_node(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        return _BINOPS[type(node.op)](_eval_node(node.left),
                                      _eval_node(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNOPS:
        return _UNOPS[type(node.op)](_eval_node(node.operand))
    raise ValueError("not an integer expression")
