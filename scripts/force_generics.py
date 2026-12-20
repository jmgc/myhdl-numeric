"""pytest plugin: run the conversion tests with toVHDL.use_generics = True."""
from myhdl import toVHDL


def pytest_configure(config):
    toVHDL.use_generics = True
