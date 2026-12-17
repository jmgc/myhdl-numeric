# VHDL width generics from the Python source

Date: 2026-12-17
Branch base: `vhdl-verify-and-entity-fixes` (PR jmgc/myhdl-numeric#50)

## Intent

When the same MyHDL block is instantiated with different widths (for example
`spi_manager(..., width=16)` and `spi_manager(..., width=8)`), `toVHDL` writes
one entity per width (`spi_manager`, `spi_manager_1`). The goal is one entity
whose widths are generics, with the width passed in the `generic map` of each
instance. This reduces the number of entities and makes the diff between two
conversions smaller and easier to read.

The generic names come from the Python source: where the block computes a
width from one of its arguments (`width + 1`), the VHDL says `WIDTH + 1`.

## Where we are

- PR #50 merges entities whose generated text is identical, and with
  `toVHDL.use_generics = True` turns constants and ROMs of sub-entities into
  generics (`_entityGenerics`, `_usedConstants` in `_toVHDL.py`).
- In generator code, `getName` already writes a constant's name instead of its
  value when the name is in `constdict`.
- Widths are not covered: the analyzer only parses generator functions. The
  signals are created in the block function's body, which runs as Python, so
  the converter sees a `Signal` with 17 bits, not `width + 1`. Every width
  printed by `vhd_vector.toStr`, `vhd_unsigned.toStr`, `vhd_signed.toStr`,
  `vhd_sfixed.toStr`, `literal()` and the casts in `inferCast` is an integer.
- Array types are declared in the package with the element width in the name
  (`t_array_3_signed_13`, `vhd_array`).

In the generated `spi_amba_bridge_full_functional_test_verify` VHDL (Questa run
with generics), these pairs remain separate:

| Entities | Difference | Covered by |
|---|---|---|
| `spi_manager` / `_1` | widths 16/8 and 17/9 in declarations, initial values, `to_unsigned(0, N)` assignments, zero bit strings | stage 1 |
| `sparkle_manager` / `_1` | widths 13/33, array types `t_array_3_signed_13`/`_33`, zero bit strings in comparisons | stage 1 |
| `ads1282` / `_1` | port names differ (`clock`/`model_clock`), plus derived widths (`c_u2s(x, 16)`) and reset values | not mergeable (ports) |

## Goals

1. A sub-entity whose instances differ only in widths that the block computes
   from its integer arguments is written once, with those arguments as
   generics.
2. Widths read from the source keep their form: `width + 1` becomes
   `WIDTH + 1`, not a new generic.
3. Output with `use_generics = False` is unchanged byte for byte.
4. Output stays reproducible (same input, same text).

## Non-goals

- A block instantiated once gets no width generics unless it shares the
  entity with another instance; its widths may still be written in terms of
  its arguments (see "Single instance").
- The top-level entity keeps fixed widths (no instance gives generic values).
- Verilog output (`toVerilog`) is not changed.
- `case` choices are not parametrised (VHDL requires locally static choices).

## Anti-goals

- Two instances must never share an entity unless the VHDL of one, with the
  other's generic values, is exactly what the other would have been. A merge
  that changes behaviour is worse than no merge.
- No new requirement on how users write blocks: blocks the parser cannot read
  must convert exactly as today.

## Constraints

- VHDL-2008 is the target (`toVHDL.version = 2008`; ghdl, nvc and Questa run
  with `--std=08` / `-2008`).
- VHDL-2008 allows unconstrained ports and array types with an open element
  (`type t is array (natural range <>) of signed`), and has `maximum`.
- Width generics are `integer`, not `natural`: the bounds of a fixed-point
  type can be negative (`sfixed(3 downto -12)`, `sfixba(v, 3, -12)`), so an
  argument used as a left or right bound may have a negative value. Values
  above 2**31-1 are not possible for widths in practice, but literal values
  (not widths) above that must stay as bit-string literals, as today.

## Approaches considered

1. **Compare instances, name by value.** Convert as today, group instances
   whose text differs only in numbers, turn each varying number into a
   generic, and name it by matching its values against the call arguments.
   Small and safe, but the names are guesses and offsets (`W+1`) must be
   fitted from values.
2. **Read the widths from the source (chosen).** Parse the block function's
   body to learn each signal's width as an expression of the block's
   arguments, and carry that expression to every place a width is printed.
   Names and forms come from the code, not from values.
3. **User markers.** A decorator lists the arguments that are generics.
   Adds an API and still needs the same symbolic widths as approach 2.

Approach 2 was chosen by the user: the parser already knows names where
generator code uses arguments, and extending it to the block body gives exact
names. Approach 1's text comparison is kept as the merge gate (below).

## Design

### Symbolic widths

A width becomes a `_Width` value: an `int` subclass that also carries a VHDL
expression string (`"WIDTH + 1"`). Arithmetic between `_Width` and `int`
returns a `_Width` with the combined expression; `max`/`min` are replaced by
helpers that return `maximum(a, b)` when the two expressions differ. Any
operation that cannot keep the expression returns a plain `int`, and the
width is then printed as a number, as today.

The `toStr`/`literal` methods of `vhd_vector`, `vhd_unsigned`, `vhd_signed`
and `vhd_sfixed`, and the size arguments written by `inferCast` and the
conversion helpers (`to_unsigned`, `resize`, `c_u2s`, `c_s2u`, `c_n2u`, ...),
print the expression when the size is a `_Width`, and the number otherwise.

### Reading the block body (stage 1)

For each entity, the converter parses `inspect.getsource(entity.func)` and
looks at simple assignments in the body (not inside generators):

- `x = Signal(intbv(v)[hi:lo])`, `Signal(modbv(...)[...])`
- `x = Signal(uintba(v, n))`, `Signal(sintba(v, n))`, `Signal(sfixba(v, hi, lo))`
- `x = [Signal(...) for ...]` (lists of signals, for arrays)

Each width expression is evaluated twice: with the frame's values (it must
give the signal's actual width, else the expression is dropped), and
symbolically, where each name that is an integer argument of the block becomes
a generic reference (`width` → `WIDTH`) and every other name becomes its value.
The result is attached to the `Signal` object found under that name in the
frame locals. Anything else (helper functions, interfaces built elsewhere,
expressions with calls) is skipped and keeps its integer width.

### Variables in generators (stage 1)

Variables declared inside generators (`odata = uintba(0, width)` in an
`@always_seq`) get their type in `_analyze.py`. When the analyzer evaluates
such a constructor and the width argument is an expression of the block's
integer arguments, it builds the `_Width` the same way, so the variable is
declared as `unsigned(WIDTH - 1 downto 0)`. `spi_manager` needs this
(`output_value`, `odata` differ between its instances).

### Instances inside a parametrised block

The block body is parsed already, so the calls that create sub-blocks are
read too. When an argument of such a call is an expression of the parent's
integer arguments (`spi_manager(..., width + 1, ...)`), the instance's
`generic map` writes it in terms of the parent's generics
(`WIDTH => WIDTH + 1`) instead of a number. Otherwise the parents of a merged
child would always differ and only leaves would merge. When the expression
cannot be read, the number is written, and the parents stay separate.

### Widths taken from a signal

Where the converter writes a literal or a cast whose width is the width of a
named signal (the assignment target or the other operand of a comparison), it
uses that signal's `_Width`. For ports, whose width comes from the caller, the
width is written as `port'length` (or `'high`/`'low` for `sfixed`).

### Ports

In sub-entities with `use_generics`, ports of vector types are declared
unconstrained (`parallel_idata: in std_logic_vector`), and their width is
taken from the actual signal in the instance. Ports of the top-level entity
stay constrained.

### Array types

With `use_generics`, the package declares one array type per element kind and
length with an open element (`type t_array_3_signed is array (0 to 2) of
signed`), and signals use `t_array_3_signed(open)(WIDTH - 1 downto 0)`.
Without `use_generics`, array types are written as today.

### Bit-string literals

A literal whose width is a `_Width` with an expression is written as
`(others => '0')` when zero (where the context gives the type) or as
`to_unsigned(v, WIDTH)` / `to_signed(v, WIDTH)` otherwise, instead of a bit
string. Fixed-point literals are written as `to_sfixed(v, HIGH, LOW)`, where
either bound may be negative. Values that do not fit a VHDL `integer` (or,
for `to_unsigned`, a `natural`) keep their bit string, and then the entity
has a fixed width.

### Generics and merging

The entity's generics are its integer arguments that appear in its text as
generic references, plus the constants it already has today. An argument that
is both a width and a constant used in generator code is one generic: it is
`integer` when it is used as a width or as a fixed-point bound (which may be
negative), and keeps today's inferred type otherwise. When the upper-case name clashes with a
signal, port or other name in the entity (VHDL ignores case), the generic is
named with a `_G` suffix (`WIDTH_G`). As today, the
entity is written with a placeholder name and compared with the entities
already written; two instances share the entity only if their texts are
identical. The `generic map` of each instance gives its argument values.
Because a width that is not read from the source stays a number, two
instances whose widths could not all be expressed have different texts and
stay separate: the comparison is the safety net for every gap in the parser.

### Single instance

With `use_generics`, an entity instantiated once also gets its widths written
in terms of its arguments, with one `generic map`. The VHDL then reads like
the Python, and adding a second width later only changes the `generic map`.

### Stage 2: widths computed by the converter

Stage 1 covers declared widths and widths taken from a named signal. Stage 2
makes the width inference itself keep `_Width` expressions through `+`, `-`,
`*`, concatenation and `max`, so derived widths such as `c_u2s(x, 16)`
(width of `x` plus one) become `x'length + 1` or `WIDTH + 1`. Stage 2 is
planned after stage 1 is in use.

## Testing

- New tests in `myhdl/test/conversion/general/`:
  - a block with a `width` argument instantiated with two widths: one entity,
    two generic maps, `verify` passes with ghdl;
  - the same block once: widths written as `WIDTH...`, `verify` passes;
  - a block whose width comes from a helper function: two entities, as today;
  - an array of signals with two element widths: one entity.
- Full ghdl general and numeric suites with `use_generics` forced on (as done
  for PR #50: 122 and 375 passed), and with it off: output unchanged.
- iverilog suites unchanged (Verilog is not touched).
- Questa on spacehopper: `full_functional_test_verify` and the short set with
  generics on must pass. The expected result is `spi_manager` and
  `sparkle_manager` becoming one entity each (41 → 39 entities); this is an
  expectation, not a gate. If one stays split, the report names the width
  pattern in its source that the parser did not read.

## Calls made in the write-up (not discussed with the user)

- Variables in generators and `generic map` expressions for nested
  instances are in stage 1, because without them `spi_manager` would not
  merge and parents of merged children never would.
- An argument that is both a width and a constant is one generic, `integer`
  when used as a width or fixed-point bound (the user pointed out that
  fixed-point bounds can be negative); clashes get a `_G` suffix.
- The Questa entity count is an expectation, not a gate.

## Left to the builder

- The exact AST patterns accepted beyond the list above.
- The name format of the generics (the argument name in upper case is the
  default; it must pass `make_correct_identifier`).
- How `_Width` is threaded through `vhd_type` sizes in stage 1 without
  touching the inference (stage 2).
