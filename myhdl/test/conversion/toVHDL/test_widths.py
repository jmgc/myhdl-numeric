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
