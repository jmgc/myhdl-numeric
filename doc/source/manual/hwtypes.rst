.. currentmodule:: myhdl

.. testsetup:: *

   from myhdl import *

.. _hwtypes:

***********************
Hardware-oriented types
***********************

Hardware design involves dealing with bits and bit-oriented operations. The
standard Python type :class:`int` has most of the desired features, but it
has no bit width and no support for indexing and slicing. MyHDL provides
the *numeric types* for this purpose. Each of them is a bit vector with a
fixed width, and its arithmetic follows the rules of the VHDL ``numeric_std``
and ``fixed_pkg`` packages:

``uintba``
    An unsigned integer: VHDL ``unsigned``, Verilog ``reg [n-1:0]``.

``sintba``
    A signed integer in two's complement: VHDL ``signed``, Verilog
    ``reg signed [n-1:0]``.

``sfixba``
    A signed fixed-point number: VHDL ``sfixed``. See :ref:`hwtypes-sfixba`.

``bitarray``
    Raw bits with no numeric meaning: VHDL ``std_logic_vector``. This is
    what :func:`concat` and :class:`ConcatSignal` return for bits that are
    not numeric. See :ref:`hwtypes-rawbits`.

All of them are mutable: their value can be changed after creation, through
slice assignment and augmented assignment. They are the types to use for
signals and variables in new designs. The older :class:`intbv` and
:class:`modbv` classes are deprecated; see :ref:`hwtypes-legacy`.

.. _hwtypes-uintba:

Unsigned and signed integers
============================

.. index:: single: uintba; basic usage
           single: sintba; basic usage

A ``uintba`` or a ``sintba`` is created from a value and a bit width::

    uintba(val, high)
    sintba(val, high)

*high* is the width in bits: the bits are indexed ``high-1`` down to ``0``.
The standard function :func:`len` gives the width, and the *min* and *max*
attributes give the range of values the width can represent. Following the
Python conventions, *min* is inclusive and *max* is exclusive:

    >>> a = uintba(24, 5)
    >>> a
    uintba(0x18, high=5)
    >>> len(a)
    5
    >>> a.min, a.max
    (0, 32)
    >>> s = sintba(-3, 4)
    >>> s
    sintba(-0x3, high=4)
    >>> s.min, s.max
    (-8, 8)

Instead of a width, the second argument can be another numeric object. The
new object then takes that object's format:

    >>> uintba(5, a)
    uintba(0x5, high=5)

A string of ``0`` and ``1`` characters gives both the value and the width;
underscores may separate groups of bits:

    >>> uintba('1010')
    uintba(0xa, high=4)
    >>> sintba('1010')
    sintba(-0x6, high=4)

.. index:: single: uintba; wrap-around

Wrap-around
-----------

A value that does not fit is wrapped to the width, as in hardware. An
:class:`int` given to a constructor (or assigned to a signal) that does not
fit also gives a :exc:`RuntimeWarning` ("Vector truncated"), as it is
usually a mistake: ``uintba(26, 4)`` is ``10``, and ``sintba(10, 4)`` is
``-6``, both with the warning. A ``sintba`` of *n* bits holds
``-2**(n-1)`` to ``2**(n-1) - 1``.

To wrap on purpose, say that you mean the bits: give raw bits, which have
no value to overflow, or resize a wider value. Neither warns:

    >>> sintba(bitarray(10, 4, 0))
    sintba(-0x6, high=4)
    >>> sintba(10, 5).resize(4)
    sintba(-0x6, high=4)

Arithmetic wraps silently, as the hardware does:

    >>> c = uintba(250, 8)
    >>> c += 10
    >>> c
    uintba(0x4, high=8)
    >>> n = sintba(7, 4)
    >>> n += 1
    >>> n
    sintba(-0x8, high=4)

This makes free-running counters and shift registers straightforward,
including with augmented assignment on variables::

    count = Signal(uintba(0, 8))
    ...
    count.next = count + 1          # wraps from 255 to 0

    shifter <<= 4                   # bits shifted out are lost

.. index:: single: uintba; arithmetic

Arithmetic
----------

The result width follows ``numeric_std``:

