"""A ConcatSignal of signals that nothing drives or names (upstream
test_ShadowSignal::test_ConcatSignalUndriven) holds their initial values."""
import warnings

import pytest

from myhdl import (block, Signal, intbv, instance, delay, ConcatSignal,
                   ToVHDLWarning, ToVerilogWarning)
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def bench_concat_undriven():
    bits = [Signal(bool(i % 3 == 0)) for i in range(8)]     # 1001_0010
    field = Signal(intbv(5)[3:])                             # 101
    concat_sig = ConcatSignal(*reversed(bits), field)

    @instance
    def check():
        yield delay(10)
        print(int(concat_sig.unsigned()))

    return check


def test_concat_undriven_verify():
    assert bench_concat_undriven().verify_convert() == 0


@pytest.mark.parametrize('hdl, category',
                         [('VHDL', ToVHDLWarning),
                          ('Verilog', ToVerilogWarning)])
def test_concat_undriven_warns(hdl, category, tmp_path):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        bench_concat_undriven().convert(hdl=hdl, path=str(tmp_path))
    undriven = sorted(str(w.message) for w in caught
                      if issubclass(w.category, category)
                      and 'not driven: concat_sig' in str(w.message))
    # the 8 list bits have no name; field, a plain local, has one
    assert undriven == sorted('Signal is not driven: concat_sig[%d]' % i
                              for i in range(3, 11))
    text = next(tmp_path.glob('bench_concat_undriven.v*')).read_text()
    assert 'None' not in text
