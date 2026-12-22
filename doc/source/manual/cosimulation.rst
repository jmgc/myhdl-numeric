.. currentmodule:: myhdl

.. _cosim:

***********************************
Co-simulation with Verilog and VHDL
***********************************


.. _cosim-intro:

Introduction
============

One of the most exciting possibilities of MyHDL\ is to use it as a hardware
verification language (HVL). A HVL is a language used to write test benches and
verification environments, and to control simulations.

Nowadays, it is generally acknowledged that HVLs should be equipped with modern
software techniques, such as object orientation. The reason is that verification
it the most complex and time-consuming task of the design process. Consequently,
every useful technique is welcome. Moreover, test benches are not required to be
implementable. Therefore, unlike with synthesizable code, there are no
constraints on creativity.

Technically, verification of a design implemented in another language requires
co-simulation. MyHDL is  enabled for co-simulation with any HDL simulator that
has a procedural language interface (PLI). The MyHDL\ side is designed to be
independent of a particular simulator, On the other hand, for each HDL simulator
a specific PLI module will have to be written in C. The ``cosimulation``
directory of the distribution contains modules for these simulators:

* Verilog: Icarus (``icarus``), Cver (``cver``), and ModelSim/Questa
  (``modelsim``, and ``modelsim-win`` for Windows).
* VHDL: GHDL (``ghdl``), and Questa/ModelSim through the Verilog module
  and a mixed-language wrapper (``modelsim/test_vhdl``). See
  :ref:`cosim-vhdl`.

Each directory has a Makefile that builds the module, and tests.


.. _cosim-hdl:

The HDL side
============

To introduce co-simulation, we will continue to use the Gray encoder example
from the previous chapters. Suppose that we want to synthesize it and write it
in Verilog for that purpose. Clearly we would like to reuse our unit test
verification environment.

To start, let's recall how the Gray encoder in MyHDL looks like::

   def bin2gray(B, G, width):
       """ Gray encoder.

       B -- input uintba signal, binary encoded
       G -- output uintba signal, gray encoded
       width -- bit width
       """

       @always_comb
       def logic():
           for i in range(width-1):
               G.next[i] = B[i+1] ^ B[i]
           G.next[width-1] = B[width-1]

       return logic

To show the co-simulation flow, we don't need the Verilog implementation yet,
but only the interface.  Our Gray encoder in Verilog would have the following
interface::

   module bin2gray(B, G);

      parameter width = 8;
      input [width-1:0]  B;     
      output [width-1:0] G;
      ....

