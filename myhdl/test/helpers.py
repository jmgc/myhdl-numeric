import pytest


class raises_kind:
    def __init__(self, exc, kind):
        self.exc = exc
        self.kind = kind

    def __enter__(self):
        return None

    def __exit__(self, *tp):
        __tracebackhide__ = True
        if tp[0] is None:
            pytest.fail("DID NOT RAISE")
        assert tp[1].kind == self.kind
        return issubclass(tp[0], self.exc)


@pytest.fixture
def restore_converters():
    """convert() leaves its settings (name, directory, ...) on toVHDL and
    toVerilog: put them back so the tests that follow are not affected."""
    from myhdl import toVHDL, toVerilog
    attrs = ('name', 'directory', 'no_testbench', 'timescale', 'trace')
    saved = [(c, a, getattr(c, a)) for c in (toVHDL, toVerilog)
             for a in attrs if hasattr(c, a)]
    yield
    for c, a, v in saved:
        setattr(c, a, v)
