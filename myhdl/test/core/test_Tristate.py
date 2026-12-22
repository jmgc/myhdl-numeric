""" Tristate: drivers resolve onto the bus. """
import warnings

import pytest

from myhdl import Simulation, Tristate, delay, instance, intbv
from myhdl._tristate import BusContentionWarning


def _run(*gens):
    Simulation(*gens).run(quiet=1)


@pytest.mark.parametrize("dly", [None, 1])
def test_one_driver_sets_and_releases_bus(dly):
    bus = Tristate(intbv(0)[8:], delay=dly)
    drv = bus.driver()
    seen = []

    @instance
    def stim():
        drv.next = 5
        yield delay(10)
        seen.append(bus.val)
        drv.next = None
        yield delay(10)
        seen.append(bus.val)

    _run(stim)
    assert seen == [5, None]


def test_two_drivers_take_turns():
    bus = Tristate(intbv(0)[8:])
    a, b = bus.driver(), bus.driver()
    seen = []

    @instance
    def stim():
        a.next = 3
        yield delay(10)
        seen.append(bus.val)
        a.next = None
        b.next = 7
        yield delay(10)
        seen.append(bus.val)

    _run(stim)
    assert seen == [3, 7]


def test_contention_warns_and_floats():
    bus = Tristate(intbv(0)[8:])
    a, b = bus.driver(), bus.driver()
    seen = []

    @instance
    def stim():
        a.next = 1
        b.next = 2
        yield delay(10)
        seen.append(bus.val)

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        _run(stim)
    assert seen == [None]
    assert any(issubclass(x.category, BusContentionWarning) for x in w)


def test_driver_rejects_wrong_type():
    bus = Tristate(intbv(0)[8:])
    drv = bus.driver()
    with pytest.raises(TypeError):
        drv.next = "x"
