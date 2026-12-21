# intbv/modbv Deprecation Warnings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Constructing an `intbv` or a `modbv` in user code emits a `PendingDeprecationWarning` that points at the user's line. The library's own internal intbv creation never warns, and the docs say how to migrate.

**Architecture:** `intbv.__init__` warns and then calls a private `_setup`. A private classmethod `_internal` builds an instance without warning: `cls.__new__(cls)` followed by `_setup`. Every construction inside `_intbv.py` and `_modbv.py` uses it: slices, arithmetic, shifts, `__invert__`, `__copy__` and `__deepcopy__`. `__copy__` and `__deepcopy__` matter most, because `Signal` calls them on every update. The test suite keeps intbv as legacy-compatibility coverage, and `myhdl/test/conftest.py` filters out these two warnings.

**Tech Stack:** Python 3.10+, the `warnings` module, pytest (`pytest.warns`, the `filterwarnings` ini option).

**Spec:** `docs/superpowers/plans/2026-12-21-bitarray-base-for-intbv.md`, section "After this plan: what deprecation still needs (not in scope)". This plan amends that section in one way: the test suites are not migrated (see Global Constraints).

## Global Constraints

- Category: `PendingDeprecationWarning`. Switching to `DeprecationWarning` is a later release and is not part of this plan.
- Exact messages. The intbv message also goes out for any subclass of intbv other than modbv, with the class name substituted:
  - `"intbv is deprecated: use uintba (unsigned) or sintba (signed)"`
  - `"modbv is deprecated: use uintba or sintba, which wrap"`
- `stacklevel=2`: the warning's filename and line are those of the caller of `intbv(...)` or `modbv(...)`.
- Only an explicit call to the class warns. Internal construction never does: slicing, arithmetic, `copy`/`deepcopy`, Signal updates, simulation and conversion.
- The test suites stay on intbv, as legacy-compatibility coverage, and are not migrated. `myhdl/test/conftest.py` ignores both messages, and that is the only place they are filtered.
- No conversion-time warning: toVHDL and toVerilog emit nothing new for intbv signals.
- Do not stage `setup.py`, `myhdl/conversion/_verify.py.bak_20261217`, or the untracked generated bench files under `myhdl/test/conversion/`.
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Work on the branch `intbv-deprecation`, created from `numeric` (7804b2ff).

## Review Focus

1. The idiom `intbv(0)[8:]` warns exactly once. The slice must not warn a second time. Test: `test_slice_idiom_warns_once` (Task 1).
2. A `Signal(intbv(...))` that is updated in a simulation does not warn on each `deepcopy`. A warning there would flood every run. Test: `test_simulation_does_not_warn` (Task 2).
3. modbv wrap-around through `+=`, `-=`, `<<=` and slices gives the same values as before and does not warn. Test: `test_modbv_ops_do_not_warn` (Task 1).
4. Converting an intbv design emits no warning. Test: `test_conversion_does_not_warn` (Task 2).
5. The warning names the user's file, not `_intbv.py`. Test: `test_warning_points_at_caller` (Task 1).

---

### Task 1: Warn on construction, not on internal creation

**Files:**
- Modify: `myhdl/_intbv.py`
- Modify: `myhdl/_modbv.py`
- Modify: `myhdl/test/conftest.py`
- Test: `myhdl/test/core/test_intbv_deprecation.py` (create)

**Interfaces:**
- Produces:
  - `intbv._internal(val=0, min=None, max=None, _nrbits=0) -> intbv`, a classmethod. It returns an instance of `cls` and never warns.
  - `intbv._setup(self, val, min, max, _nrbits) -> None` holds the old `__init__` body.
  - `intbv.__init__` keeps its signature, `(self, val=0, min=None, max=None, _nrbits=0)`.

- [ ] **Step 1: Write the failing tests** in `myhdl/test/core/test_intbv_deprecation.py`. Use `warnings.catch_warnings(record=True)` with `simplefilter('always')` wherever a test checks for an absence of warnings or counts them. Helper: `_deprecations(rec)` returns the entries whose category is `PendingDeprecationWarning`.