* ``+`` and ``-`` give the width of the wider operand, and wrap;
* ``*`` gives the sum of the operand widths, so a product never overflows;
* ``-`` (negation) and :func:`abs` of a ``sintba`` keep the width;
  negating a ``uintba`` raises :exc:`TypeError`.

    >>> uintba(5, 8) + uintba(3, 4)
    uintba(0x8, high=8)
    >>> uintba(5, 8) - uintba(6, 8)
    uintba(0xff, high=8)
    >>> uintba(5, 8) * uintba(3, 4)
    uintba(0xf, high=12)
    >>> sintba(-3, 4) * sintba(2, 4)
    sintba(-0x6, high=8)

An :class:`int` operand takes the format of the numeric operand, and
comparisons with integers work as expected:

    >>> uintba(5, 8) + 1
    uintba(0x6, high=8)
    >>> uintba(5, 8) < 6
    True

Bitwise operators (``&``, ``|``, ``^``, ``~``) work on numeric operands of
the same type; give an integer constant a format first, e.g.
``a & uintba(3, a)``.

A ``uintba`` with a ``sintba`` gives a ``sintba``, in either operand order:
the ``uintba`` is read as the ``sintba`` of its value, one bit wider, as
``sintba(u)`` does:

    >>> u, s = uintba(15, 4), sintba(-1, 4)
    >>> u * s
    sintba(-0xf, high=9)
    >>> s * u
    sintba(-0xf, high=9)
    >>> u & s
    sintba(0xf, high=5)

An in-place operator keeps the type of its target: ``u += s`` leaves a
``uintba``.

To change the width of a value explicitly, use :meth:`~uintba.resize`. It
sign-extends a ``sintba``:

    >>> uintba(12, 4).resize(8)
    uintba(0xc, high=8)
    >>> sintba(-3, 4).resize(8)
    sintba(-0x3, high=8)


.. _hwtypes-indexing:

Bit indexing
============

.. index:: single: bit indexing

As an example, we will consider the design of a Gray encoder. The following code
is a Gray encoder modeled in MyHDL::

   from myhdl import block, Signal, delay, always_comb, instance, uintba, bin

   @block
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

This code introduces a few new concepts. The string in triple quotes at the
start of the function is a :dfn:`doc string`. This is standard Python practice
for structured documentation of code.

.. index::
   single: decorator; always_comb
   single: wait; for a signal value change
   single: combinatorial logic

Furthermore, we introduce a third decorator: :func:`always_comb`.  It is used
with a classic function and specifies that the  resulting generator should wait
for a value change on any input signal. This is typically used to describe
combinatorial logic. The :func:`always_comb` decorator automatically infers
which signals are used as inputs.

Finally, the code contains bit indexing operations and an exclusive-or operator
as required for a Gray encoder. By convention, the lsb of a numeric object
has index ``0``, and indexing a single bit returns a :class:`bool`. An index
outside the width raises :exc:`IndexError`, which is why the msb is handled
on its own.

To verify the Gray encoder, we write a test bench that prints input and output
for all possible input values::

   @block
   def testBench(width):

       B = Signal(uintba(0, width))
       G = Signal(uintba(0, width))

       dut = bin2gray(B, G, width)

       @instance
       def stimulus():
           for i in range(2**width):
               B.next = uintba(i, width)
               yield delay(10)
               print("B: " + bin(B, width) + " | G: " + bin(G, width))

       return dut, stimulus

We use the conversion function :func:`bin` to get a binary string representation of
the signal values. This function is exported by the :mod:`myhdl` package and
supplements the standard Python :func:`hex` and :func:`oct` conversion functions.

As a demonstration, we run a simulation for a small width::

   tb = testBench(width=3)
   tb.run_sim()

The simulation produces the following output::

   % python bin2gray.py
   B: 000 | G: 000
   B: 001 | G: 001
   B: 010 | G: 011
   B: 011 | G: 010
   B: 100 | G: 110
   B: 101 | G: 111
   B: 110 | G: 101
   B: 111 | G: 100
   <class 'myhdl.StopSimulation'>: No more events


.. _hwtypes-slicing:

Bit slicing
===========

.. index::
   single: bit slicing
   single: concat(); example usage

