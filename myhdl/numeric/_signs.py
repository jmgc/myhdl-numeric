#  This file is part of the myhdl library, a Python package for using
#  Python as a Hardware Description Language.
#
#  This library is free software; you can redistribute it and/or modify
#  it under the terms of the GNU Lesser General Public License as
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

""" to_signed() and to_unsigned(): the .signed() or .unsigned() bits read
by a constructor in one step. They are functions, not methods, so that
bitarray never returns its own subclasses. """
from ._bitarray import _isNumeric
from ._sintba import sintba
from ._uintba import uintba
from ._sfixba import sfixba


def _numeric(x):
    if _isNumeric(x):
        return x
    # a Signal: its value
    value = getattr(x, 'val', None)
    if _isNumeric(value):
        return value
    raise TypeError("expected raw bits, a uintba, a sintba or an sfixba, "
                    "not %s" % type(x).__name__)


def to_signed(x):
    """ The signed value of *x*: sintba(x.signed()) for raw bits, a uintba
    (one bit wider, value kept) or a sintba; a copy of an sfixba. """
    value = _numeric(x)
    if isinstance(value, sfixba):
        return sfixba(value.signed())
    return sintba(value.signed())


def to_unsigned(x):
    """ The bits of *x* read as an unsigned number, as a uintba of the
    same width. There is no unsigned fixed-point type: for an sfixba,
    its absolute value, sfixba(x.unsigned()), one integer bit wider. """
    value = _numeric(x)
    if isinstance(value, sfixba):
        return sfixba(value.unsigned())
    return uintba(value.unsigned(), len(value))
