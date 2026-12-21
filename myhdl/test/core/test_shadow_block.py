"""Shadow signals (slices, ConcatSignal) inside @block designs must update
in simulation, also after a conversion re-ran the block function."""
from myhdl import (block, Signal, intbv, instance, delay, ConcatSignal,
                   Simulation, StopSimulation)


@block
def sh_bench():
    a = Signal(intbv(0)[4:])
    b = Signal(intbv(0)[4:])
    s = ConcatSignal(a, b)
    hi = s(8, 4)          # slice of a shadow signal
    hi_lo = hi(2, 0)      # only this one is read: hi must still update

    @instance
    def check():
        for i in range(3):
            a.next = i + 5
            b.next = i
            yield delay(10)
            print(int(s.unsigned()), int(hi_lo.unsigned()))
        raise StopSimulation

    return check


@block
def sh_reader(x, out):
    @instance
    def read():
        while True:
            yield delay(10)
            out.append(int(x))

    return read


@block
def sh_port_bench(out):
    a = Signal(intbv(0)[4:])
    lo = a(2, 0)          # used only by the sub-block, through its port
    u_read = sh_reader(lo, out)

    @instance
    def stim():
        for i in range(3):
            a.next = i + 1
            yield delay(10)
        raise StopSimulation

    return u_read, stim


EXPECTED = "80 1\n97 2\n114 3\n"


def test_shadow_run_sim(capsys):
    sh_bench().run_sim()
    assert capsys.readouterr().out == EXPECTED


def test_shadow_simulation_object(capsys):
    Simulation(sh_bench()).run()
    assert capsys.readouterr().out == EXPECTED


def test_shadow_after_convert(tmp_path, capsys):
    inst = sh_bench()
    inst.convert(hdl='VHDL', path=str(tmp_path))
    capsys.readouterr()
    inst.run_sim()
    assert capsys.readouterr().out == EXPECTED


def test_shadow_through_port():
    out = []
    sh_port_bench(out).run_sim()
    assert out[:3] == [1, 2, 3]
