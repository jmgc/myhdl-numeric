# Upstream Block API Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give myhdl-numeric the same block API as upstream MyHDL (`myhdl/myhdl` master, commit `15ff4fd9937bbd1fd97c64585e9b8e5239e6233e`, 14 Sep 2026): `@block` on class methods, `@block(skipname=True)`, `get_instance_ident()`, `OpenPort` and `HdlClass`, so code written for upstream runs unchanged.

**Architecture:** Port upstream's `block_decorator` / `_bound_function_wrapper` / `block()` into `myhdl/_block.py` on top of myhdl-numeric's own `_Block` (which keeps its frame-based sub-block discovery, `constdict`/`romdict`, `vhdl_entity_name`). Conversion naming stays myhdl-numeric's (instance names from caller locals, entity names from the function name, entity merging), so the generated VHDL of existing designs does not change. `skipname` blocks are flattened into their parent at hierarchy extraction. `OpenPort` and `HdlClass` are copied from upstream and wired into `_analyze.py`, `_toVHDL.py` and `_toVerilog.py`.

**Tech Stack:** Python 3.12+, `inspect`, `functools`, `weakref`; VHDL-2008 and Verilog; pytest with `--sim ghdl` and `--sim iverilog` (Mac) and `--sim vcom` (spacehopper).

**Verilog:** myhdl-numeric's `toVerilog`, like upstream's, writes one flat module and names internal signals from `_HierExtr.absnames`. So method blocks reach Verilog through the same hierarchy code as VHDL, `skipname` flattening (Task 5) removes the skipped level from the Verilog name prefixes as upstream intends, and `OpenPort` needs upstream's Verilog handling (Task 6). Baseline on the Mac (19 Dec 2026): `general --sim iverilog` run serially gives 122 passed, 19 skipped, 0 failed (with `-n 8` it gives 15 false failures, because iverilog's `topname.o`/`.v` files collide in one folder). The `toVerilog` folder's cosimulation tests fail before and after (no VPI module built: "Premature simulation end", then "Only a single cosimulator allowed"); they are out of scope.

**Spec:** none written. The requirements are this plan's Goal and Global Constraints, taken from the comparison of `myhdl/_block.py`, `_misc.py`, `_traceSignals.py`, `_hdlclass.py`, `_openport.py` and `conversion/` between upstream master and myhdl-numeric. Upstream reference copy: `git clone --depth 1 https://github.com/myhdl/myhdl` (referred to below as `UP/`).

## Global Constraints

