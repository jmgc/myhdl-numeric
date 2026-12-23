"""Format specifications convert to what Python prints: b, o and x the
bits, as VHDL's to_bstring, to_ostring and to_hstring give them, d the
value of a uintba or a sintba, and [width][.precision]f the exact decimal
value of an sfixba, rounded half to even. d of raw bits or of an sfixba
does not convert."""

import pytest

from myhdl import (block, instance, delay, Signal, uintba, sintba, sfixba,
                   bitarray, conversion, ConversionError)
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')

@block
def fmt_vectors():
    u = Signal(uintba(0, 7))
    s = Signal(sintba(0, 7))
    r = Signal(bitarray(0, 7))
    @instance
    def check():
        for i in range(128):
            u.next = i
            s.next = i - 64
            r.next = i
            yield delay(1)
            print(f"{u:b} {u:o} {u:x} {u:d} | {s:b} {s:o} {s:x} {s:d} | {r:b} {r:o} {r:x}")
    return check

@block
def fmt_sfixba():
    a = Signal(sfixba(0, 4, -4))
    b = Signal(sfixba(0, 5, 1))
    c = Signal(sfixba(0, 0, -6))
    d = Signal(sfixba(0, 9, -7))
    @instance
    def check():
        for i in range(160):
            a.next = ((i * 37) % 256 - 128) * 0.0625
            b.next = ((i * 5) % 16 - 8) * 2.0
            c.next = ((i * 11) % 64 - 32) * 0.015625
            d.next = ((i * 1237) % 65536 - 32768) * 0.0078125
            yield delay(1)
            print(f"{a:b} {a:o} {a:x} {a:f} {a:.1f} {a:.0f} {a:9f} {a:7.2f} {a:.6f}")
            print(f"{b:b} {b:o} {b:x} {b:f} {b:.2f} {b:6f}")
            print(f"{c:b} {c:o} {c:x} {c:f} {c:.3f} {c:.1f}")
            print(f"{d:b} {d:o} {d:x} {d:f} {d:.2f} {d:.4f} {d:12.1f}")
    return check

@block
def fmt_wide():
    w = Signal(sfixba(0, 70, -60))
    k = sfixba(-2.375, 6, -5)
    @instance
    def check():
        for i in range(40):
            w.next = (i * 7919 - 150000) * 0.0001220703125
            yield delay(1)
            print(f"{w:f}")
            print(f"{w:.3f} {w:.0f} {w:30.10f} {k:f} {k:.1f} {k:x}")
            print(f"{w:x}")
    return check


def test_vectors():
    assert conversion.verify(fmt_vectors()) == 0


def test_sfixba():
    assert conversion.verify(fmt_sfixba()) == 0


def test_wide():
    assert conversion.verify(fmt_wide()) == 0


@block
def raw_bits_d():
    r = Signal(bitarray(0, 7))

    @instance
    def check():
        yield delay(1)
        print(f"{r:d}")

    return check


@block
def sfixba_d():
    a = Signal(sfixba(0, 4, -4))

    @instance
    def check():
        yield delay(1)
        print(f"{a:d}")

    return check


@pytest.mark.parametrize('bench', [raw_bits_d, sfixba_d])
@pytest.mark.parametrize('hdl', ['VHDL', 'Verilog'])
def test_d_does_not_convert(bench, hdl, tmp_path):
    with pytest.raises(ConversionError):
        bench().convert(hdl=hdl, path=str(tmp_path))