```python
def test_intbv_warns():
    with pytest.warns(PendingDeprecationWarning,
                      match=r"^intbv is deprecated: use uintba \(unsigned\) or sintba \(signed\)$"):
        intbv(0, min=-8, max=8)

def test_modbv_warns():
    with pytest.warns(PendingDeprecationWarning,
                      match=r"^modbv is deprecated: use uintba or sintba, which wrap$"):
        modbv(0)[8:]

def test_subclass_warns_with_its_name():
    class mybv(intbv): pass
    with pytest.warns(PendingDeprecationWarning, match=r"^mybv is deprecated"):
        mybv(3)

def test_warning_points_at_caller():
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter('always')
        intbv(1)
    assert _deprecations(rec)[0].filename == __file__

def test_slice_idiom_warns_once():
    # record intbv(0)[8:] -> exactly 1 deprecation
    # record modbv(0)[8:] -> exactly 1 deprecation

def test_internal_ops_do_not_warn():
    a = intbv(5)[8:]; b = intbv(3, min=-8, max=8)   # built outside the record block
    # inside the record block, none of these may warn:
    #   a[4:], a[3], a + 1, 1 + a, a - 1, a * 2, a // 2, a % 3, a & 1, 1 | a,
    #   a ^ 1, a << 1, a >> 1, ~a, -b, abs(b), copy(a), deepcopy(a),
    #   a += 1, a[2:0] = 1, intbv._internal(7)
    # assert _deprecations(rec) == []

def test_modbv_ops_do_not_warn():
    m = modbv(250)[8:]
    # inside the record block: m += 10; m -= 3; m <<= 1; n = m[4:]; deepcopy(m)
    # assert _deprecations(rec) == []
    # assert (int(m), type(m), m.max) are the values the same ops gave before
    # this change (compute and pin them in the test: 250+10 wraps to 4,
    # 4-3 = 1, 1<<1 = 2; m is a modbv with max 256)

def test_internal_preserves_state():
    x = intbv._internal(5, min=0, max=16)
    assert type(x) is intbv and int(x) == 5 and x.min == 0 and x.max == 16 and len(x) == 4
    assert type(modbv._internal(0, _nrbits=8)) is modbv
```

- [ ] **Step 2: Run them and check they fail**

Run: `python -m pytest myhdl/test/core/test_intbv_deprecation.py -v`
Expected: FAIL. The warn tests report "DID NOT WARN", and `intbv._internal` raises AttributeError.

- [ ] **Step 3: Implement it in `myhdl/_intbv.py` and `myhdl/_modbv.py`**

`_intbv.py`:
- Move the body of `__init__` into `_setup`.
- `__init__` calls `warnings.warn(msg, PendingDeprecationWarning, stacklevel=2)` and then `self._setup(...)`. Pick `msg` from `type(self)`:
  - the modbv message for modbv and its subclasses (an `issubclass` check on a name looked up lazily, because `_modbv.py` imports `_intbv.py`);
  - otherwise the intbv message, with `type(self).__name__` in place of "intbv".
- `_internal`: `obj = cls.__new__(cls); obj._setup(val, min, max, _nrbits); return obj`.
- Replace every `intbv(...)` and `type(self)(...)` call in `_intbv.py` with `intbv._internal(...)` or `type(self)._internal(...)`. The current behaviour of each site stays the same. Today `__getitem__` and the operators return plain `intbv`, while `__copy__` and `__deepcopy__` return `type(self)`.

`_modbv.py`: replace the `modbv(...)` calls in `__getitem__` with `modbv._internal(...)`.

The existing guard `test_library_creates_no_intbv` in `myhdl/test/core/test_numeric_checks.py` still passes: it only allows `intbv(...)` calls inside these two files.

- [ ] **Step 4: Run them and check they pass**

Run: `python -m pytest myhdl/test/core/test_intbv_deprecation.py -v`
Expected: all PASS.

- [ ] **Step 5: Filter the warnings for the test suites**, in `pytest_configure` in `myhdl/test/conftest.py`:

```python
config.addinivalue_line("filterwarnings",
    "ignore:intbv is deprecated:PendingDeprecationWarning")
config.addinivalue_line("filterwarnings",
    "ignore:modbv is deprecated:PendingDeprecationWarning")
```

`pytest.warns` and `catch_warnings(record=True)` with `simplefilter('always')` still see the warnings, so the Step 1 tests keep passing.

- [ ] **Step 6: Run the core and numeric suites**

