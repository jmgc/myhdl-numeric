""" Helpers for cosimulating VHDL that toVHDL generates from the MyHDL
designs in this directory. Used by the VHDL simulator backends. """

import importlib.util
import os
import sys

from myhdl import toVHDL

HERE = os.path.dirname(os.path.abspath(__file__))
VHDL = os.path.join(HERE, 'vhdl')

# Design modules here that backends shadow with same-named wrappers
_SHADOWED = ('dff', 'dff_clkout', 'inc', 'bin2gray', 'fixmac')


def vhdl(name):
    """ Path of a hand-written VHDL design in vhdl/. """
    return os.path.join(VHDL, name + '.vhd')


def myhdl_design(name, attr=None):
    """ The MyHDL original of design `name` (or attribute `attr` of its
    module). The originals import each
    other ("from dff import dff"): while loading, those names resolve to
    the originals, not to the backends' same-named wrappers. """
    saved_path, saved_mods = list(sys.path), dict(sys.modules)
    sys.path.insert(0, HERE)
    for m in _SHADOWED:
        sys.modules.pop(m, None)
    try:
        spec = importlib.util.spec_from_file_location(
            'myhdl_' + name, os.path.join(HERE, name + '.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = saved_path
        sys.modules.clear()
        sys.modules.update(saved_mods)
    return getattr(mod, attr or name)


def convert(name, out, *args, **kwargs):
    """ Convert MyHDL design `name` into directory `out` with toVHDL.
    Returns the VHDL sources in analysis order (package first). """
    os.makedirs(out, exist_ok=True)
    toVHDL.directory = out
    try:
        toVHDL(myhdl_design(name), *args, **kwargs)
    finally:
        toVHDL.directory = None
    pck = sorted(os.path.join(out, f) for f in os.listdir(out)
                 if f.startswith('pck_' + name + '_myhdl'))
    return pck + [os.path.join(out, name + '.vhd')]