- Public API identical to upstream: `from myhdl import block, OpenPort, HdlClass`; `@block`, `@block(skipname=True)`, `@block` on methods, `get_instance_ident()` on the owning object, `block_decorator.set_decorator_parameters(**kw)`.
- `_Block.name` follows upstream exactly (`func0`, `func1`, … made unique by `_uniqueify_name`; methods `f"{prefix}_{method}{n}"`; `None` for `skipname`). It is not used for conversion names.
- Every new conversion test runs with `--sim ghdl` and `--sim iverilog` (serially for iverilog).
- Generated VHDL and Verilog of every existing test is byte-identical before and after the port, with `toVHDL.use_generics` both `False` and `True` (checked in Task 1 and Task 8).
- Existing non-decorated method designs (`test_method.py`, `test_toplevel_method.py` in myhdl-numeric) keep working unchanged.
- Fix upstream's bug in `set_decorator_parameters` (`kwargs.items` → `kwargs.items()`); everything else copied with upstream behaviour.
- Branch: `upstream-block-api`, created from `vhdl-width-generics` (PR jmgc/myhdl-numeric#51, not merged yet). Do not push; do not touch `setup.py` (user's uncommitted change).

## Review Focus

1. A method block called on two objects of the same class in one design must give two VHDL instances that share one entity (merge), not two entity names. Test in Task 3.
2. The same method decorated with `@block` called as top level: the interface must not drop the first real port (myhdl-numeric's `_AnalyzeTopFuncVisitor` strips one argument for bound methods). Test in Task 3.
3. `convert()` / `verify_convert()` called twice on the same method block (the `_clear()` re-elaboration) must not raise "multiple drivers". Test in Task 3.
4. A `skipname` block nested two levels deep must disappear from both the VHDL entity list and the VCD scopes, and its generators must still be converted inside the parent. Test in Task 5.
5. An `OpenPort` on a sub-block output must produce `open` in the VHDL port map and no signal declaration, and ghdl must analyse it. Test in Task 6.

---

### Task 1: Baseline of generated HDL

**Files:**
- Create: `scripts/hdl_snapshot.sh`

**Interfaces:**
- Produces: `scripts/hdl_snapshot.sh <outdir>` — runs the general, numeric and toVHDL suites with `--sim ghdl` (generics off and on) and the general suite with `--sim iverilog` (serially), and copies every generated `*.vhd` into `<outdir>/{off,on}/<suite>/` and every `*.v` into `<outdir>/verilog/general/`, sorted by path. Used after every task and in Task 8.

- [ ] **Step 1: Create the branch** `git switch -c upstream-block-api vhdl-width-generics`.
- [ ] **Step 2: Write `scripts/hdl_snapshot.sh`.** Each suite runs in a fresh copy of the test folder under a temp dir (`--rootdir` set as in the previous plan), generics forced on with the `force_generics` pytest plugin (one-line `pytest_configure` setting `toVHDL.use_generics = True`, kept in `scripts/`).
- [ ] **Step 3: Run it.**
  Run: `scripts/hdl_snapshot.sh /tmp/hdl_base`
  Expected: general 141, numeric 375, toVHDL widths 10 passed in each mode; general iverilog 122 passed, 19 skipped; files written under `/tmp/hdl_base`.
- [ ] **Step 4: Commit** `git add scripts/hdl_snapshot.sh scripts/force_generics.py && git commit -m "scripts: snapshot of generated HDL for regression diffs"`.

### Task 2: The decorator (`block`, `block_decorator`, `_bound_function_wrapper`)

**Files:**
- Modify: `myhdl/_block.py`
- Modify: `myhdl/_misc.py` (add `isboundmethod`), `myhdl/conversion/_analyze.py` (import it from `_misc` instead of defining it)
- Test: `myhdl/test/core/test_block_decorator.py`

**Interfaces:**
- Produces: `block(func=None, **kwargs)`; `class block_decorator` with class attributes `skipname = False`, `ident_method = "get_instance_ident"`, `__get__(instance, owner)`, `__call__`, `set_decorator_parameters(**kwargs)`; `_bound_function_wrapper(bound_func, srcfile, srcline, skipname)`; `_uniqueify_name(proposed_name) -> str`; `_Block.__init__(self, func, deco, name, srcfile, srcline, skipname, *args, **kwargs)` with `self.skipname`; `myhdl._misc.isboundmethod(m) -> bool`.

- [ ] **Step 1: Write the failing tests** in `test_block_decorator.py`:

```python
def test_method_block_binds_self():          # C().hdl(a, b) returns a _Block, func is bound
def test_method_block_one_wrapper_per_object():  # o.hdl is o.hdl; C().hdl is not o.hdl
def test_names_follow_upstream():            # f() twice -> "f0", "f1"; method -> "C0_hdl0"
def test_get_instance_ident_prefix():        # object with get_instance_ident() -> "u_dac_hdl0"
def test_skipname_gives_none_name():         # @block(skipname=True) -> blk.name is None
def test_block_with_kwargs_is_subclass():    # block(skipname=True) returns a block_decorator subclass
def test_set_decorator_parameters():         # changes the class attribute
```

Each asserts exactly the value in its comment; names are checked after resetting `myhdl._block._name_set` and `_inst_name_set` in a fixture.

- [ ] **Step 2: Run them to see them fail.**
  Run: `cd myhdl/test/core && python -m pytest test_block_decorator.py -q`
  Expected: FAIL; `test_method_block_binds_self` with `TypeError: ... missing 1 required positional argument`.
- [ ] **Step 3: Port the decorator.** Copy `UP/myhdl/_block.py` lines 100–230 (name sets, `_uniqueify_name`, `_bound_function_wrapper`, `block_decorator`, `block`) into `myhdl/_block.py`, replacing myhdl-numeric's `_bound_function_wrapper` and `class block`. Keep myhdl-numeric's relative imports and `_simulator._blocks`. Add `skipname` to `_Block.__init__` and store it. Move `isboundmethod` to `_misc.py`.
- [ ] **Step 4: Run the tests to see them pass.** Same command. Expected: 7 passed.
- [ ] **Step 5: Run the suites and compare HDL.**
  Run: `scripts/hdl_snapshot.sh /tmp/hdl_t2 && diff -r /tmp/hdl_base /tmp/hdl_t2`
  Expected: same pass counts, no diff output.
- [ ] **Step 6: Commit** `git add myhdl/_block.py myhdl/_misc.py myhdl/conversion/_analyze.py myhdl/test/core/test_block_decorator.py && git commit -m "block: upstream decorator with method binding and skipname"`.

### Task 3: Method blocks through simulation and conversion

**Files:**
- Modify: `myhdl/_block.py` (`_inferInterface`, `_clear`)
- Test: `myhdl/test/conversion/general/test_method_block.py` (from `UP/.../general/test_method.py`), `test_toplevel_method_block.py` (from `UP/.../general/test_toplevel_method.py`), `test_class_defined_signals.py` (from upstream, same name)

**Interfaces:**
- Consumes: Task 2's bound `_Block` (`self.func` is a bound method, `self.args` excludes `self`).
- Produces: `_Block._inferInterface()` that passes `self.func.__self__` as first argument to `_analyzeTopFunc` when `isboundmethod(self.func)` (myhdl-numeric's visitor strips it); `_Block._clear()` that re-elaborates bound methods as upstream does (`self.func()` for `isHdlClass`, else `self.func(*args, **kwargs)`), after `_simulator.clear()`.

- [ ] **Step 1: Copy the three upstream test files** under the names above; change only imports that myhdl-numeric lacks. Add to `test_method_block.py`:

```python
def test_two_objects_one_entity(tmp_path, monkeypatch):
    # top instantiates HdlObj()._mfunc twice with equal widths
    # -> toVHDL.instance_entity maps both instances to the same entity name
def test_convert_twice():
    # top method block: convert(hdl='VHDL') twice raises nothing
```

- [ ] **Step 2: Run them to see them fail.**
  Run: `cd myhdl/test/conversion/general && python -m pytest --sim ghdl test_method_block.py test_toplevel_method_block.py test_class_defined_signals.py -q`
  Expected: failures in the top-level method tests (missing port / wrong argument count).
- [ ] **Step 3: Implement `_inferInterface` and `_clear`** as in Interfaces.
- [ ] **Step 4: Run them to see them pass.** Same command. Expected: all pass. A test that needs a feature from a later task (OpenPort, HdlClass) is marked `xfail(strict=True, reason="task N")`.
- [ ] **Step 5: HDL regression.** `scripts/hdl_snapshot.sh /tmp/hdl_t3 && diff -r /tmp/hdl_base /tmp/hdl_t3` (new test folders excluded). Expected: no diff.
- [ ] **Step 6: Commit** the files of this task with message `block: method blocks convert and verify`.

### Task 4: `get_instance_ident` and names in VCD traces

**Files:**
- Modify: `myhdl/_traceSignals.py`
- Test: `myhdl/test/core/test_traceSignals.py` (add cases)

**Interfaces:**
- Consumes: Task 2 names; myhdl-numeric `_HierExtr` names (caller locals).
- Produces: VCD scopes for method blocks named from the caller's local variable (myhdl-numeric rule), unchanged for functions.

- [ ] **Step 1: Write the failing test** `test_trace_method_block`: trace a bench that instantiates `o.hdl(...)` as `u_o`; assert the VCD contains `$scope module u_o $end` and the method's signals.
- [ ] **Step 2: Run it to see it fail.** Run: `cd myhdl/test/core && python -m pytest test_traceSignals.py -q -k method_block`. Expected: FAIL (error or missing scope).
- [ ] **Step 3: Fix `_traceSignals.py`** so a `_Block` whose `func` is bound is traced like any block (name from `dut.func.__name__` at top, `_HierExtr` names below).
- [ ] **Step 4: Run it to see it pass.** Same command. Expected: PASS; whole `test_traceSignals.py` passes.
- [ ] **Step 5: Commit** with message `traceSignals: method blocks`.

### Task 5: `skipname` blocks are flattened into their parent

**Files:**
- Modify: `myhdl/_block.py` (`_Block.__init__`: after `obj = func(...)`, replace every returned `_Block` with `skipname` by the contents of its `obj`, recursively, before `_revise_objs`)
- Modify: `myhdl/_traceSignals.py` (a level whose name is `None` opens no scope, as upstream lines 205–220)
- Test: `myhdl/test/conversion/general/test_skipname.py`

**Interfaces:**
- Consumes: Task 2 `_Block.skipname`.
- Produces: no `_Block` with `skipname=True` below the top in `_HierExtr.hierarchy`; its generators and sub-blocks belong to the parent entity.

- [ ] **Step 1: Write the failing tests:**

```python
def test_skipname_no_entity():      # bench -> wrap (skipname) -> inner block; toVHDL.vhdl_files has no "wrap" entity
def test_skipname_two_levels():     # skipname inside skipname: generators of both end up in the bench architecture; verify passes
def test_skipname_vcd():            # traced bench has no scope for the skipped level
```

- [ ] **Step 2: Run them to see them fail.** Run: `cd myhdl/test/conversion/general && python -m pytest --sim ghdl test_skipname.py -q`. Expected: FAIL (`wrap` entity present).
- [ ] **Step 3: Implement the flattening** as described in Files. Names of the lifted objects come from the skipped block's frame locals (they are its locals); the parent's `_revise_objs` must look them up there, so `_revise_objs` uses each element's own `callinfo.frame`, which it already does.
- [ ] **Step 4: Run them to see them pass.** Same command. Expected: 3 passed.
- [ ] **Step 5: HDL regression** as in Task 3. Expected: no diff.
- [ ] **Step 6: Commit** with message `block: skipname blocks are flattened into their parent`.

### Task 6: `OpenPort`

**Files:**
- Create: `myhdl/_openport.py` (copy of `UP/myhdl/_openport.py`)
- Modify: `myhdl/__init__.py` (export `OpenPort`), `myhdl/conversion/_toVHDL.py`, `myhdl/conversion/_toVerilog.py`
- Test: `myhdl/test/conversion/general/test_OpenPort.py` (from upstream)

**Interfaces:**
- Produces: `OpenPort()`; in VHDL, a port connected to an `OpenPort` is written `=> open` in the instance port map and gets no signal declaration; in Verilog (flat module, no port maps) it gets no `reg`/`wire` declaration and no assignment, as upstream (`UP/.../_toVerilog.py` lines 316, 1484–1490).

- [ ] **Step 1: Copy the test**, add `test_openport_vhdl_open`: convert `test_contrived_dff2`'s bench and assert the sub-instance port map contains `=> open` and no `signal` declaration whose name starts with `-- OpenPort`.
- [ ] **Step 2: Run it to see it fail.** Run: `cd myhdl/test/conversion/general && python -m pytest --sim ghdl test_OpenPort.py -q`. Expected: `ImportError: cannot import name 'OpenPort'`.
- [ ] **Step 3: Implement.** In `_toVHDL.py`: skip `-- OpenPort` signals in the signal-declaration writer (as `UP/.../_toVHDL.py` line 441) and write `open` in the component instantiation port map where the actual is an `OpenPort` (myhdl-numeric writes port maps itself, so this is new code; search for where actuals are printed in the instance writer).
- [ ] **Step 4: Run it to see it pass.** Same command, then with `--sim iverilog`; also with `--sim vcom` on spacehopper. Expected: all passed.
- [ ] **Step 5: Commit** with message `OpenPort from upstream`.

### Task 7: `HdlClass`

**Files:**
- Create: `myhdl/_hdlclass.py` (copy of `UP/myhdl/_hdlclass.py`)
- Modify: `myhdl/__init__.py` (export `HdlClass`), `myhdl/conversion/_analyze.py` (`_AnalyzeTopFuncVisitor.visit_FunctionDef`: `HdlClass` branch as `UP/.../_analyze.py` lines 1284–1292)
- Test: `myhdl/test/conversion/general/test_hdlclass.py`, `test_hdlclass0.py`, `test_hdlclass2.py` (from upstream)

**Interfaces:**
- Consumes: Task 3 `_clear` (`isHdlClass`), Task 5 flattening (`hdl()` and `hdlinstances()` are `skipname`).
- Produces: `HdlClass` with `hdl()`, `hdlinstances()`, `convert(**kwargs)` as upstream; ports of a nested `HdlClass` are the `_Signal` attributes of the object used by its generators.

- [ ] **Step 1: Copy the three tests.**
- [ ] **Step 2: Run them to see them fail.** Run: `cd myhdl/test/conversion/general && python -m pytest --sim ghdl test_hdlclass*.py -q`. Expected: `ImportError: cannot import name 'HdlClass'`.
- [ ] **Step 3: Implement.** `hdlinstances()` reads `inspect.getouterframes(frame)[3]`: check the call depth through Task 2's wrapper matches upstream (wrapper `__call__` → `_Block.__init__` → method); if myhdl-numeric adds a frame, adjust the index and record a ruling.
- [ ] **Step 4: Run them to see them pass.** Same command. Expected: all passed.
- [ ] **Step 5: Commit** with message `HdlClass from upstream`.

### Task 8: Full regression

- [ ] **Step 1:** `scripts/hdl_snapshot.sh /tmp/hdl_final && diff -r /tmp/hdl_base /tmp/hdl_final` (new test folders excluded). Expected: no diff in `.vhd` or `.v`; general and numeric counts = base + new tests, 0 failed, in both generics modes; general iverilog = 122 + new tests passed, 0 failed.
- [ ] **Step 2:** Core suite: `cd myhdl/test/core && python -m pytest -q`. Expected: 0 failed.
- [ ] **Step 3:** On spacehopper, with a copy of the branch on `PYTHONPATH` (never the shared fork while runs use it): `--sim vcom` for `general`. Expected: 0 failed.
- [ ] **Step 4:** Commit any remaining test data; write the PR text listing the rulings.
