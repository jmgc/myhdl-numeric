""" Helpers to analyse, elaborate and cosimulate a VHDL top level with GHDL. """

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHARED = os.path.join(HERE, '..', '..', 'test')
if SHARED not in sys.path:
    sys.path.append(SHARED)

from myhdl import Cosimulation
from _tovhdl import convert, vhdl

WORK = os.path.join(HERE, 'work')
VPI = os.path.join(HERE, '..', 'myhdl_vpi.vpi')


def ghdl_cosim(top, sources=None, generics=None, **signals):
    """ Cosimulate entity `top`; `sources` default to the hand-written
    design in cosimulation/test/vhdl. GHDL reports names in lower case:
    the signal keywords must be lower case. """
    # one work library per top level: converted designs each bring
    # their own copy of the pck_myhdl package
    work = os.path.join(WORK, top)
    os.makedirs(work, exist_ok=True)
    opts = ['--std=08', '--workdir=' + work]
    if sources is None:
        sources = [vhdl(top)]
    subprocess.check_call(['ghdl', '-a'] + opts + list(sources))
    exe = os.path.join(work, top)
    subprocess.check_call(['ghdl', '-e'] + opts + ['-o', exe, top])
    cmd = [exe, '--vpi=' + VPI]
    for k, v in (generics or {}).items():
        cmd.append('-g%s=%s' % (k, v))
    return Cosimulation(cmd, **signals)


def converted_cosim(name, conv_args=(), conv_kwargs=None, **signals):
    """ Convert MyHDL design `name` with toVHDL (from the typed signals in
    conv_args / conv_kwargs) and cosimulate the generated VHDL. toVHDL
    turns parameters into constants: there are no generics to set. """
    sources = convert(name, os.path.join(WORK, 'tovhdl', name),
                      *conv_args, **(conv_kwargs or {}))
    return ghdl_cosim(name, sources=sources, **signals)