For a change, we will use a traditional function as an example to illustrate
slicing.  The following function calculates the HEC byte of an ATM header. ::

   from myhdl import uintba, concat

   COSET = uintba(0x55, 8)

   def calculateHec(header):
       """ Return hec for an ATM header, represented as a 32-bit uintba.

       The hec polynomial is 1 + x + x**2 + x**8.
       """
       hec = uintba(0, 8)
       for bit in header[32:]:
           hec[8:] = concat(hec[7:2],
                            bit ^ hec[1] ^ hec[7],
                            bit ^ hec[0] ^ hec[7],
                            bit ^ hec[7]
                           )
       return hec ^ COSET

The code shows how slicing access and assignment is supported on the numeric
types. In accordance with the most common hardware convention, and unlike
standard Python, slicing ranges are downward. The code also demonstrates
concatenation: :func:`concat` of a ``uintba`` and some bits is a ``uintba``
as wide as all of them together. Iterating over a numeric object yields its
bits from the msb down.

As in standard Python, the slicing range is half-open: the highest index bit is
not included. Unlike standard Python however, this index corresponds to the
*leftmost* item. Both indices can be omitted from the slice. If the leftmost
index is omitted, the meaning is to access all higher order bits.  If the
rightmost index is omitted, it is ``0`` by default.

The half-openness of a slice may seem awkward at first, but it helps to avoid
one-off count issues in practice. For example, the slice ``hec[8:]`` has exactly
``8`` bits. Likewise, the slice ``hec[7:2]`` has ``7-2=5`` bits. You can think
about it as follows: for a slice ``[i:j]``, only bits below index ``i`` are
included, and the bit with index ``j`` is the last bit included.

A slice has the type of the object it is taken from, and its width is the
width of the slice:

    >>> a = uintba(0b110110, 6)
    >>> a[4:1]
    uintba(0x3, high=3)
    >>> a[4:1] = uintba(0b101, 3)
    >>> a
    uintba(0x3a, high=6)


.. _hwtypes-signed:

Unsigned and signed interpretation
==================================

.. index::
    single: sintba; reinterpreting bits

``.signed()`` and ``.unsigned()`` return raw bits (a ``bitarray``) with
the bits a constructor needs to read the right number afterwards: a
leading ``0`` whenever the number must come out non-negative.

=============  ================================  ===============================
Value          ``.signed()``                     ``.unsigned()``
=============  ================================  ===============================
raw bits       the same bits                     ``0`` + the bits
``uintba``     ``0`` + the bits                  ``0`` + the bits
``sintba``     the same bits                     ``0`` + the bits
=============  ================================  ===============================

Constructors read raw bits by their own signedness: ``uintba(...)`` as an
unsigned number, ``sintba(...)`` and ``sfixba(...)`` as two's complement.
Given a width, they extend the number to it. So ``.signed()`` followed by
a signed constructor gives the signed value, and ``.unsigned()`` followed
by any constructor gives the unsigned value. For the bits ``1100``:

    >>> u = uintba(12, 4)
    >>> u.signed()
    bitarray('01100', high=5, low=0)
    >>> sintba(u.signed())
    sintba(0xc, high=5)
    >>> s = sintba(-4, 4)
    >>> s.signed(), s.unsigned()
    (bitarray('1100', high=4, low=0), bitarray('01100', high=5, low=0))
    >>> sintba(s.signed()), sintba(s.unsigned())
    (sintba(-0x4, high=4), sintba(0xc, high=5))

The functions :func:`to_signed` and :func:`to_unsigned` do both steps at
once: ``to_signed(x)`` is ``sintba(x.signed())``, and ``to_unsigned(x)``
is the bits read as an unsigned number, a ``uintba`` of the same width.
They are functions, not methods, so that a ``bitarray`` never returns its
own subclasses:

    >>> to_signed(u), to_signed(s)
    (sintba(0xc, high=5), sintba(-0x4, high=4))
    >>> to_unsigned(s)
    uintba(0xc, high=4)

A numeric value given to a constructor of the other signedness behaves in
the same way: ``sintba(u)`` keeps the value of a ``uintba`` (one bit
wider), and ``uintba(s)`` reads the bits of a ``sintba`` as unsigned; a
wider ``uintba`` adds zeros.

    >>> sintba(u), uintba(s), uintba(s, 6)
    (sintba(0xc, high=5), uintba(0xc, high=4), uintba(0xc, high=6))