To write a test bench, one creates a new module that instantiates the design
under test (DUT).  The test bench declares nets and regs (or signals in VHDL)
that are attached to the DUT, and to stimulus generators and response checkers.
In an all-HDL flow, the generators and checkers are written in the HDL itself,
but we will want to write them in MyHDL. To make the connection, we need to
declare which regs & nets are driven and read by the MyHDL\ simulator. For our
example, this is done as follows::

   module dut_bin2gray;

      reg [`width-1:0] B;
      wire [`width-1:0] G;

      initial begin
         $from_myhdl(B);
         $to_myhdl(G);
      end

      bin2gray dut (.B(B), .G(G));
      defparam dut.width = `width;

   endmodule

The ``$from_myhdl`` task call declares which regs are driven by MyHDL, and the
``$to_myhdl`` task call which regs & nets are read by it. These tasks take an
arbitrary number of arguments.  They are defined in a PLI module written in C
and made available in a simulator-dependent manner.  In Icarus Verilog, the
tasks are defined in a ``myhdl.vpi`` module that is compiled from C source code.


.. _cosim-myhdl:

The MyHDL side
==============

MyHDL supports co-simulation by a ``Cosimulation`` object.  A ``Cosimulation``
object must know how to run a HDL simulation. Therefore, the first argument to
its constructor is a command string to execute a simulation.

The way to generate and run an simulation executable is simulator dependent.
For example, in Icarus Verilog, a simulation executable for our example can be
obtained obtained by running the ``iverilog`` compiler as follows::

   % iverilog -o bin2gray -Dwidth=4 bin2gray.v dut_bin2gray.v

This generates a ``bin2gray`` executable for a parameter ``width`` of 4, by
compiling the contributing Verilog files.

The simulation itself is run by the ``vvp`` command::

   % vvp -m ./myhdl.vpi bin2gray

This runs the ``bin2gray`` simulation, and specifies to use the ``myhdl.vpi``
PLI module present in the current directory. (This is  just a command line usage
example; actually simulating with the ``myhdl.vpi`` module is only meaningful
from a ``Cosimulation`` object.)

We can use a ``Cosimulation`` object to provide a HDL version of a design to the
MyHDL simulator. Instead of a generator function, we write a function that
returns a ``Cosimulation`` object. For our example and the Icarus Verilog
simulator, this is done as follows::

   import os

   from myhdl import Cosimulation

   cmd = "iverilog -o bin2gray -Dwidth=%s bin2gray.v dut_bin2gray.v"

   def bin2gray(B, G, width):
       os.system(cmd % width)
       return Cosimulation("vvp -m ./myhdl.vpi bin2gray", B=B, G=G)

After the executable command argument, the ``Cosimulation`` constructor takes an
arbitrary number of keyword arguments. Those arguments make the link between
MyHDL Signals and HDL nets, regs, or signals, by named association. The keyword
is the name of an argument in a ``$to_myhdl`` or ``$from_myhdl`` call; the
argument is a MyHDL Signal.

With all this in place, we can now use the existing unit test to verify the
Verilog implementation. Note that we kept the same name and parameters for the
the ``bin2gray`` function: all we need to do is to provide this alternative
definition to the existing unit test.

Let's try it on the Verilog design::

   module bin2gray(B, G);

      parameter width = 8;
      input [width-1:0]  B;
      output [width-1:0] G;
      reg [width-1:0] G;
      integer i;
      wire [width:0] extB;

      assign extB = {1'b0, B}; // zero-extend input

      always @(extB) begin
         for (i=0; i < width; i=i+1)
           G[i] <= extB[i+1] ^ extB[i];
      end

   endmodule

When we run our unit test, we get::

   % python test_bin2gray.py 
   Check that only one bit changes in successive codewords ... ok
   Check that all codewords occur exactly once ... ok
   Check that the code is an original Gray code ... ok

   ----------------------------------------------------------------------
   Ran 3 tests in 2.729s

   OK

.. _cosim-vhdl:

Co-simulation with VHDL
=======================

The MyHDL side is the same for VHDL: a :class:`Cosimulation` object that
runs the simulator, with keyword arguments that link MyHDL signals to
HDL signals. The HDL side is simpler: VHDL has no ``$from_myhdl`` and
``$to_myhdl`` tasks, and none are needed. The ports of the top-level
entity are the interface:

* ``in`` ports are driven by MyHDL;
* ``out`` and ``inout`` ports are read back into MyHDL.

The design under test is therefore the top level itself, with no test
bench module around it. A VHDL version of the Gray encoder could be:

.. code-block:: vhdl

   library ieee;
   use ieee.std_logic_1164.all;

   entity bin2gray is
     generic (width : positive := 8);
     port (b : in  std_logic_vector(width-1 downto 0) := (others => '0');
           g : out std_logic_vector(width-1 downto 0));
   end entity;

   architecture rtl of bin2gray is
     signal extb : std_logic_vector(width downto 0);
   begin
     extb <= '0' & b;
     gen : for i in 0 to width-1 generate
       g(i) <= extb(i+1) xor extb(i);
     end generate;
   end architecture;

Ports can be ``std_logic``, ``std_logic_vector``, ``unsigned``,
``signed``, ``ufixed`` and ``sfixed``. Fixed-point values are exchanged
as their raw bits, so an ``sfixba`` signal and an ``sfixed`` port with
the same bounds carry the same value: ``sfixba(0, 4, -4)`` matches
``sfixed(3 downto -4)``.


.. _cosim-vhdl-ghdl:

With GHDL
---------

Build the module once with ``make`` in ``cosimulation/ghdl``; it gives
:file:`myhdl_vpi.vpi`. Then analyse and elaborate the design, and run the
executable with the module. Generics are set on the command line with
``-g``. GHDL reports VHDL names in lower case, so the keyword arguments
of :class:`Cosimulation` must be lower case too::

   % ghdl -a --std=08 bin2gray.vhd
   % ghdl -e --std=08 -o bin2gray bin2gray

.. code-block:: python

   from myhdl import Cosimulation

   VPI = "/path/to/cosimulation/ghdl/myhdl_vpi.vpi"

   def bin2gray(B, G, width):
       cmd = ['./bin2gray', '--vpi=' + VPI, '-gwidth=%d' % width]
       return Cosimulation(cmd, b=B, g=G)

As with Verilog, this function can replace the MyHDL ``bin2gray`` in the
existing unit test.


.. _cosim-vhdl-questa:

With Questa or ModelSim
-----------------------

In Questa and ModelSim, VPI does not reach VHDL signals. The VHDL entity
is instead placed in a small Verilog test bench that declares a reg per
input and a wire per output and passes them to ``$from_myhdl`` and
``$to_myhdl``, and the Verilog module :file:`myhdl_vpi.so` (``make`` in
``cosimulation/modelsim``) does the rest. This needs a licence that
allows mixed-language simulation.

For the Gray encoder, the wrapper is:

.. code-block:: verilog

   module dut_bin2gray;
      parameter width = 8;
      reg [width-1:0] b;
      wire [width-1:0] g;
      initial begin
         $from_myhdl(b);
         $to_myhdl(g);
      end
      bin2gray #(.width(width)) dut (.b(b), .g(g));
   endmodule

Compile both, and run ``vsim`` with the module and a do file
(:file:`cosim.do`, with the two lines ``run -all`` and ``quit``).
``-G`` sets the parameter of the wrapper, which passes it on to the
generic::

   % vlib work
   % vcom -2008 bin2gray.vhd
   % vlog dut_bin2gray.v

.. code-block:: python

   def bin2gray(B, G, width):
       cmd = ['vsim', '-c', '-quiet', '-pli', '/path/to/myhdl_vpi.so',
              '-do', 'cosim.do', '-Gwidth=%d' % width, 'dut_bin2gray']
       return Cosimulation(cmd, b=B, g=G)

The keyword arguments are the names of the regs and wires of the
wrapper. The helper :file:`cosimulation/modelsim/test_vhdl/_questa.py`
writes such wrappers from the signals and compiles everything; it can
be copied into a project.


.. _cosim-vhdl-converted:

Checking a converted design against its model
---------------------------------------------

A design converted with :func:`toVHDL` can be co-simulated like any
other VHDL. Analyse the generated package :file:`pck_*_myhdl_*.vhd`
before the design. :func:`toVHDL` turns the parameters of the top block
into constants, so there are no generics to set.

A strong check is to run the MyHDL design and the converted VHDL in the
same simulation, on the same inputs, and to compare their outputs every
cycle. Each gets its own output signals and shares the inputs::

   ref = dict(clk=clk, a=a, b=b, y=Signal(sfixba(0, 4, -3)))
   dut = dict(clk=clk, a=a, b=b, y=Signal(sfixba(0, 4, -3)))

   model = scaled_sum(**ref)                       # MyHDL
   cosim = Cosimulation(cmd, **dut)                # converted VHDL

   @always(delay(5))
   def clkgen():
       clk.next = not clk

   @instance
   def check():
       for i in range(500):
           a.next = ...
           b.next = ...
           yield clk.negedge
           assert dut['y'] == ref['y']
       raise StopSimulation

   Simulation(model, cosim, clkgen, check).run()

This compares the converted code, not only the design, so it also
catches conversion errors. Unlike :ref:`conv-testbench`, the test bench
stays in MyHDL and can use any Python.


.. _cosim-vhdl-existing:

Existing VHDL units in a MyHDL design
-------------------------------------

A MyHDL design can use an existing VHDL entity through a block with a
``vhdl_instance`` attribute (see :ref:`ref-conv-user`). In simulation,
the block's body is a MyHDL model of the unit. In conversion, no VHDL is
written for the block: the converted parent instantiates the existing
entity. With ``source``, the convertor reads the entity header and
checks the ports against the block::

   @block
   def scale(clk, x, y):
       """ Model of ip/scale.vhd: y <= x * 0.75, saturated, rounded. """
       @always(clk.posedge)
       def logic():
           y.next = (x * sfixba(0.75, 1, -2)).resize(y)
       return logic

   scale.vhdl_instance = dict(label='u_scale', source='ip/scale.vhd')

   @block
   def scaled_sum(clk, a, b, y):
       s = Signal(sfixba(0, 5, -4))

       @always(clk.posedge)
       def add():
           s.next = a + b

       u = scale(clk, s, y)
       return add, u

To test the real unit inside the real design, convert the design and
co-simulate it as above, against the MyHDL model. Analyse the package
first, then the existing units, then the converted design::

   % ghdl -a --std=08 pck_scaled_sum_myhdl_100.vhd ip/scale.vhd scaled_sum.vhd
   % ghdl -e --std=08 -o scaled_sum scaled_sum

Any mismatch between the model and the VHDL unit shows up as a failed
comparison. Only one :class:`Cosimulation` can take part in a
simulation, so several VHDL units are tested together this way, inside
the converted design, rather than one co-simulation each.


.. _cosim-restr:

Restrictions
============

In the ideal case, it should be possible to simulate any HDL description
seamlessly with MyHDL. Moreover the communicating signals at each side should
act transparently as a single one, enabling fully race free operation.

For various reasons, it may not be possible or desirable to achieve full
generality. As anyone that has developed applications with the Verilog PLI can
testify, the restrictions in a particular simulator, and the  differences over
various simulators, can be quite  frustrating. Moreover, full generality may
require a disproportionate amount of development work compared to a slightly
less general solution that may be sufficient for the target application.

Consequently, I have tried to achieve a solution which is simple enough so that
one can reasonably  expect that any PLI-enabled simulator can support it, and
that is relatively easy to verify and maintain. At the same time, the solution
is sufficiently general  to cover the target application space.

The result is a compromise that places certain restrictions on the HDL code. In
this section, these restrictions  are presented.


.. _cosim-pass:

Only passive HDL can be co-simulated
------------------------------------

The most important restriction of the MyHDL co-simulation solution is that only
"passive" HDL can be co-simulated.  This means that the HDL code should not
contain any statements with time delays. In other words, the MyHDL simulator
should be the master of time; in particular, any clock signal should be
generated at the MyHDL side.

At first this may seem like an important restriction, but if one considers the
target application for co-simulation, it probably isn't.

MyHDL supports co-simulation so that test benches for HDL designs can be written
in Python.  Let's consider the nature of the target HDL designs. For high-level,
behavioral models that are not intended for implementation, it should come as no
surprise that I would recommend to write them in MyHDL directly; that is one of
the goals of the MyHDL effort. Likewise, gate level designs with annotated
timing are not the target application: static timing analysis is a much better
verification method for such designs.

Rather, the targeted HDL designs are naturally models that are intended for
implementation, most likely through synthesis. As time delays are meaningless in
synthesizable code, the restriction is compatible with the target application.


.. _cosim-one:

One co-simulator per simulation
-------------------------------

A MyHDL simulation can contain only one :class:`Cosimulation` object.
To test several HDL units at once, put them in one HDL top level (for
VHDL, see :ref:`cosim-vhdl-existing`).

The interface is the set of signals named in ``$from_myhdl`` and
``$to_myhdl`` (Verilog) or the ports of the top-level entity (VHDL):
internal HDL signals cannot be reached directly.


.. _cosim-race:

Race sensitivity issues
-----------------------

In a typical RTL code, some events cause other events to occur in the same time
step. For example, when a clock signal triggers some signals may change in the
same time step. For race-free operation, an HDL must differentiate between such
events within a time step. This is done by the concept of "delta" cycles. In a
fully general, race free co-simulation, the co-simulators would communicate at
the level of delta cycles. However, in MyHDL co-simulation, this is not entirely
the case.

Delta cycles from the MyHDL simulator toward the HDL co-simulator are preserved.
However, in the opposite direction, they are not. The signals changes are only
returned to the MyHDL simulator after all delta cycles have been performed in
the HDL co-simulator.

What does this mean? Let's start with the good news. As explained in the
previous section, the concept behind MyHDL co-simulation implies that clocks are
generated at the MyHDL side.  *When using a MyHDL clock and its corresponding
HDL signal directly as a clock, co-simulation is race free.* In other words, the
case that most closely reflects the MyHDL co-simulation approach, is race free.

The situation is different when you want to use a signal driven by the HDL (and
the corresponding MyHDL signal) as a clock.  Communication triggered by such a
clock is not race free. The solution is to treat such an interface as a chip
interface instead of an RTL interface.  For example, when data is triggered at
positive clock edges, it can safely be sampled at negative clock edges.
Alternatively, the MyHDL data signals can be declared with a delay value, so
that they are guaranteed to change after the clock edge.


.. _cosim-impl:

Implementation notes
====================

   This section requires some knowledge of PLI terminology.


Enabling a simulator for co-simulation requires a PLI module written in C. In
Verilog, the PLI is part of the "standard".  However, different simulators
implement different versions and portions of the standard. Worse yet, the
behavior of certain PLI callbacks is not defined on some essential points.  As a
result, one should plan to write or at least customize a specific PLI module for
any simulator. The release contains modules for the simulators listed in
:ref:`cosim-intro`.

This section documents the current approach and status of the PLI module
implementation and some reflections on future implementations.


.. _cosim-icarus:

Icarus Verilog
--------------


.. _cosim-icarus-delta:

Delta cycle implementation
^^^^^^^^^^^^^^^^^^^^^^^^^^

To make co-simulation work, a specific type of PLI callback is needed. The
callback should be run when all pending events have been processed, while
allowing the creation of new events in the current time step (e.g. by the MyHDL
simulator).  In some Verilog simulators, the ``cbReadWriteSync`` callback does
exactly that. However, in others, including Icarus, it does not. The callback's
behavior is not fully standardized; some simulators run the callback before non-
blocking assignment events have been processed.

Consequently, I had to look for a workaround. One half of the solution is to use
the ``cbReadOnlySync`` callback.  This callback runs after all pending events
have been processed.  However, it does not permit to create new events in the
current time step.  The second half of the solution is to map MyHDL delta cycles
onto real Verilog time steps.  Note that fortunately I had some freedom here
because of the restriction that only passive HDL code can be co-simulated.

I chose to make the time granularity in the Verilog simulator a 1000 times finer
than in the MyHDL simulator. For each MyHDL time step, 1000 Verilog time steps
are available for MyHDL delta cycles. In practice, only a few delta cycles per
time step should be needed. Exceeding this limit almost certainly indicates a
design error; the limit is checked at run-time. The factor 1000 also makes it
easy to distinguish "real" time from delta cycle time when printing out the
Verilog time.


.. _cosim-icarus-pass:

Passive Verilog check
^^^^^^^^^^^^^^^^^^^^^

As explained before, co-simulated Verilog should not contain delay statements.
Ideally, there should be a run-time check to flag non-compliant code. However,
there is currently no such check in the Icarus module.

Just don't do this. It may appear to "work" but it really
won't as events will be missed over the co-simulation interface.


.. _cosim-cver:

Cver
----

MyHDL co-simulation is supported with the open source Verilog simulator Cver.
The PLI module is based on the one for Icarus and basically has the same
functionality. Only some cosmetic modifications were required.


.. _cosim-impl-verilog:

Other Verilog simulators
------------------------

The Icarus module is written with VPI calls, which are provided by the most
recent generation of the Verilog PLI. Some simulators may only support TF/ACC
calls, requiring a complete redesign of the interface module.

If the simulator supports VPI, the Icarus module should be reusable to a large
extent. However, it may be possible to improve on it.  The workaround to support
delta cycles described in Section :ref:`cosim-icarus-delta` may not be
necessary. In some simulators, the ``cbReadWriteSync`` callback occurs after all
events (including non-blocking assignments) have been processed. In that case,
the functionality can be supported without a finer time granularity in the
Verilog simulator.

There are also Verilog standardization efforts underway to resolve the ambiguity
of the ``cbReadWriteSync`` callback. The solution will be to introduce new, well
defined callbacks. From reading some proposals, I conclude that the
``cbEndOfSimTime`` callback would provide the required functionality.

The ``modelsim`` directory has a module for ModelSim and Questa. Users have
also reported using MyHDL co-simulation with the simulators from Aldec.


.. _cosim-impl-syscalls:

Interrupted system calls
------------------------

The PLI module uses ``read`` and ``write`` system calls to communicate between
the co-simulators. The implementation assumes that these calls are restarted
automatically by the operating system when interrupted. This is apparently what
happens on the Linux box on which MyHDL is developed.

It is known how non-restarted interrupted system calls should be handled, but
currently such code cannot be tested on the MyHDL development platform. Also, it
is not clear whether this is still a relevant issue with modern operating
systems. Therefore, this issue has not been addressed at this moment. However,
assertions have been included that should trigger when this situation occurs.

Whenever an assertion fires in the PLI module, please report it.  The same holds
for Python exceptions that cannot be easily explained.


.. _cosim-impl-vhdl:

VHDL
----

For usage, see :ref:`cosim-vhdl`.

GHDL
^^^^

The ``ghdl`` module uses the VPI of GHDL. VHDL has no user system
tasks, so the module registers a start-of-simulation callback that walks
the ports of the top-level entity: ``in`` ports make the ``FROM`` list,
``out`` and ``inout`` ports the ``TO`` list. From there on it uses the
same pipe protocol and the same scheduling as the Verilog modules, so
the MyHDL side is unchanged.

One MyHDL time unit is ``MYHDL_GHDL_SCALE`` femtoseconds (an environment
variable, default 1000000: 1 ns), and MyHDL delta cycles are 1 fs steps
in GHDL, as they are 1 ps steps in the Verilog modules. Values are read
and written as binary strings: a ``U``, ``X``, ``W`` or ``-`` bit makes
the signal read as its initial value, and a ``Z`` as ``None``.

GHDL does not run a read-only-synch callback that is registered before
the simulation starts, so the module enters time 0 with a zero-delay
callback first.

Questa and ModelSim
^^^^^^^^^^^^^^^^^^^

The VPI of Questa and ModelSim works on Verilog objects only. Rather than
a module for their VHDL interfaces (FLI or VHPI), the Verilog module is
reused through a mixed-language wrapper, as described in
:ref:`cosim-vhdl-questa`.

The tests in ``cosimulation/ghdl/test`` and
``cosimulation/modelsim/test_vhdl`` run both flows on hand-written VHDL
(``cosimulation/test/vhdl``) and on :func:`toVHDL` output, including a
design with an existing VHDL unit.
