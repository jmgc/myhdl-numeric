# VHDL Width Generics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** With `toVHDL.use_generics = True`, write the widths of a sub-entity as expressions of its integer arguments (read from the Python source), so instances that differ only in widths share one entity.

**Architecture:** A new module `myhdl/conversion/_widths.py` holds `_Width` (an `int` that also carries a VHDL expression), the parser of block bodies, and a registry that maps signals to their symbolic widths. `_toVHDL.py` fills the registry per entity, the VHDL type writers print `_Width` expressions, and the existing text-identity merge decides which instances share an entity. Stage 1 only (stage 2, symbolic width inference, is a later plan).

**Tech Stack:** Python 3.12+, `ast`, `inspect`; VHDL-2008; pytest with `--sim ghdl` (Mac) and `--sim vcom` (spacehopper).

**Spec:** `docs/superpowers/specs/2026-12-17-vhdl-width-generics-design.md`

## Global Constraints

- Everything new is active only when `toVHDL.use_generics` is `True` and the entity level is `> 1`. With `use_generics = False` the generated VHDL is byte-identical to the branch base.
- VHDL-2008 only (`toVHDL.version = 2008`).
- Width generics are `integer`, not `natural` (fixed-point bounds can be negative).
- Generic name: the argument name in upper case; if it clashes (case-insensitive) with any other name in the entity, append `_G`. It must pass `make_correct_identifier`.
- `str(w)`, `repr(w)`, `int(w)`, `hash(w)` and `==` of a `_Width` behave exactly as for the plain `int` (type names like `t_array_3_signed_13` and signatures must not change).
- A width the parser cannot read stays a plain `int`; two instances share an entity only if their generated text is identical (existing `key = (signature.name, text)` merge in `_toVHDL.py`).
- Output stays reproducible: generics sorted by name.
- Branch: `vhdl-width-generics`, created from `vhdl-verify-and-entity-fixes`. Do not push; do not touch `setup.py` (user's uncommitted change).

## Review Focus

1. A block that computes a width through a local variable (`w = width + 1; Signal(uintba(0, w))`) must still convert correctly (fixed width, no merge), not crash. Test in Task 2.
2. A width argument with a negative fixed-point bound (`sfixba(0, hi, -frac)`) must produce `integer` generics and simulate correctly. Test in Task 4.
3. An argument named like a signal ignoring case (`width` argument and a `WIDTH` signal) must get `WIDTH_G`. Test in Task 2.
4. An unconstrained `out` port must not have a default value (illegal in VHDL); the ghdl analysis catches it. Test in Task 6.
5. `use_generics = False` must give byte-identical output on the full ghdl general and numeric suites. Check in Task 8.

---

### Task 0: Branch and spec

**Files:**
- Add: `docs/superpowers/specs/2026-12-17-vhdl-width-generics-design.md`, `docs/superpowers/plans/2026-12-17-vhdl-width-generics.md`

- [ ] **Step 1: Create the branch and commit the spec and plan**

```bash
git switch -c vhdl-width-generics vhdl-verify-and-entity-fixes
git add -- docs/superpowers/specs/2026-12-17-vhdl-width-generics-design.md docs/superpowers/plans/2026-12-17-vhdl-width-generics.md
git commit -m "Design and plan for VHDL width generics" -- docs/superpowers/specs/2026-12-17-vhdl-width-generics-design.md docs/superpowers/plans/2026-12-17-vhdl-width-generics.md
```

Expected: `git status --short` still shows ` M setup.py` and nothing staged.

### Task 1: `_Width`

**Files:**
- Create: `myhdl/conversion/_widths.py`
- Test: `myhdl/test/conversion/toVHDL/test_widths.py`

**Interfaces:**
- Produces:
  - `class _Width(int)`: `_Width(value: int, expr: str, names: frozenset[str] = frozenset())`; attributes `expr: str`, `names: frozenset[str]` (generic names it uses).
  - Operators `+ - *` (both sides, with `int` or `_Width`) and unary `-` return `_Width`; `//`, `%`, `**` and everything else return plain `int`.
  - `vhdl(size: int) -> str`: `size.expr` for a `_Width`, else `str(int(size))`.
  - `width_max(a: int, b: int) -> int`, `width_min(a, b) -> int`: plain `max`/`min` for ints; for two `_Width` with different `expr`, a `_Width` with `expr = "maximum(a, b)"` / `"minimum(a, b)"`.
  - `names_of(*sizes) -> frozenset[str]`.

- [ ] **Step 1: Write the failing tests**

```python
from myhdl.conversion._widths import _Width, vhdl, width_max

W = _Width(16, "WIDTH", frozenset({"WIDTH"}))

def test_width_is_int():
    assert W == 16 and str(W) == "16" and hash(W) == hash(16)
    assert "t_%s" % W == "t_16"

def test_width_arithmetic_keeps_expression():
    assert vhdl(W + 1) == "WIDTH + 1" and (W + 1) == 17
    assert vhdl(W - 1) == "WIDTH - 1"
    assert vhdl(2 * W) == "2 * WIDTH"
    assert vhdl(1 - W) == "1 - WIDTH"
    assert vhdl(-W) == "-WIDTH"
    assert (W + 1).names == frozenset({"WIDTH"})

def test_width_parentheses():
    assert vhdl((W + 1) * 2) == "(WIDTH + 1) * 2"

def test_plain_int():
    assert vhdl(7) == "7" and type(W // 2) is int

def test_width_max():
    V = _Width(8, "N", frozenset({"N"}))
    assert vhdl(width_max(W, V)) == "maximum(WIDTH, N)" and width_max(W, V) == 16
    assert width_max(3, 5) == 5 and type(width_max(3, 5)) is int
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd myhdl/test/conversion/toVHDL && python -m pytest test_widths.py -q`
Expected: FAIL, `ModuleNotFoundError: myhdl.conversion._widths`.

- [ ] **Step 3: Implement `_Width`, `vhdl`, `width_max`, `width_min`, `names_of` in `myhdl/conversion/_widths.py`**

`_Width` is created with `int.__new__`. Parenthesise an operand whose `expr` contains `+` or `-` at top level when it is used in `*` or after a `-`. Adding 0 or multiplying by 1 returns the operand unchanged; a `_Width` op another `_Width` with the same `expr` folds (`W - W` may stay `WIDTH - WIDTH`; no simplifier is needed).

- [ ] **Step 4: Run the tests**

Run: `cd myhdl/test/conversion/toVHDL && python -m pytest test_widths.py -q`
Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add myhdl/conversion/_widths.py myhdl/test/conversion/toVHDL/test_widths.py
git commit -m "Add _Width: an int that carries its VHDL expression"
```

### Task 2: Reading widths from a block body

**Files:**
- Modify: `myhdl/conversion/_widths.py`
- Test: `myhdl/test/conversion/toVHDL/test_widths.py`

**Interfaces:**
- Consumes: `_Width` (Task 1).
- Produces:
  - `symbolic(node: ast.expr, values: dict[str, object], generics: dict[str, str]) -> int | None`: evaluates `Constant`, `Name`, `BinOp` (`+ - * //`), `UnaryOp` (`-`) and `len(name)`; a name in `generics` (python name → generic name) becomes `_Width(values[n], generics[n], {generics[n]})`, another int name its value; any other node → `None`.
  - `body_widths(func, values: dict[str, object], generics: dict[str, str]) -> dict[str, tuple[int, ...]]`: for each top-level `name = <ctor>` of the function body (not inside nested `def`), the symbolic size tuple: `Signal(intbv(v)[hi:lo])` / `modbv` → `(hi - lo,)`; `Signal(uintba(v, n))` / `sintba` → `(n,)`; `Signal(sfixba(v, hi, lo))` → `(hi, lo)`; `[Signal(...) for _ in range(k)]` → element sizes. An entry is kept only if every element is not `None`, at least one is a `_Width`, and the value matches the real object in `values[name]` (`len(sig)`, or `sig.high`/`sig.low` for sfixba). Keyword arguments are accepted by name.
  - `generic_names(argnames: list[str], values: dict[str, object], taken: set[str]) -> dict[str, str]`: the integer (non-bool) arguments mapped to upper-case names, with `_G` when the upper-case name is in `taken` (compared upper-case).

- [ ] **Step 1: Write the failing tests**

```python
import ast, textwrap
from myhdl import Signal, intbv
from myhdl.numeric import uintba
from myhdl.conversion._widths import symbolic, body_widths, generic_names, vhdl

def blk(clk, width):
    acc = Signal(uintba(0, width + 1))
    reg = Signal(intbv(0)[width:])
    w = width + 1
    tmp = Signal(uintba(0, w))
    fixed = Signal(uintba(0, 8))
    return ()

def test_body_widths():
    values = dict(width=16, acc=Signal(uintba(0, 17)), reg=Signal(intbv(0)[16:]),
                  w=17, tmp=Signal(uintba(0, 17)), fixed=Signal(uintba(0, 8)))
    got = body_widths(blk, values, {"width": "WIDTH"})
    assert vhdl(got["acc"][0]) == "WIDTH + 1"
    assert vhdl(got["reg"][0]) == "WIDTH"
    assert "tmp" not in got          # local name: no expression (Review Focus 1)
    assert "fixed" not in got        # no generic used

def test_body_width_mismatch_dropped():
    values = dict(width=16, acc=Signal(uintba(0, 5)), reg=Signal(intbv(0)[16:]),
                  w=17, tmp=Signal(uintba(0, 17)), fixed=Signal(uintba(0, 8)))
    assert "acc" not in body_widths(blk, values, {"width": "WIDTH"})

def test_generic_names_clash():
    assert generic_names(["clk", "width"], {"clk": Signal(bool(0)), "width": 8},
                         {"WIDTH"}) == {"width": "WIDTH_G"}
    assert generic_names(["en", "n"], {"en": True, "n": 3}, set()) == {"n": "N"}
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd myhdl/test/conversion/toVHDL && python -m pytest test_widths.py -q`
Expected: 3 failed with `ImportError`.

- [ ] **Step 3: Implement `symbolic`, `body_widths`, `generic_names`**

Parse with `myhdl._util._makeAST(func)` (it dedents). Unreadable source (`OSError`, `TypeError` from `inspect`) → return `{}`.

- [ ] **Step 4: Run the tests**

Expected: 8 passed.

- [ ] **Step 5: Commit**

```bash
git add myhdl/conversion/_widths.py myhdl/test/conversion/toVHDL/test_widths.py
git commit -m "Read signal widths from a block body as expressions of its arguments"
```

### Task 3: Width generics for declared signals

**Files:**
- Modify: `myhdl/conversion/_widths.py` (registry), `myhdl/conversion/_toVHDL.py`
- Test: `myhdl/test/conversion/general/test_width_generics.py`

**Interfaces:**
- Consumes: `body_widths`, `generic_names`, `vhdl`, `names_of`.
- Produces:
  - Registry in `_widths.py`: `reset_widths()`, `set_width(sig, sizes: tuple)`, `get_width(sig) -> tuple | None`. Keyed by `id(sig)`, storing `(sig, sizes)` so the id stays valid (`_Signal` has `__slots__`, no attributes can be added). `reset_widths()` is called where `_Label.reset()` is, once per conversion before the hierarchy loop.
  - `class _WidthGeneric`: `name: str`, `value: int`, `vhd_type = vhd_int()`; written by `_writeGenerics` as `NAME: integer` and by `_writeCompUnits` as `NAME => value`.
  - `vhd_entity.width_generics: dict[str, _WidthGeneric]` (python argument name → generic).
- Behaviour:
  - In the hierarchy loop of `_GenerateHierarchy.__call__` (near `_analyzeGens`, `_toVHDL.py:332`), when `use_generics` and `p_entity.level > 1`: `values = inspect.getargvalues(p_entity.frame).locals`, `generics = generic_names(argnames, values, taken)` where `taken` is the upper-cased names of the frame locals other than the arguments; `body_widths(p_entity.func, values, generics)` and `set_width` for each signal (each element for lists).
  - `inferVhdlObj` uses `get_width(obj)` instead of `len(obj)` / `(high - 1, low)` when set.
  - `vhd_vector.toStr`, `vhd_unsigned.toStr`, `vhd_signed.toStr`, `vhd_sfixed.toStr` print bounds with `vhdl(...)`.
  - `_entityGenerics` returns today's constants plus the `_WidthGeneric`s whose names occur in the entity text, sorted by name. Detect use with `names_of` over the sizes registered for the entity's signals, not by searching the text.
  - An argument that is both a width generic and a used constant (`constdict`) is written once, as the `_WidthGeneric`.

- [ ] **Step 1: Write the failing test**

```python
"""Instances that differ only in widths share one entity (toVHDL.use_generics)."""
import re
import pytest
from myhdl import Signal, intbv, always, instance, delay, StopSimulation, \
    conversion, toVHDL
from myhdl.conversion._verify import _simulators


def acc(dout, din, clk, width):
    total = Signal(intbv(0)[width + 1:])

    @always(clk.posedge)
    def logic():
        total.next = (total + din) % (1 << (width + 1))
        dout.next = total[width:]

    return logic


def acc_bench():
    clk = Signal(bool(0))
    d8 = Signal(intbv(0)[8:]); q8 = Signal(intbv(0)[8:])
    d4 = Signal(intbv(0)[4:]); q4 = Signal(intbv(0)[4:])
    u8 = acc(q8, d8, clk, 8)
    u4 = acc(q4, d4, clk, 4)

    @instance
    def clkgen():
        while True:
            yield delay(10)
            clk.next = not clk

    @instance
    def stimulus():
        for i in range(20):
            d8.next = (i * 37) % 256
            d4.next = i % 16
            yield clk.negedge
            print(int(q8), int(q4))
        raise StopSimulation()

    return u8, u4, clkgen, stimulus


def _vhdl(name):
    with open(name + ".vhd") as f:
        return f.read()


def _verify(bench, use_generics):
    if _simulators[conversion.verify.simulator].hdl != "VHDL":
        pytest.skip("VHDL feature")
    old = toVHDL.use_generics
    try:
        toVHDL.use_generics = use_generics
        assert conversion.verify(bench) == 0
    finally:
        toVHDL.use_generics = old
    return _vhdl(bench.__name__)


def test_two_widths_one_entity():
    text = _verify(acc_bench, True)
    assert re.findall(r'(?m)^entity (acc\w*) is', text) == ["acc"]
    assert re.search(r'WIDTH: integer', text)
    assert "unsigned(WIDTH + 1 - 1 downto 0)" in text or \
           "unsigned(WIDTH downto 0)" in text
    assert len(re.findall(r'WIDTH => [48]\b', text)) == 2


def test_two_widths_without_generics():
    text = _verify(acc_bench, False)
    assert len(re.findall(r'(?m)^entity (acc\w*) is', text)) == 2
```

(The second accepted form of the declaration depends on whether Task 1 folds `+ 1 - 1`; folding is not required.)

- [ ] **Step 2: Run it to see it fail**

Run: `cd myhdl/test/conversion/general && python -m pytest --sim ghdl test_width_generics.py -q`
Expected: `test_two_widths_one_entity` FAILS (two `acc` entities); `test_two_widths_without_generics` passes.

- [ ] **Step 3: Implement the registry, `_WidthGeneric`, the hierarchy hook, `inferVhdlObj` and the `toStr` changes**

- [ ] **Step 4: Run the test**

Expected: whichever of the two tests still fails names the next missing piece: the ports (`din`, `dout` have widths 8/4) are handled in Task 6, the literals in Task 4. Mark `test_two_widths_one_entity` with `pytest.mark.xfail(strict=True, reason="ports: task 6")` until Task 6, and add this narrower test that must pass now:

```python
def test_declared_width_is_symbolic():
    text = _verify(acc_bench, True)
    assert re.search(r'signal total: unsigned\(WIDTH', text)
```

- [ ] **Step 5: Run the existing suites**

Run: `cd myhdl/test/conversion/general && python -m pytest --sim ghdl -q -p no:cacheprovider` and the same in `../numeric`.
Expected: 122 + new tests passed, 375 passed (same as the branch base).

- [ ] **Step 6: Commit**

```bash
git add myhdl/conversion/_widths.py myhdl/conversion/_toVHDL.py myhdl/test/conversion/general/test_width_generics.py
git commit -m "VHDL: write declared signal widths as generics of the block's arguments"
```

### Task 4: Literals whose width is symbolic

**Files:**
- Modify: `myhdl/conversion/_toVHDL.py` (`vhd_vector.literal`, `vhd_unsigned.literal`, `vhd_signed.literal`, `vhd_sfixed.literal`, and the sizes printed by `inferCast` and by the conversion helpers `to_unsigned`, `to_signed`, `resize`, `c_u2s`, `c_s2u`, `c_n2u`, `c_l2u`… in `_ConvertVisitor`)
- Test: `myhdl/test/conversion/general/test_width_generics.py`

**Interfaces:**
- Consumes: `vhdl()`, `_Width`.
- Produces: no new names. Rules, applied only when the size (or a bound) is a `_Width`:
  - value 0 of `unsigned`/`signed`/`std_logic_vector`: `(others => '0')` where the type is known from context (assignment target, port default, signal initial value); otherwise `to_unsigned(0, EXPR)` / `to_signed(0, EXPR)` / `std_logic_vector(to_unsigned(0, EXPR))`.
  - other values: `to_unsigned(v, EXPR)` / `to_signed(v, EXPR)`; for `sfixed`: `to_sfixed(v, HIGH, LOW)`.
  - values that do not fit a VHDL `integer` (`to_signed`, `to_sfixed`) or `natural` (`to_unsigned`): keep today's bit string (the entity then keeps a fixed width).
  - every printed size argument (`to_unsigned(x, N)`, `resize(x, N)`, `c_u2s(x, N)`) uses `vhdl(N)`.

- [ ] **Step 1: Write the failing tests**

```python
from myhdl.numeric import sfixba

def fx(dout, din, clk, ibits, fbits):
    acc = Signal(sfixba(0, ibits, -fbits))

    @always(clk.posedge)
    def logic():
        if din < 0:
            acc.next = 0
        else:
            acc.next = din
        dout.next = acc

    return logic

def fx_bench():   # two instances: (4, 8) and (6, 10); stimulus prints float(dout)
    ...

def test_fixed_point_negative_bound():      # Review Focus 2
    text = _verify(fx_bench, True)
    assert "FBITS: integer" in text and "IBITS: integer" in text
    assert re.search(r'sfixed\(IBITS - 1 downto -FBITS\)', text)

def test_zero_literal_is_symbolic():
    text = _verify(acc_bench, True)
    entity = text[text.index("entity acc is"):]
    assert not re.search(r'"0{5,}"', entity)
```

`fx_bench` follows `acc_bench`: two `fx` instances with `sfixba` signals of matching bounds, 20 stimulus values including negatives, printing `float(dout)`. Write it with the fixed-point idioms already used in `myhdl/test/conversion/numeric/` (look there for how `sfixba` signals are driven and printed in verify benches).

- [ ] **Step 2: Run them to see them fail**

Run: `cd myhdl/test/conversion/general && python -m pytest --sim ghdl test_width_generics.py -q`
Expected: both new tests FAIL (bit strings in the entity; no `sfixed(IBITS …)`).

- [ ] **Step 3: Implement the literal rules**

- [ ] **Step 4: Run the tests**

Expected: new tests pass (the `xfail` from Task 3 still xfails).

- [ ] **Step 5: Run the existing suites** (as Task 3 Step 5). Expected: same counts.

- [ ] **Step 6: Commit**

```bash
git commit -am "VHDL: write literals of symbolic width with to_unsigned/to_signed/to_sfixed"
```

### Task 5: Variables inside generators

**Files:**
- Modify: `myhdl/conversion/_analyze.py` (`_analyzeGens`, `visit_Call` around line 800, `visit_Subscript` at line 1238, `visit_Assign` at line 723), `myhdl/conversion/_toVHDL.py` (the variable declarations writer and the `_analyzeGens` call at line 333)
- Test: `myhdl/test/conversion/general/test_width_generics.py`

**Interfaces:**
- Consumes: `symbolic`, `generic_names` (Task 2).
- Produces:
  - `_analyzeGens(top, absnames, generics: dict[str, str] | None = None)`; each generator tree gets `tree.width_generics = generics or {}`.
  - `tree.varwidths: dict[str, tuple]`: for `name = uintba(v, n)` / `sintba(v, n)` / `sfixba(v, hi, lo)` / `intbv(v)[hi:lo]` / `modbv(...)[...]` inside a generator, the symbolic sizes computed with `symbolic(arg_node, tree.symdict, tree.width_generics)`, kept only if they equal the real object's sizes and contain a `_Width`.
  - Variable declarations use `tree.varwidths[name]` for their `vhd` type when present (same rule as `get_width` in `inferVhdlObj`).

- [ ] **Step 1: Write the failing test**

```python
def mix(dout, din, clk, width):
    @always(clk.posedge)
    def logic():
        tmp = intbv(0)[width:]
        tmp[:] = din
        dout.next = tmp ^ din
    return logic

# mix_bench: two instances, widths 8 and 4, like acc_bench.

def test_variable_width_is_symbolic():
    text = _verify(mix_bench, True)
    assert re.search(r'variable tmp: unsigned\(WIDTH - 1 downto 0\)', text)
```

- [ ] **Step 2: Run it to see it fail** — Expected: FAIL, `variable tmp: unsigned(7 downto 0)`.
- [ ] **Step 3: Implement** — pass `generics` from the hierarchy loop (the dict computed in Task 3) to `_analyzeGens`.
- [ ] **Step 4: Run the test and the suites** — Expected: pass; suites unchanged.
- [ ] **Step 5: Commit** — `git commit -am "VHDL: symbolic widths for variables declared in generators"`

### Task 6: Unconstrained ports in sub-entities

**Files:**
- Modify: `myhdl/conversion/_toVHDL.py` (`_writeEntityHeader` at line 1759, `_writeCompDecls`, the port registry in the hierarchy loop)
- Test: `myhdl/test/conversion/general/test_width_generics.py`

**Interfaces:**
- Consumes: registry (`set_width`), `_Width`.
- Produces: in sub-entities with `use_generics`, each port of type `unsigned`, `signed`, `std_logic_vector` is registered with `_Width(len, "<port>'length")` (no generic names); `sfixed` ports with `(_Width(high, "<port>'high"), _Width(low, "<port>'low"))`. A port whose width is already registered from the body keeps that. The entity and component declarations write these ports unconstrained (`toStr(constr=False)`) and with no default value (Review Focus 4). Top-level ports are unchanged.

- [ ] **Step 1: Remove the `xfail` from `test_two_widths_one_entity` and add**

```python
def test_ports_unconstrained():
    text = _verify(acc_bench, True)
    entity = text[text.index("entity acc is"):text.index("end entity acc;")]
    assert re.search(r'din: in unsigned;', entity)
    assert re.search(r'dout: out unsigned\b(?! *:=)', entity)

def width_of(width):
    return width + 1

def helper(dout, din, clk, width):
    total = Signal(intbv(0)[width_of(width):])   # width from a helper: not read
    ...                                          # same logic as acc

def test_helper_width_stays_fixed():            # Review Focus 1, end to end
    text = _verify(helper_bench, True)           # widths 8 and 4
    assert len(re.findall(r'(?m)^entity (helper\w*) is', text)) == 2

def test_single_instance_symbolic():
    text = _verify(acc_single_bench, True)       # one acc, width 8
    assert re.findall(r'(?m)^entity (acc\w*) is', text) == ["acc"]
    assert "WIDTH => 8" in text
```

- [ ] **Step 2: Run them to see them fail** — Expected: both FAIL (`unsigned(7 downto 0)`).
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run the tests and the suites** — Expected: all `test_width_generics.py` tests pass; suites unchanged.
- [ ] **Step 5: Commit** — `git commit -am "VHDL: unconstrained ports in sub-entities with use_generics"`

### Task 7: Arrays with an open element and nested generic maps

**Files:**
- Modify: `myhdl/conversion/_toVHDL.py` (`vhd_array` at line 4954, the package writer, `_writeCompUnits` at line 2044), `myhdl/conversion/_widths.py`
- Test: `myhdl/test/conversion/general/test_width_generics.py`

**Interfaces:**
- Consumes: registry, `symbolic`, `generic_names`.
- Produces:
  - `vhd_array` with a `_Width` element size: the package declares `type t_array_<len>_<kind> is array(0 to <len-1>) of <kind>` (open element; `<kind>` is `unsigned`, `signed`, `std_logic_vector`, `sfixed`), once per length and kind; signals use `t_array_<len>_<kind>(open)(<expr> downto 0)` (sfixed: `(<high> downto <low>)`). Without a `_Width` element, today's types.
  - `body_instance_args(func, values, generics) -> dict[int, dict[str, int]]`: for top-level `name = callee(args...)` in a parent body whose result `values[name]` is a block instance, map `id(instance)` to the child's argument name → symbolic value (`_Width` or `int`), using `inspect.signature(callee)` to bind positional and keyword arguments.
  - `_writeCompUnits` writes `NAME => vhdl(value)` when the child generic's argument has a `_Width` in `body_instance_args` of the parent, else the number.

- [ ] **Step 1: Write the failing tests**

```python
def arr(dout, din, clk, width):
    regs = [Signal(intbv(0)[width:]) for _ in range(3)]
    ...   # shift din through regs, dout = regs[2]

def outer(dout, din, clk, width):
    return acc(dout, din, clk, width + 1) ...  # dout/din of width+1

def test_array_open_element():
    text = _verify(arr_bench, True)          # two widths
    assert re.findall(r'(?m)^entity (arr\w*) is', text) == ["arr"]
    assert re.search(r'array\(0 to 2\) of unsigned;', text)

def test_nested_generic_map():
    text = _verify(outer_bench, True)        # outer with widths 8 and 4
    assert re.findall(r'(?m)^entity (outer\w*) is', text) == ["outer"]
    assert "WIDTH => WIDTH + 1" in text
```

The `...` bodies follow `acc` and `acc_bench`; `regs` is driven in one `@always(clk.posedge)` generator.

- [ ] **Step 2: Run them to see them fail** — Expected: two `arr` entities; `WIDTH => 9`.
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run the tests and the suites** — Expected: pass; suites unchanged.
- [ ] **Step 5: Commit** — `git commit -am "VHDL: open-element arrays and generic maps from the parent's generics"`

### Task 8: Regression and Questa check

**Files:** none changed (fixes go back to the task that owns the code).

- [ ] **Step 1: ghdl, generics off, byte-identical output**

Generate all VHDL of `myhdl/test/conversion/general` and `numeric` with `--sim ghdl` on the branch base (`git archive vhdl-verify-and-entity-fixes myhdl cosimulation/icarus` into a scratch folder, copy `cosimulation/icarus/myhdl.vpi`) and on this branch, then `diff -r` the `.vhd` files.
Expected: no differences (Review Focus 5).

- [ ] **Step 2: ghdl with `use_generics` forced on**

Force it with a conftest plugin that sets `toVHDL.use_generics = True` (as done for PR #50) and run both suites.
Expected: general 122 + new passed, numeric 375 passed.

- [ ] **Step 3: iverilog suites**

Run `general` and `toVerilog` with `--sim iverilog`. Expected: 120 passed + skips, 146 passed.

- [ ] **Step 4: Questa on spacehopper**

Copy the branch's `myhdl` to `~/bist_cdc/myhdl-numeric-wgen` (never the shared fork) and run, with the setup in the `spacehopper-test-runs` memory note, at most 16 in parallel: `full_functional_test_verify` and the short set used for gen1, with `use_generics` forced on.
Expected: all pass. Count `^entity` in the generated `spi_amba_bridge_full_functional_test_verify_*.vhd`: 39 expected (41 before). If `spi_manager` or `sparkle_manager` stays split, diff the pair and report the source pattern that was not read.

- [ ] **Step 5: Report** the counts and the entity diff; no commit.