Run: `python -m pytest myhdl/test/core myhdl/numeric -q`
Expected: the counts from before this change (core: 368 passed and 1 xfailed, plus this task's new tests; numeric: 264 passed), and no `is deprecated` line in the warnings summary. Proof that internal creation stays silent comes from this task's tests and Task 2's, not from a command-line filter. A `-W` filter can't separate library frames from test frames, because both live under `myhdl.`.

- [ ] **Step 7: Commit**

```bash
git add myhdl/_intbv.py myhdl/_modbv.py myhdl/test/conftest.py myhdl/test/core/test_intbv_deprecation.py
git commit -m "intbv, modbv: PendingDeprecationWarning on construction"
```

---

### Task 2: Simulation and conversion stay silent

**Files:**
- Test: `myhdl/test/core/test_intbv_deprecation.py` (extend)
- Modify: any library file that the new tests show still constructs an intbv by calling the class: replace the call with `._internal(...)`.

**Interfaces:**
- Consumes: `intbv._internal` (Task 1). Its warning messages and category are given under Global Constraints.

- [ ] **Step 1: Write the failing-or-guarding tests.** Build the design (the signals, the `intbv(...)` calls) outside the record block, and run it inside the block. Then assert `_deprecations(rec) == []`.

```python
@block
def _counter(clk, q):           # q: Signal(modbv(0)[4:]); uses q.next = q + 1,
    ...                         # a slice q[2:0] and a local v = intbv(0)[4:]
                                # inside a @always_seq/@always block

def test_simulation_does_not_warn():
    # inside the record block: drive clk for 40 cycles with Simulation or
    # tb.run_sim(); assert q wrapped (its final value is pinned: 40 % 16 = 8,
    # under the design's update rule)

def test_conversion_does_not_warn(tmp_path):
    # inside the record block: inst.convert(hdl='VHDL', path=tmp_path) and
    # inst.convert(hdl='Verilog', path=tmp_path)
```

The local `v = intbv(0)[4:]` inside the generator is a user-level call. If simulation runs it, it warns, and that warning is correct. Only conversion must stay silent, because the analyzer reads the generator's source and never calls it. Put the local intbv in the design used by the conversion test only. The simulation design uses signal operations only.

- [ ] **Step 2: Run them**

Run: `python -m pytest myhdl/test/core/test_intbv_deprecation.py -k "simulation or conversion" -v`
Expected: PASS if Task 1 already covers every path. If a test fails, the failure names the library line that constructs an intbv. Fix that line in Step 3.

- [ ] **Step 3: Fix any path the tests show.** In the library, replace every construction by class call that comes from an intbv or modbv value with `type(x)._internal(...)`. Watch especially for `type(val)(...)` and `val.__class__(...)` in `myhdl/_Signal.py`, `myhdl/_ShadowSignal.py` and `myhdl/conversion/`. If nothing needed fixing, write "none" in the report.

- [ ] **Step 4: Run the conversion suites on their usual simulators**

Run: `python -m pytest myhdl/test/conversion/general --sim ghdl -q` and `python -m pytest myhdl/test/conversion/general --sim iverilog -q`
Expected: the same pass/fail set as on `numeric` at 7804b2ff, with no `is deprecated` warning in the summary.

- [ ] **Step 5: Commit**

```bash
git add myhdl/test/core/test_intbv_deprecation.py   # plus any library file fixed
git commit -m "intbv deprecation: simulation and conversion stay silent"
```

---

### Task 3: Manual and docs on numeric types

Extended by the user on 2026-12-21: "update the documentation to use numeric types, including the manual". Every manual chapter that teaches intbv/modbv is rewritten to teach `uintba`/`sintba` (and `bitarray` raw bits where concat/slices appear); intbv stays documented only in a "Legacy intbv and modbv" section of hwtypes.rst carrying the migration table below. Every rewritten snippet must run: snippets in `.. doctest::`/`>>>` form are checked by Step 3b.

**Files:**
- Modify: every `doc/source/manual/*.rst` that mentions intbv or modbv (conversion, conversion_examples, cosimulation, highlevel, hwtypes, reference, rtl, structure, unittest)
- Modify: `README.md` (numeric types are the default, intbv deprecated)
- Modify: `CHANGES.txt` (add to the "Unreleased" section)
- Modify: `doc/source/manual/hwtypes.rst` (a `.. deprecated::` note at the top of the intbv section, plus a migration subsection)
- Modify: `doc/source/manual/reference.rst` (a `.. deprecated::` line under the `intbv` and `modbv` entries)
- Modify: `myhdl/__init__.py` (the module docstring: mark intbv and modbv as deprecated, and fix "concat -- returns an intbv" so it says it returns a bitarray, or the numeric type of its first argument)

**Interfaces:**
- Consumes: the exact messages from Global Constraints.

- [ ] **Step 1: Write the migration content.** It appears in both CHANGES.txt and hwtypes.rst, which may have different wording but must give the same facts:

| intbv / modbv | numeric replacement |
|---|---|
| `intbv(0)[8:]` | `uintba(0, 8)` |
| `intbv(0, min=-8, max=8)` | `sintba(0, 4)` |
| `modbv(0)[8:]` (a power-of-two range) | `uintba(0, 8)`, which already wraps |
| signed `modbv` with `min=-2**(n-1), max=2**(n-1)` | `sintba(0, n)`, which already wraps |
| `intbv(0, min=-3, max=10)` (a range that isn't a power of two) | no equivalent. Use the smallest `sintba`/`uintba` that holds the range, and check the bounds in the design, e.g. `assert -3 <= v < 10` in a testbench or an explicit clamp |
| `modbv` over a range that isn't a power of two | no equivalent. Write the modulo in the design: `v.next = (v + 1) % 10` on a `uintba` wide enough for the range |

Also state these points:
- The warning is a `PendingDeprecationWarning` and is hidden by default. Show it with `python -W default::PendingDeprecationWarning` or with pytest's warnings summary.
- intbv keeps working.
- A later release changes it to `DeprecationWarning`.

- [ ] **Step 2: Build the docs and check they render**

Run: `make -C doc html 2>&1 | grep -iE "warning|error" | grep -iE "hwtypes|reference"`
Expected: no output. Pre-existing warnings in other files are not this task's.

- [ ] **Step 3: Check the docstring examples still run.** The hwtypes doctests construct intbv and will warn; the warning is hidden by default and doctest doesn't fail on it.

Run: `python -W error::PendingDeprecationWarning -c "import myhdl"`
Expected: exit 0. The import itself constructs no intbv.

- [ ] **Step 3b: Check the rewritten snippets.** Extract every `>>>` block of the touched rst files and run it.

Run: `python -m doctest -o NORMALIZE_WHITESPACE -o ELLIPSIS doc/source/manual/hwtypes.rst` (and each touched file with `>>>` examples)
Expected: no failures in the rewritten examples (pre-existing failures in untouched examples are listed in the ledger).

Run: `grep -c "intbv\|modbv" doc/source/manual/*.rst`
Expected: nonzero only in hwtypes.rst (legacy section) and reference.rst (the deprecated intbv/modbv entries).

- [ ] **Step 4: Commit**

```bash
git add README.md doc/source/manual/*.rst CHANGES.txt myhdl/__init__.py
git commit -m "docs: intbv/modbv deprecation and migration to uintba/sintba"
```

---

### Task 4: sfixba examples

Added by the user on 2026-12-21: "Add examples also for sfixba".

**Files:**
- Modify: `doc/source/manual/hwtypes.rst` (a "Fixed-point: sfixba" section: construction with integer and fraction bits, arithmetic growth, `resize` with rounding/overflow modes, slicing, format specs)
- Modify: `doc/source/manual/conversion_examples.rst` (a converted sfixba design)
- Create: `example/manual/fixedpoint.py` (a fixed-point FIR/multiply-accumulate block using `sfixba` signals)
- Test: `example/manual/test_fixedpoint.py` (simulation against a float reference within one LSB; VHDL and Verilog conversion succeed)

- [ ] **Step 1: Write `test_fixedpoint.py`** asserting the block's outputs equal `round(reference * 2**frac) / 2**frac` per sample, and that `inst.convert(hdl='VHDL')` and `inst.convert(hdl='Verilog')` succeed in `tmp_path`. Run it: FAIL (module missing).
- [ ] **Step 2: Write `fixedpoint.py`**; run the test: PASS. Run it through `--sim ghdl` and `--sim iverilog` co-verification with `myhdl.conversion.verify` if the simulators are present; record the outcome in the ledger.
- [ ] **Step 3: Write the manual sections**; every `>>>` example runs (doctest as in Task 3 Step 3b); `make -C doc html` gives no new warning for these files.
- [ ] **Step 4: Commit** `docs, example: sfixba fixed-point examples`.

---

### Task 5: Version 1.0 release preparation

Added by the user on 2026-12-21: "Prepare everything for the version 1.0 delivery".

**Files:**
- Modify: `myhdl/_version.py` (`__version__ = "1.0.0"`), `myhdl/__init__.py` (import `__version__` from `._version` instead of its own "0.11.45"), `myhdl/numeric/__init__.py` (drop its stale `__version__ = "0.1.dev0"`)
- Modify: `setup.py` (commit the user's Python 3.12/3.13 classifiers; packages list complete; python_requires matches the RuntimeError guard)
- Modify: `CHANGES.txt` ("Unreleased" becomes "1.0.0 (2026-12-21)"), `doc/source/whatsnew/` (a 1.0 page linked from the doc index), `README.md`

- [ ] **Step 1: Test** `test_version_consistent` in `myhdl/test/core/test_version.py`: `myhdl.__version__ == "1.0.0"` and equals the string in `myhdl/_version.py`. Run: FAIL.
- [ ] **Step 2: Make the version edits**; run: PASS.
- [ ] **Step 3: Release checks.** `python -m build` (or `python setup.py sdist bdist_wheel`) builds; installing the wheel in a scratch venv and `python -c "import myhdl, myhdl.numeric; print(myhdl.__version__)"` prints `1.0.0`; `make -C doc html` succeeds; the full core + numeric + conversion suites match their known baselines.
- [ ] **Step 4: Commit** `release: 1.0.0`. Tagging and publishing are NOT done: they are outward-facing and wait for the user.
