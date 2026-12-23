<p align="center"><img src="https://raw.githubusercontent.com/jmgc/myhdl-numeric/numeric/doc/source/_static/logo.svg" alt="MyHDL-numeric" width="300"></p>

MyHDL-numeric 1.0
=================

[![Join the chat at https://gitter.im/jandecaluwe/myhdl](https://badges.gitter.im/Join%20Chat.svg)](https://gitter.im/jandecaluwe/myhdl?utm_source=badge&utm_medium=badge&utm_campaign=pr-badge&utm_content=badge)

What is MyHDL-numeric?
----------------------

MyHDL-numeric is an enhancement of the [MyHDL](http://www.myhdl.org)
package which provides support for **multiple VHDL entities**
([MEP110](http://dev.myhdl.org/meps/mep-110.html))
and **numeric types with fixed-point numbers**
([MEP111](http://dev.myhdl.org/meps/mep-111.html)).

The numeric types are bit vectors of a fixed width whose arithmetic follows
the VHDL `numeric_std` and `fixed_pkg` packages, in simulation and in the
converted code:

* `uintba`: unsigned integer (VHDL `unsigned`)
* `sintba`: signed integer (VHDL `signed`)
* `sfixba`: signed fixed point (VHDL `sfixed`)
* `bitarray`: raw bits (VHDL `std_logic_vector`), as returned by `concat`

They convert to VHDL and to Verilog. VHDL output is VHDL-2008 and uses the
IEEE `fixed_pkg`; for tools without it, the `vhdl` directory has the VHDL-93
compatible implementation. The implementation also takes into account the
correction presented in
[DOI: 10.13140/RG.2.2.33860.42884](https://dx.doi.org/10.13140/RG.2.2.33860.42884).

```python
from myhdl import block, always_seq, Signal, ResetSignal, sfixba

@block
def accumulator(acc, x, clk, reset):
    @always_seq(clk.posedge, reset=reset)
    def logic():
        acc.next = (acc + x).resize(acc)
    return logic

acc = Signal(sfixba(0, 8, -8))
x = Signal(sfixba(0, 4, -8))
clk = Signal(bool(0))
reset = ResetSignal(0, active=1, isasync=False)
accumulator(acc, x, clk, reset).convert(hdl='VHDL')
```

`intbv` and `modbv` are deprecated in favour of `uintba` and `sintba`; they
keep working and give a `PendingDeprecationWarning`. See `CHANGES.txt` for
the migration.

Examples of the numeric types can be found under `example/cordic` and in
`example/manual/fixedpoint.py`.

License
-------
MyHDL is available under the LGPL license.  See `LICENSE.txt`.

Installation
------------
MyHDL-numeric needs Python 3.10 or later. Install it from a checkout with:

```
pip install .
```

You can test the installation as follows:

```
cd myhdl/test/core
pytest
```

The conversion tests need an HDL simulator: GHDL for VHDL, Icarus Verilog
for Verilog:

```
cd myhdl/test/conversion/general
pytest --sim ghdl
pytest --sim iverilog
```

With [tox](https://tox.wiki), `tox` runs the core and numeric tests on
Python 3.10 to 3.13, `tox -e ghdl` and `tox -e iverilog` the conversion
tests, and `tox -e docs` builds the documentation and runs its doctests.

To install co-simulation support, go to the directory
`cosimulation/<platform>` for your target platform and follow the
instructions in the `README.txt` file.
