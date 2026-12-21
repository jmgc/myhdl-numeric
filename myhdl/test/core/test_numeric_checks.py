#  This file is part of the myhdl_numeric library, a Python package for using
#  Python as a Hardware Description Language.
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

""" Source scans that keep the numeric type checks explicit """

import ast
import os

import myhdl

MARKER = '# any bit vector'


def _names(node):
    found = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name):
            found.add(sub.id)
        elif isinstance(sub, ast.Attribute):
            found.add(sub.attr)
    return found


def _library_files():
    root = os.path.dirname(myhdl.__file__)
    for dirpath, dirnames, filenames in os.walk(root):
        if os.path.abspath(dirpath) == os.path.join(root, 'test'):
            dirnames[:] = []
            continue
        for name in filenames:
            if name.endswith('.py'):
                yield os.path.join(dirpath, name)


def test_no_bare_bitarray_checks():
    """isinstance/issubclass naming bitarray must use _isNumeric (numeric
    types only), name intbv in the same tuple, or carry the marker comment
    '# any bit vector'."""
    offences = []
    for path in _library_files():
        with open(path) as f:
            source = f.read()
        lines = source.splitlines()
        for node in ast.walk(ast.parse(source)):
            if not (isinstance(node, ast.Call) and
                    isinstance(node.func, ast.Name) and
                    node.func.id in ('isinstance', 'issubclass') and
                    len(node.args) == 2):
                continue
            names = _names(node.args[1])
            if 'bitarray' not in names or 'intbv' in names:
                continue
            text = '\n'.join(lines[node.lineno - 1:node.end_lineno])
            if MARKER in text:
                continue
            offences.append('%s:%d' % (os.path.relpath(path), node.lineno))
    assert not offences, '\n'.join(offences)


def test_library_creates_no_intbv():
    """The library never calls intbv(...) or modbv(...), by name or as an
    attribute. Only myhdl/_intbv.py and myhdl/_modbv.py (the classes'
    own methods) may."""
    root = os.path.dirname(myhdl.__file__)
    allowed = {os.path.join(root, '_intbv.py'),
               os.path.join(root, '_modbv.py')}
    offences = []
    for path in _library_files():
        if path in allowed:
            continue
        with open(path) as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = (func.id if isinstance(func, ast.Name) else
                    func.attr if isinstance(func, ast.Attribute) else None)
            if name in ('intbv', 'modbv'):
                offences.append('%s:%d' % (os.path.relpath(path),
                                           node.lineno))
    assert not offences, '\n'.join(offences)
