""" Cosimulate a VHDL top level in Questa/ModelSim through the Verilog VPI
module (../myhdl_vpi.so), with a generated mixed-language wrapper.

VPI can't see VHDL objects, so for each design this writes a small
Verilog module that declares one reg per input and one wire per output,
calls $from_myhdl / $to_myhdl on them and instantiates the VHDL entity.
Needs a Questa licence that allows mixed-language simulation. """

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
VPI = os.path.join(HERE, '..', 'myhdl_vpi.so')
DO = os.path.join(HERE, '..', 'test', 'cosim.do')


def _width(name, sig, widths):
    if name in widths:
        return widths[name]
    return sig._nrbits or 1


def wrapper(top, inputs, outputs, widths=None):
    """ Verilog text of the wrapper module dut_<top>. """
    widths = widths or {}

    def decl(kind, name, sig):
        w = _width(name, sig, widths)
        rng = '[%d:0] ' % (w - 1) if w > 1 else ''
        return '   %s %s%s;' % (kind, rng, name)

    lines = ['module dut_%s;' % top]
    lines += [decl('reg', n, s) for n, s in inputs.items()]
    lines += [decl('wire', n, s) for n, s in outputs.items()]
    lines.append('   initial begin')
    if inputs:
        lines.append('      $from_myhdl(%s);' % ', '.join(inputs))
    lines.append('      $to_myhdl(%s);' % ', '.join(outputs))
    lines.append('   end')
    conns = ', '.join('.%s(%s)' % (n, n) for n in list(inputs) + list(outputs))
    lines.append('   %s dut (%s);' % (top, conns))
    lines.append('endmodule')
    return '\n'.join(lines) + '\n'


def questa_cosim(top, inputs, outputs, sources=None, generics=None,
                 widths=None):
    """ Cosimulate VHDL entity `top`. `inputs` / `outputs` map port names
    to MyHDL signals; a port's width is its signal's bit width, or
    `widths[name]` for signals without one. `sources` default to the
    hand-written design in cosimulation/test/vhdl. """
    lib = os.path.join(WORK, top)
    if not os.path.isdir(lib):
        os.makedirs(WORK, exist_ok=True)
        subprocess.check_call(['vlib', lib], stdout=subprocess.DEVNULL)
    if sources is None:
        sources = [vhdl(top)]
    subprocess.check_call(['vcom', '-2008', '-quiet', '-work', lib] +
                          list(sources))
    v = os.path.join(lib, 'dut_%s.v' % top)
    with open(v, 'w') as f:
        f.write(wrapper(top, inputs, outputs, widths))
    subprocess.check_call(['vlog', '-quiet', '-work', lib, v])
    cmd = ['vsim', '-c', '-quiet', '-lib', lib, '-pli', VPI, '-do', DO]
    for k, val in (generics or {}).items():
        cmd.append('-G%s=%s' % (k, val))
    cmd.append('dut_' + top)
    return Cosimulation(cmd, **inputs, **outputs)


def converted_cosim(name, inputs, outputs, conv_args=(), conv_kwargs=None,
                    widths=None):
    """ Convert MyHDL design `name` with toVHDL (from the typed signals in
    conv_args / conv_kwargs) and cosimulate the generated VHDL. """
    sources = convert(name, os.path.join(WORK, 'tovhdl', name),
                      *conv_args, **(conv_kwargs or {}))
    return questa_cosim(name, inputs, outputs, sources=sources,
                        widths=widths)