To read the bits of a ``uintba`` as two's complement, give the width: the
value wraps to it.

    >>> sintba(u, 4)
    sintba(-0x4, high=4)

An ``sfixba`` is always signed and there is no unsigned fixed-point type:
its ``.signed()`` returns a copy, its ``.unsigned()`` returns the absolute
value (see :meth:`sfixba.abs`). In the same way, ``to_signed(f)`` is a
copy and ``to_unsigned(f)`` the absolute value:

    >>> f = sfixba(-1.5, 4, -2)
    >>> to_signed(f), to_unsigned(f)
    (sfixba(-0x1.8, high=4, low=-2), sfixba(+0x1.8, high=5, low=-2))

The converted VHDL and Verilog give the same values.

As an example let's take an 8 bit wide data bus that would be modeled as
follows::

  data_bus = Signal(uintba(0, 8))

Now consider that a complex number is transferred over this data
bus. The upper 4 bits of the data bus are used for the real value and
the lower 4 bits for the imaginary value. As real and imaginary values
have a positive and negative value range, we can slice them off from
the data bus and convert them as follows::

 real.next = sintba(data_bus[8:4])
 imag.next = sintba(data_bus[4:])

where ``real`` and ``imag`` are ``Signal(sintba(0, 4))``.


.. _hwtypes-sfixba:

Fixed point: ``sfixba``
=======================

.. index:: single: sfixba; basic usage
           single: fixed point

An ``sfixba`` is a signed fixed-point number, as the VHDL ``sfixed`` type of
``IEEE.fixed_pkg``. It is created from a value and a *format*: the index of
the highest bit plus one (*high*) and the index of the lowest bit (*low*).
The integer bits, sign bit included, are ``high-1`` down to ``0``, and the
fraction bits ``-1`` down to *low*::

    sfixba(val, high, low)

For example, ``sfixba(1.25, 4, -4)`` has 4 integer bits and 4 fraction bits,
so it holds the values -8 .. 7.9375 in steps of 1/16:

    >>> a = sfixba(1.25, 4, -4)
    >>> a
    sfixba(+0x1.4, high=4, low=-4)
    >>> float(a), len(a), a.high, a.low
    (1.25, 8, 4, -4)

As with the integer types, an ``sfixba`` in place of *high* and *low*
gives its format. Without a format, the value takes the smallest one that
holds it:

    >>> fmt = sfixba(0, 6, -6)
    >>> sfixba(1.25, fmt)
    sfixba(+0x01.40, high=6, low=-6)
    >>> sfixba(0.375)
    sfixba(+0x.6, high=0, low=-3)

.. index:: single: sfixba; rounding
           single: sfixba; saturation

Rounding and saturation
-----------------------

A value that does not fit the format is rounded to the nearest
representable value and saturated to the largest one, as ``fixed_pkg`` does
by default:

    >>> float(sfixba(1.3, 4, -4))
    1.3125
    >>> float(sfixba(20.0, 4, -4))
    7.9375

The *overflow* and *rounding* arguments, or a ``fixmath`` object, choose
the other behaviors: wrapping instead of saturating, and truncation instead
of rounding:

    >>> float(sfixba(1.3, 4, -4, fixmath.overflows.saturate,
    ...              fixmath.roundings.truncate))
    1.25
    >>> float(sfixba(20.0, 4, -4, fixmath.overflows.wrap))
    4.0

.. index:: single: sfixba; arithmetic
           single: sfixba; resize

Arithmetic and resize
---------------------

Arithmetic never loses bits: the result format grows as in ``fixed_pkg``.
A sum has one more integer bit than the wider operand and the finer of the
two fraction widths; a product has the sum of the formats:

    >>> a = sfixba(1.25, 4, -4)
    >>> b = sfixba(-0.5, 2, -2)
    >>> a + b
    sfixba(+0x0.c, high=5, low=-4)
    >>> a * b
    sfixba(-0x00.a0, high=7, low=-6)

An :class:`int` or :class:`float` operand takes the format of the ``sfixba``
operand:

    >>> a + 0.5
    sfixba(+0x1.c, high=5, low=-4)

