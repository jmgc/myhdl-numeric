"""The fixed-point FIR example: simulation against a float reference, and
conversion to VHDL and Verilog."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from myhdl import (block, instance, delay, Signal, ResetSignal, sfixba,
                   StopSimulation)
from myhdl.conversion import verify

from fixedpoint import fir, COEFS, SAMPLES, X_FORMAT, Y_FORMAT

LSB = 2.0 ** -11


def _quantize(v):
    return float(sfixba(v, X_FORMAT))


def _reference():
    """Float FIR over the quantized samples, then the output format."""
    xs = [_quantize(s) for s in SAMPLES] + [0.0] * 4
    hist = [0.0, 0.0, 0.0]
    out = []
    for xv in xs:
        exact = (COEFS[0] * xv + COEFS[1] * hist[0] + COEFS[2] * hist[1] +
                 COEFS[3] * hist[2])
        out.append(exact)
        hist = [xv] + hist[:2]
    return out


@block
def _recording_bench(results):
    y = Signal(sfixba(0, Y_FORMAT))
    x = Signal(sfixba(0, X_FORMAT))
    clk = Signal(bool(0))
    reset = ResetSignal(1, active=1, isasync=False)
    dut = fir(y, x, clk, reset, COEFS)

    @instance
    def clock():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        yield clk.negedge
        reset.next = 0
        for s in list(SAMPLES) + [0.0] * 4:
            x.next = sfixba(s, X_FORMAT)
            yield clk.posedge
            yield delay(1)
            results.append(float(y))
        raise StopSimulation()

    return dut, clock, stimulus


def test_fir_matches_float_reference():
    results = []
    _recording_bench(results).run_sim(quiet=1)
    ref = _reference()
    assert len(results) == len(ref)
    for got, exact in zip(results, ref):
        assert abs(got - exact) <= LSB / 2, (got, exact)


@pytest.mark.parametrize('hdl', ['VHDL', 'Verilog'])
def test_fir_converts(hdl, tmp_path):
    y = Signal(sfixba(0, Y_FORMAT))
    x = Signal(sfixba(0, X_FORMAT))
    clk = Signal(bool(0))
    reset = ResetSignal(1, active=1, isasync=False)
    fir(y, x, clk, reset, COEFS).convert(hdl=hdl, path=str(tmp_path))
    ext = 'vhd' if hdl == 'VHDL' else 'v'
    assert (tmp_path / ('fir.' + ext)).exists()
