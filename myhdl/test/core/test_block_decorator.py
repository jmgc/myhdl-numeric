""" The @block decorator behaves as in upstream MyHDL (myhdl/myhdl master 15ff4fd). """
import pytest

from myhdl import block, always_comb, Signal, intbv
from myhdl import _block
from myhdl._block import _Block, block_decorator


@pytest.fixture(autouse=True)
def fresh_names():
    _block._name_set.clear()
    _block._inst_name_set.clear()
    yield
    _block._name_set.clear()
    _block._inst_name_set.clear()


def _sigs():
    return Signal(intbv(0)[4:]), Signal(intbv(0)[4:])


@block
def copy(a, b):
    @always_comb
    def comb():
        b.next = a
    return comb


class C:
    @block
    def hdl(self, a, b):
        @always_comb
        def comb():
            b.next = a
        return comb


class Named:
    def __init__(self, ident):
        self.ident = ident

    def get_instance_ident(self):
        return self.ident

    @block
    def hdl(self, a, b):
        @always_comb
        def comb():
            b.next = a
        return comb


class Skipped:
    @block(skipname=True)
    def hdl(self, a, b):
        @always_comb
        def comb():
            b.next = a
        return comb


def test_method_block_binds_self():
    obj = C()
    blk = obj.hdl(*_sigs())
    assert isinstance(blk, _Block)
    assert blk.func.__self__ is obj


def test_method_block_one_wrapper_per_object():
    o = C()
    assert o.hdl is o.hdl
    assert C().hdl is not o.hdl


def test_names_follow_upstream():
    assert copy(*_sigs()).name == "copy0"
    assert copy(*_sigs()).name == "copy1"
    assert C().hdl(*_sigs()).name == "C0_hdl0"


def test_get_instance_ident_prefix():
    assert Named("u_dac").hdl(*_sigs()).name == "u_dac_hdl0"


def test_skipname_gives_none_name():
    assert Skipped().hdl(*_sigs()).name is None


def test_block_with_kwargs_is_subclass():
    deco = block(skipname=True)
    assert issubclass(deco, block_decorator)
    assert deco.skipname is True
    assert block_decorator.skipname is False


def test_set_decorator_parameters():
    class Deco(block_decorator):
        pass
    Deco.set_decorator_parameters(skipname=True)
    assert Deco.skipname is True
    assert block_decorator.skipname is False
