VHDL cosimulation with Questa / ModelSim
========================================

The Verilog VPI module (../myhdl_vpi.so) also cosimulates VHDL designs,
through a mixed-language wrapper: _questa.py writes a Verilog module
that declares a reg per input and a wire per output, calls $from_myhdl /
$to_myhdl on them, and instantiates the VHDL entity. This needs a licence
that allows mixed-language simulation (Questa Prime/Core have it).

    cd .. && make                  # builds myhdl_vpi.so
    cd test_vhdl
    python test_all.py             # shared tests on cosimulation/test/vhdl
    python test_all_tovhdl.py      # shared tests on toVHDL output

Usage:

    questa_cosim('fixadd', inputs=dict(a=a, b=b), outputs=dict(y=y),
                 generics={'width': 8}, widths={...})

A port's width comes from its signal (sfixba, sintba, uintba, intbv with
a width, bool); give `widths` for signals without one. Fixed-point
values travel as raw bits.
