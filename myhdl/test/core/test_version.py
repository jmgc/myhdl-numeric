"""The package has one version, from myhdl/_version.py."""
import os
import re

import myhdl
import myhdl.numeric


def test_version_consistent():
    path = os.path.join(os.path.dirname(myhdl.__file__), '_version.py')
    with open(path) as f:
        declared = re.search(r'__version__\s*=\s*"([^"]+)"', f.read()).group(1)
    assert declared == "1.0.0"
    assert myhdl.__version__ == declared
    assert not hasattr(myhdl.numeric, '__version__')
