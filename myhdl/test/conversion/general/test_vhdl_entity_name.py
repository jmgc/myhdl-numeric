""" A block's vhdl_entity_name names its VHDL entity. """
import re

import pytest

from myhdl import Signal, always_comb, block
from myhdl.conversion._toVHDL import ToVHDLError
from myhdl.test.helpers import restore_converters  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures('restore_converters')


@block
def en_inv(a, b):
    @always_comb
    def logic():
        b.next = not a
    return logic


@block
def en_top(a, b, names=(None, None)):
    m = Signal(bool(0))
    i0 = en_inv(a, m)
    i1 = en_inv(m, b)
    for inst, name in zip((i0, i1), names):
        if name is not None:
            inst.vhdl_entity_name = name
    return i0, i1


def _entities(path):
    text = path.read_text()
    return re.findall(r'^entity (\w+) is', text, re.M | re.I), text


def _convert(tmp_path, names):
    a, b = Signal(bool(0)), Signal(bool(0))
    en_top(a, b, names).convert(hdl='VHDL', path=str(tmp_path))
    return _entities(tmp_path / 'en_top.vhd')


def test_default_names_share_one_entity(tmp_path):
    ents, _ = _convert(tmp_path, (None, None))
    assert len(ents) == 2   # the inverter, shared, and the top


def test_entity_name_used(tmp_path):
    ents, text = _convert(tmp_path, ('my_inv', None))
    assert 'my_inv' in ents
    assert re.search(r'entity work\.my_inv\b|component my_inv\b', text,
                     re.I)


def test_same_name_on_equal_blocks_shares_entity(tmp_path):
    ents, _ = _convert(tmp_path, ('my_inv', 'my_inv'))
    assert ents.count('my_inv') == 1


def test_top_entity_name(tmp_path):
    a, b = Signal(bool(0)), Signal(bool(0))
    inst = en_inv(a, b)
    inst.vhdl_entity_name = 'Top_Inv'
    inst.convert(hdl='VHDL', path=str(tmp_path))
    ents, _ = _entities(tmp_path / 'en_inv.vhd')
    assert ents == ['top_inv']


def test_invalid_name_rejected():
    a, b = Signal(bool(0)), Signal(bool(0))
    with pytest.raises(ToVHDLError):
        en_inv(a, b).vhdl_entity_name = 'not valid'


@block
def en_buf(a, b):
    @always_comb
    def logic():
        b.next = a
    return logic


@block
def en_mixed(a, b, names):
    m = Signal(bool(0))
    i0 = en_inv(a, m)
    i1 = en_buf(m, b)
    for inst, name in zip((i0, i1), names):
        if name is not None:
            inst.vhdl_entity_name = name
    return i0, i1


def test_same_name_on_different_blocks_raises(tmp_path):
    a, b = Signal(bool(0)), Signal(bool(0))
    with pytest.raises(ToVHDLError, match='duplicated'):
        en_mixed(a, b, ('common', 'common')).convert(hdl='VHDL', path=str(tmp_path))


def test_generated_name_avoids_custom_name(tmp_path):
    # en_buf takes the name en_inv: the generated entity of the en_inv
    # instance must get another name
    a, b = Signal(bool(0)), Signal(bool(0))
    en_mixed(a, b, (None, 'en_inv')).convert(hdl='VHDL', path=str(tmp_path))
    ents, _ = _entities(tmp_path / 'en_mixed.vhd')
    assert 'en_inv' in ents
    assert len(ents) == 3
    assert len(ents) == len(set(e.lower() for e in ents))
