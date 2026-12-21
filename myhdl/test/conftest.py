import sys

import py
import pytest

from ..conversion import analyze, verify
from ..conversion._verify import _simulators

xfail = pytest.mark.xfail

all_sims = list(_simulators)

if sys.version_info[0] > 2:
    collect_ignore = ['conversion/toVerilog/test_not_supported_py2.py']


def pytest_addoption(parser):
    parser.addoption("--sim", action="store", choices=all_sims,
                     help="HDL Simulator")


def pytest_configure(config):
    # The test suites keep intbv and modbv as legacy-compatibility coverage.
    config.addinivalue_line(
        "filterwarnings",
        "ignore:intbv is deprecated:PendingDeprecationWarning")
    config.addinivalue_line(
        "filterwarnings",
        "ignore:modbv is deprecated:PendingDeprecationWarning")
    sim = config.getoption('sim')
    if sim is not None:
        verify.simulator = analyze.simulator = sim


def pytest_report_header(config):
    sim = config.getoption('sim')
    if config.getoption('sim') is not None:
        hdr = ['Simulator: {sim}']
        if not py.path.local.sysfind(sim):
            hdr += ['Warning: {sim} not found in PATH']
        return '\n'.join(hdr).format(sim=sim)


def bug(issue_no, hdl='all'):
    if hdl == 'all':
        sims = all_sims
    else:
        sims = [k for k, v in _simulators.items() if v.hdl.lower() == hdl.lower()]
    return xfail(verify.simulator in sims, reason='issue '+issue_no)


def vhdl_only(reason):
    """Skip a test of VHDL conversion when the simulator is a Verilog one."""
    sims = [k for k, v in _simulators.items() if v.hdl.lower() == 'verilog']
    return pytest.mark.skipif(verify.simulator in sims, reason=reason)
