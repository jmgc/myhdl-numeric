"""verify() compares what the MyHDL simulation prints with what the HDL
simulation prints. These tests stand in for the HDL simulator with a shell
command, so they need no simulator installed."""

import sys

import pytest

from myhdl import block, instance, delay, Signal, uintba
from myhdl.conversion import verify
from myhdl.conversion._verify import registerSimulator, _simulators


@block
def prints_five():
    a = Signal(uintba(0, 4))

    @instance
    def p():
        a.next = 5
        yield delay(1)
        print(int(a))
    return p


@block
def python_assert_fails():
    a = Signal(uintba(0, 4))

    @instance
    def p():
        yield delay(1)
        assert a == 1
    return p


def _fake(name, output):
    registerSimulator(name=name, hdl='Verilog', analyze='true',
                      simulate="printf '%s'" % output)


@pytest.fixture
def fake_sim(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    saved = verify.simulator
    names = []

    def use(name, output):
        _fake(name, output)
        names.append(name)
        verify.simulator = name
    yield use
    verify.simulator = saved
    for name in names:
        del _simulators[name]


def test_same_output_passes(fake_sim):
    fake_sim('fake_same', '5\\n')
    assert verify(prints_five()) == 0


def test_postamble_is_ignored(fake_sim):
    # a simulator may print lines of its own after the design's output
    fake_sim('fake_postamble', '5\\nsimulation finished @1ns\\n')
    assert verify(prints_five()) == 0


def test_end_of_simulation_is_ignored(fake_sim):
    # the converted VHDL ends the simulation with an assertion failure
    fake_sim('fake_end', '5\\npck.vhd:368:9:@40ns:(assertion failure): '
             'End of Simulation\\n')
    assert verify(prints_five()) == 0


def test_hdl_assertion_after_last_line_fails(fake_sim):
    # the converted assert fails in the HDL after the last printed line
    fake_sim('fake_verilog_assert', '5\\n*** AssertionError ***\\n')
    assert verify(prints_five()) != 0


def test_ghdl_assertion_error_fails(fake_sim):
    fake_sim('fake_ghdl_assert',
             '5\\ntb.vhd:50:9:@2ns:(assertion error): '
             '*** AssertionError ***\\n')
    assert verify(prints_five()) != 0


def test_stdout_restored_when_python_simulation_raises(fake_sim):
    fake_sim('fake_raise', '')
    stdout = sys.stdout
    with pytest.raises(AssertionError):
        verify(python_assert_fails())
    assert sys.stdout is stdout
