"""Signal.force and Signal.release, as VHDL force and release.

A forced signal takes the forced value whatever its drivers assign; on
release it goes back to the value its drivers last assigned.
"""
import pytest

from myhdl import Signal, intbv, uintba, always, always_comb, instance, \
    delay, StopSimulation, Simulation, block


def _run(*gens):
    Simulation(*gens).run(quiet=True)


def test_force_overrides_driver_and_release_restores():
    clk = Signal(False)
    count = Signal(intbv(0)[8:])
    seen = []

    @always(delay(5))
    def clkgen():
        clk.next = not clk

    @always(clk.posedge)
    def counter():
        count.next = (count + 1) % 256

    @instance
    def stimulus():
        yield clk.negedge
        yield clk.negedge
        seen.append(int(count))
        count.force(200)
        yield delay(1)
        seen.append(int(count))
        yield clk.negedge
        yield clk.negedge
        # the counter keeps assigning, the forced value stays
        seen.append(int(count))
        count.release()
        yield delay(1)
        # back to the value the counter assigned last
        seen.append(int(count))
        raise StopSimulation()

    _run(clkgen, counter, stimulus)
    assert seen[0] == 2
    assert seen[1] == 200
    assert seen[2] == 200
    # the counter read the forced value: it last assigned 200 + 1
    assert seen[3] == 201


def test_release_gives_last_driven_value():
    a = Signal(intbv(0)[8:])
    b = Signal(intbv(0)[8:])
    seen = []

    @always_comb
    def logic():
        b.next = a + 1

    @instance
    def stimulus():
        a.next = 3
        yield delay(1)
        b.force(77)
        yield delay(1)
        seen.append(int(b))
        a.next = 9
        yield delay(1)
        seen.append(int(b))
        b.release()
        yield delay(1)
        seen.append(int(b))
        raise StopSimulation()

    _run(logic, stimulus)
    assert seen == [77, 77, 10]


def test_force_triggers_readers():
    a = Signal(uintba(0, 4))
    b = Signal(uintba(0, 4))
    seen = []

    @always_comb
    def logic():
        b.next = a

    @instance
    def stimulus():
        yield delay(1)
        a.force(5)
        yield delay(1)
        seen.append(int(b))
        a.release()
        yield delay(1)
        seen.append(int(b))
        raise StopSimulation()

    _run(logic, stimulus)
    assert seen == [5, 0]


def test_force_bool_edges():
    s = Signal(False)
    edges = []

    @instance
    def watcher():
        while True:
            yield s.posedge
            edges.append('pos')

    @instance
    def stimulus():
        yield delay(1)
        s.force(True)
        yield delay(1)
        s.release()
        yield delay(1)
        raise StopSimulation()

    _run(watcher, stimulus)
    assert edges == ['pos']
    assert not s


def test_force_checks_bounds():
    s = Signal(intbv(0)[4:])
    with pytest.raises(ValueError):
        s.force(16)
    assert s._forced is None


def test_force_with_block_design():
    @block
    def inc(a, b):
        @always_comb
        def logic():
            b.next = a + 1
        return logic

    @block
    def bench(seen):
        a = Signal(intbv(0)[8:])
        b = Signal(intbv(0)[8:])
        u = inc(a, b)

        @instance
        def stimulus():
            a.next = 1
            yield delay(1)
            seen.append(int(b))
            b.force(50)
            yield delay(1)
            seen.append(int(b))
            b.release()
            yield delay(1)
            seen.append(int(b))
            raise StopSimulation()

        return u, stimulus

    seen = []
    bench(seen).run_sim(quiet=True)
    assert seen == [2, 50, 2]
