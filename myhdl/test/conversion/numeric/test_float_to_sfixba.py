"""A float assigned to an sfixba converts as Python rounds it: to the
nearest multiple of the format's step, ties to even, or down with
truncation, then saturated or wrapped. VHDL's to_sfixed of a real rounds
through 3 guard bits of the magnitude, so -50.52 steps became the tie
-50.5 and then -50 (not -51), and truncation went toward zero; the
package's c_r2f rounds the real exactly first."""

import pytest

from myhdl import (block, instance, delay, Signal, sfixba, fixmath,
                   conversion)
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')

TRUNC = fixmath(rounding=fixmath.roundings.truncate)
WRAP = fixmath(overflow=fixmath.overflows.wrap)


@block
def float_to_sfixba():
    a = Signal(sfixba(0, 9, -2))
    b = Signal(sfixba(0, 9, -2, TRUNC))
    c = Signal(sfixba(0, 4, -4, WRAP))
    d = Signal(sfixba(0, 0, -6))
    e = Signal(sfixba(0, 5, 1, TRUNC))

    @instance
    def check():
        for i in range(400):
            v = i * 0.0937 - 18.73
            a.next = v
            b.next = v * 3.1
            c.next = v * 0.7
            d.next = v / 41.0
            e.next = v * 1.3
            yield delay(1)
            print(a, b, c, d, e)
        # ties, both ways
        for i in range(64):
            v = i * 0.125 - 4.0
            a.next = v
            b.next = v
            d.next = v / 8.0
            e.next = v * 4.0
            yield delay(1)
            print(a, b, d, e)
        a.next = -12.63
        yield delay(1)
        print(a)

    return check


def test_float_to_sfixba():
    assert conversion.verify(float_to_sfixba()) == 0
