"""Unit tests of the symbolic widths used for VHDL width generics."""
from myhdl.conversion._widths import _Width, vhdl, width_max

W = _Width(16, "WIDTH", frozenset({"WIDTH"}))


def test_width_is_int():
    assert W == 16 and str(W) == "16" and hash(W) == hash(16)
    assert "t_%s" % W == "t_16"


def test_width_arithmetic_keeps_expression():
    assert vhdl(W + 1) == "WIDTH + 1" and (W + 1) == 17
    assert vhdl(W - 1) == "WIDTH - 1"
    assert vhdl(2 * W) == "2 * WIDTH"
    assert vhdl(1 - W) == "1 - WIDTH"
    assert vhdl(-W) == "-WIDTH"
    assert (W + 1).names == frozenset({"WIDTH"})


def test_width_parentheses():
    assert vhdl((W + 1) * 2) == "(WIDTH + 1) * 2"


def test_plain_int():
    assert vhdl(7) == "7" and type(W // 2) is int


def test_width_max():
    V = _Width(8, "N", frozenset({"N"}))
    assert vhdl(width_max(W, V)) == "maximum(WIDTH, N)" and width_max(W, V) == 16
    assert width_max(3, 5) == 5 and type(width_max(3, 5)) is int


# Reading widths from a block body

from myhdl import Signal, intbv, uintba
from myhdl.conversion._widths import body_widths, generic_names


def blk(clk, width):
    acc = Signal(uintba(0, width + 1))
    reg = Signal(intbv(0)[width:])
    w = width + 1
    tmp = Signal(uintba(0, w))
    fixed = Signal(uintba(0, 8))
    return ()


def _values(acc_width=17):
    return dict(width=16, acc=Signal(uintba(0, acc_width)),
                reg=Signal(intbv(0)[16:]), w=17,
                tmp=Signal(uintba(0, 17)), fixed=Signal(uintba(0, 8)))


def test_body_widths():
    got = body_widths(blk, _values(), {"width": "WIDTH"})
    assert vhdl(got["acc"][0]) == "WIDTH + 1"
    assert vhdl(got["reg"][0]) == "WIDTH"
    assert "tmp" not in got          # local name: no expression
    assert "fixed" not in got        # no generic used


def test_body_width_mismatch_dropped():
    got = body_widths(blk, _values(acc_width=5), {"width": "WIDTH"})
    assert "acc" not in got


def test_generic_names_clash():
    assert generic_names(["clk", "width"],
                         {"clk": Signal(bool(0)), "width": 8},
                         {"WIDTH"}) == {"width": "WIDTH_G"}
    assert generic_names(["en", "n"], {"en": True, "n": 3}, set()) == \
        {"n": "N"}