To store a result in a signal or variable of a given format, use
:meth:`~sfixba.resize`, with a format or with *high* and *low*. It rounds and
saturates like the constructor:

    >>> (a * a).resize(a)
    sfixba(+0x1.9, high=4, low=-4)
    >>> sfixba(7.5, 4, -4).resize(3, -2)
    sfixba(+0x3.c, high=3, low=-2)

``resize(high, low)`` rounds and saturates with the value's own modes,
``resize(fmt)`` with those of the format. The result of ``+``, ``-``, ``*``
and ``/`` has the default modes, as ``fixed_pkg``'s operators do, whatever
the operands':

    >>> w = sfixba(5.75, 6, -2, fixmath.overflows.wrap,
    ...            fixmath.roundings.truncate)
    >>> float(w.resize(3, 0)), float((w + w).resize(3, 0))
    (-3.0, 3.0)

``//`` gives the floor of the exact quotient, as an integer-valued
``sfixba``, and ``%`` the matching remainder. Dividing by zero saturates to
the largest value of the dividend's sign; ``fixed_pkg`` reports it as an
error in VHDL.

    >>> float(sfixba(3.6875, 8, -4) // sfixba(3.703125, 3, -6))
    0.0

:meth:`~sfixba.scalb` multiplies by a power of two by moving the binary point, so
it costs no hardware:

    >>> float(a.scalb(2))
    5.0

:func:`float` gives the value, and :func:`int` the value rounded to an
integer. Comparisons work with numbers and other ``sfixba`` values:

    >>> int(sfixba(2.75, 4, -4)), a > 1, a == 1.25
    (3, True, True)

.. index:: single: sfixba; bits

Bits and formatting
-------------------

Fraction bits have negative indices. A slice gives the bits as an
``sfixba`` with no fraction bits:

    >>> a[0], a[-2]
    (True, True)
    >>> a[2:-2]
    sfixba(+0x5., high=4, low=0)

:func:`str` and the format spec ``'b'`` give the bits with a binary point.
``'o'`` and ``'x'`` give them in octal and hexadecimal, as VHDL's
``to_ostring`` and ``to_hstring`` do: the integer part extended with the
sign bit and the fraction with zeros, to whole digits:

    >>> n = sfixba(-1.25, 4, -4)
    >>> str(a), format(n, 'b')
    ('0001.0100', '1110.1100')
    >>> format(a, 'x'), format(n, 'x'), format(n, 'o')
    ('1.4', 'e.c', '76.60')

``'f'`` gives the exact decimal value, with one decimal place per fraction
bit. A precision rounds it, half to even, and a width right-aligns it, as
for a float; ``'d'`` is refused, as for a float:

    >>> format(n, 'f'), format(n, '.1f'), format(n, '8.2f')
    ('-1.2500', '-1.2', '   -1.25')

A fixed-point design
--------------------

A fixed-point filter shows how the formats work together. In the
following 4-tap FIR filter, the products and the sum grow as needed, so
nothing overflows inside; only the output is rounded and saturated to its
format, by :meth:`~sfixba.resize`::

    from myhdl import block, always_seq, Signal, sfixba

    X_FORMAT = sfixba(0, 1, -11)     # -1 .. 1-2**-11
    Y_FORMAT = sfixba(0, 2, -11)
    COEF_FORMAT = sfixba(0, 1, -11)

    @block
    def fir(y, x, clk, reset, coefs):
        c0, c1, c2, c3 = [sfixba(c, COEF_FORMAT) for c in coefs]

        x1 = Signal(sfixba(0, x))
        x2 = Signal(sfixba(0, x))
        x3 = Signal(sfixba(0, x))

        @always_seq(clk.posedge, reset=reset)
        def logic():
            x1.next = x
            x2.next = x1
            x3.next = x2
            acc = c0 * x + c1 * x1 + c2 * x2 + c3 * x3
            y.next = acc.resize(y)

        return logic

The coefficients are constants of the block: the convertor writes them as
VHDL ``sfixed`` constants, and folds them as sized literals into the Verilog
arithmetic functions. The complete
example, with a test bench, is :file:`example/manual/fixedpoint.py`, and
its converted code is shown in :ref:`conv-usage-sfixba`.


.. _hwtypes-rawbits:

Raw bits
========

.. index:: single: bitarray; raw bits
           single: concat(); raw bits

When :func:`concat` is given bits that are not numeric (bools, :class:`int`
values with a width, or a :class:`ConcatSignal` of them), it returns raw
bits: a ``bitarray``. Raw bits have a width but no numeric meaning, so you
must say how to read them before doing arithmetic or comparing them:

* ``uintba(bits)`` and ``sintba(bits)`` read them as an unsigned or a two's
  complement number; :func:`to_unsigned` and :func:`to_signed` are the same
  readings. In the converted code they are a cast.
* :func:`int` gives the unsigned value.
* Comparing raw bits with a number, or using them in arithmetic, raises
  :exc:`TypeError`, which tells you to use ``uintba(...)`` or ``sintba(...)``
  of them. This holds for an ``sfixba`` too: ``bits + f`` raises, and
  ``sfixba(bits, f) + f`` says how to read them.
* Shifts keep the width: bits shifted out are lost.
* ``in`` looks at the bits one by one, as with an :class:`intbv`:
  ``1 in bits`` asks whether any bit is set, and ``0 in bits`` whether any
  is clear. It is not a test of the value, for raw bits or for a
  ``uintba`` or ``sintba``, and a string such as ``'1'`` is never found.

For example:

    >>> bits = concat(True, False, True, True)
    >>> bits
    bitarray('1011', high=4, low=0)
    >>> to_unsigned(bits)
    uintba(0xb, high=4)
    >>> to_signed(bits)
    sintba(-0x5, high=4)
    >>> 1 in bits, 0 in bits, '1' in bits
    (True, True, False)
    >>> 11 in to_unsigned(bits)
    False

A signal of raw bits is converted to VHDL as ``std_logic_vector``.



.. _hwtypes-legacy:

Legacy types: :class:`intbv` and :class:`modbv`
===============================================

.. index:: single: intbv; deprecated
           single: modbv; deprecated

.. deprecated:: 1.0
   :class:`intbv` and :class:`modbv` are deprecated: use ``uintba`` or
   ``sintba``. Creating one gives a :exc:`PendingDeprecationWarning`. Python
   hides this warning by default; show it with
   ``python -W default::PendingDeprecationWarning`` or in pytest's warnings
   summary. Both classes keep working, and a later release changes the
   warning to :exc:`DeprecationWarning`.

:class:`intbv` is an integer with bit-vector facilities. Its range is
constrained by *min* and *max* bounds, and a value outside them raises
:exc:`ValueError`. :class:`modbv` is an :class:`intbv` that wraps around
instead. Existing designs keep simulating and converting as before; signals
of :class:`intbv` accept ``uintba``, ``sintba`` and ``bitarray`` values.

To migrate a design:

==================================================  ===========================================
:class:`intbv` / :class:`modbv`                     numeric replacement
==================================================  ===========================================
``intbv(0)[8:]``                                    ``uintba(0, 8)``
``intbv(0, min=-8, max=8)``                         ``sintba(0, 4)``
``modbv(0)[8:]``                                    ``uintba(0, 8)``, which already wraps
``modbv(0, min=-2**(n-1), max=2**(n-1))``           ``sintba(0, n)``, which already wraps
``a.signed()`` on an unsigned :class:`intbv`        ``sintba(a)``
``intbv(0, min=-3, max=10)``                        see below
``modbv`` over a range that isn't a power of two    see below
==================================================  ===========================================

An :class:`intbv` range that isn't a power of two has no numeric equivalent,
because a numeric type always covers the full range of its width. Use the
smallest type that holds the range, and check the bounds in the design
where it matters, for example with ``assert -3 <= v < 10`` in a test bench,
or with an explicit clamp.

A :class:`modbv` over a range that isn't a power of two needs the modulo
written out, on a type wide enough for the range::

    count = Signal(uintba(0, 4))
    ...
    count.next = (count + 1) % 10      # or: 0 if count == 9 else count + 1

Bitwise operators on numeric types take numeric operands: where an
:class:`intbv` design wrote ``a & 3``, write ``a & uintba(3, a)``.
