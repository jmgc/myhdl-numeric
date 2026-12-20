"""str() of intbv and modbv is hex, zero-padded to the bit width, as in
upstream MyHDL and as Verilog's %h and VHDL's to_hstring print."""
from myhdl import intbv, modbv, Signal


def test_unsigned():
    assert str(intbv(32)[8:]) == '20'
    assert str(intbv(0)[8:]) == '00'


def test_width_not_multiple_of_4():
    assert str(intbv(5)[3:]) == '5'
    assert str(intbv(0x1f)[5:]) == '1f'


def test_negative_no_minus_sign():
    assert str(intbv(-1, min=-8, max=8)) == 'f'
    assert str(intbv(-2, min=-128, max=128)) == 'fe'


def test_wide():
    assert str(intbv(0x123456789)[40:]) == '0123456789'


def test_unbounded():
    assert str(intbv(255)) == 'ff'


def test_modbv():
    assert str(modbv(0x1ab)[12:]) == '1ab'


def test_signal():
    assert str(Signal(intbv(32)[8:])) == '20'
    assert '%s' % Signal(intbv(10)[8:]) == '0a'


def test_int_still_decimal():
    assert str(int(intbv(32)[8:])) == '32'
