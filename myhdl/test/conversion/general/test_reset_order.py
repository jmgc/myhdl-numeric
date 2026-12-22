"""The reset assignments of an always_seq block come out in the same order
whatever the hash seed (they are sorted by name, as in VHDL)."""
import os
import re
import subprocess
import sys
import textwrap

import pytest

import myhdl

DESIGN = textwrap.dedent('''
    import sys
    from myhdl import block, always_seq, Signal, ResetSignal, uintba

    @block
    def regs(clk, rst, d, q0, q1, q2, q3, q4, q5):
        @always_seq(clk.posedge, reset=rst)
        def logic():
            q5.next = d
            q4.next = q5
            q3.next = q4
            q2.next = q3
            q1.next = q2
            q0.next = q1
        return logic

    sigs = [Signal(uintba(0, 4)) for _ in range(7)]
    clk = Signal(bool(0))
    rst = ResetSignal(0, active=1, isasync=False)
    regs(clk, rst, *sigs).convert(hdl=sys.argv[1], path=sys.argv[2])
''')


@pytest.mark.parametrize('hdl, suffix', [('Verilog', '.v'), ('VHDL', '.vhd')])
def test_reset_order_does_not_depend_on_hash_seed(hdl, suffix, tmp_path):
    script = tmp_path / 'design.py'
    script.write_text(DESIGN)
    root = os.path.dirname(os.path.dirname(myhdl.__file__))
    outputs = []
    for seed in ('1', '2', '3'):
        out = tmp_path / seed
        out.mkdir()
        env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONPATH=root)
        subprocess.run([sys.executable, str(script), hdl, str(out)],
                       env=env, check=True, capture_output=True)
        text = (out / ('regs' + suffix)).read_text()
        outputs.append(re.sub(r'^(--|//) (File|Date):.*$', '', text,
                              flags=re.M))
    assert outputs[0] == outputs[1] == outputs[2]
    resets = re.findall(r'\b(q\d) <= ', outputs[0])
    assert resets[:6] == sorted(resets[:6])
