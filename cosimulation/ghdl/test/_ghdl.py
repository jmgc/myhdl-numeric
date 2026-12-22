""" Helpers to analyse, elaborate and cosimulate a VHDL top level with GHDL. """

import importlib.util
import os
import subprocess

from myhdl import Cosimulation, toVHDL

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')
VPI = os.path.join(HERE, '..', 'myhdl_vpi.vpi')


def ghdl_cosim(top, generics=None, sources=None, **signals):
    """ Cosimulate entity `top`. `sources` defaults to vhdl/<top>.vhd. """
    # one work library per top level: converted designs each bring
    # their own copy of the pck_myhdl package
    work = os.path.join(WORK, top)
    os.makedirs(work, exist_ok=True)
    opts = ['--std=08', '--workdir=' + work]
    if sources is None:
        sources = [os.path.join(HERE, 'vhdl', top + '.vhd')]
    subprocess.check_call(['ghdl', '-a'] + opts + list(sources))
    exe = os.path.join(work, top)
    subprocess.check_call(['ghdl', '-e'] + opts + ['-o', exe, top])
    cmd = [exe, '--vpi=' + VPI]
    for k, v in (generics or {}).items():
        cmd.append('-g%s=%s' % (k, v))
    return Cosimulation(cmd, **signals)


def myhdl_design(name):
    """ The MyHDL original of a shared test design, from ../../test. """
    import sys
    shared = os.path.join(HERE, '..', '..', 'test')
    # The originals import each other ("from dff import dff"): while
    # loading, make those names resolve to the originals, not to the
    # same-named cosimulation wrappers.
    saved_path, saved_mods = list(sys.path), dict(sys.modules)
    sys.path.insert(0, shared)
    for m in ('dff', 'dff_clkout', 'inc', 'bin2gray'):
        sys.modules.pop(m, None)
    try:
        spec = importlib.util.spec_from_file_location(
            'myhdl_' + name, os.path.join(shared, name + '.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = saved_path
        sys.modules.clear()
        sys.modules.update(saved_mods)
    return getattr(mod, name)


def converted_cosim(name, conv_args, conv_kwargs=None, **signals):
    # toVHDL turns parameters into constants: nothing to pass as generics
    """ Convert MyHDL design `name` with toVHDL (using the typed signals
    in conv_args), then cosimulate the generated VHDL in GHDL. """
    out = os.path.join(WORK, 'tovhdl', name)
    os.makedirs(out, exist_ok=True)
    func = myhdl_design(name)
    toVHDL.directory = out
    try:
        toVHDL(func, *conv_args, **(conv_kwargs or {}))
    finally:
        toVHDL.directory = None
    pck = [os.path.join(out, f) for f in os.listdir(out)
           if f.startswith('pck_' + name + '_myhdl')]
    sources = pck + [os.path.join(out, name + '.vhd')]
    return ghdl_cosim(name, sources=sources, **signals)
