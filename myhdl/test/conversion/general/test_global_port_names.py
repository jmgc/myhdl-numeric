"""Module-level globals that share their names with a sub-block's ports do
not leak into the VHDL of that sub-block: converting the design with its
signals at module level gives the same VHDL as with them in a function
(the hierarchical gray_inc_reg example of the manual)."""
import re
import runpy
import textwrap

import pytest

from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')

DESIGN = textwrap.dedent('''
    from myhdl import (block, always, always_seq, always_comb, Signal,
                       ResetSignal, uintba)

    @block
    def inc(count, enable, clock, reset):
        @always_seq(clock.posedge, reset=reset)
        def logic():
            if enable:
                count.next = count + 1
        return logic

    @block
    def bin2gray(B, G, width):
        @always_comb
        def logic():
            for i in range(width-1):
                G.next[i] = B[i+1] ^ B[i]
            G.next[width-1] = B[width-1]
        return logic

    @block
    def gray_inc(graycnt, enable, clock, reset, width):
        bincnt = Signal(uintba(0, width))
        inc_1 = inc(bincnt, enable, clock, reset)
        bin2gray_1 = bin2gray(B=bincnt, G=graycnt, width=width)
        return inc_1, bin2gray_1

    @block
    def gray_inc_reg(graycnt, enable, clock, reset, width):
        graycnt_comb = Signal(uintba(0, width))
        gray_inc_1 = gray_inc(graycnt_comb, enable, clock, reset, width)

        @always(clock.posedge)
        def reg_1():
            graycnt.next = graycnt_comb
        return gray_inc_1, reg_1
''')

MODULE_LEVEL = DESIGN + textwrap.dedent('''
    width = 8
    graycnt = Signal(uintba(0, width))
    enable = Signal(bool())
    clock = Signal(bool())
    reset = ResetSignal(0, active=0, isasync=True)
    inst = gray_inc_reg(graycnt, enable, clock, reset, width)
    inst.convert(hdl='VHDL', path=PATH)
''')

IN_FUNCTION = DESIGN + textwrap.dedent('''
    def main():
        width = 8
        graycnt = Signal(uintba(0, width))
        enable = Signal(bool())
        clock = Signal(bool())
        reset = ResetSignal(0, active=0, isasync=True)
        inst = gray_inc_reg(graycnt, enable, clock, reset, width)
        inst.convert(hdl='VHDL', path=PATH)
    main()
''')


def _vhdl(source, path):
    # the converter reads the blocks' source: run it from a real file
    path.mkdir()
    script = path / 'design.py'
    script.write_text(source)
    runpy.run_path(str(script), init_globals={'PATH': str(path)})
    text = "\n".join(p.read_text() for p in sorted(path.glob('*.vhd')))
    # the header names the file and the date
    return re.sub(r'^-- (File|Date):.*$', '', text, flags=re.M)


def test_module_level_signals_same_vhdl_as_in_function(tmp_path):
    expected = _vhdl(IN_FUNCTION, tmp_path / 'in_function')
    actual = _vhdl(MODULE_LEVEL, tmp_path / 'module_level')
    assert actual == expected


WIRED_BY_GLOBAL = textwrap.dedent('''
    from myhdl import block, always_comb, Signal

    @block
    def inv(a, b):
        @always_comb
        def logic():
            b.next = not a
        return logic

    link = Signal(bool(0))

    @block
    def chain(a, b):
        # the global link only connects the two sub-blocks
        first = inv(a, link)
        second = inv(link, b)
        return first, second

    inst = chain(Signal(bool(0)), Signal(bool(0)))
    inst.convert(hdl='VHDL', path=PATH)
''')


def test_global_signal_wiring_sub_blocks_is_declared(tmp_path):
    code = _vhdl(WIRED_BY_GLOBAL, tmp_path / 'wired')
    assert re.search(r'signal link\s*:', code)
