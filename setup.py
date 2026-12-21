""" myhdl's distribution and installation script. """

import ast
import fnmatch
import re
import os
import sys

from collections import defaultdict

if sys.version_info < (3, 10):
    raise RuntimeError("Python version >= 3.10 required.")


# Prefer setuptools over distutils
try:
    from setuptools import setup
except ImportError:
    from distutils.core import setup


_version_re = re.compile(r'__version__\s+=\s+(.*)')

with open('myhdl/_version.py', 'rb') as f:
    version = str(ast.literal_eval(_version_re.search(
        f.read().decode('utf-8')).group(1)))

data_root = 'share/myhdl'
cosim_data = defaultdict(list)
# the VHDL-93 implementation of fixed_pkg, for tools without VHDL-2008
cosim_data['vhdl'] = sorted(os.path.join('vhdl', f)
                            for f in os.listdir('vhdl') if f.endswith('.vhdl'))
for base, dir, files in os.walk('cosimulation'):
    for pat in ('*.c', 'Makefile*', '*.py', '*.v', '*.txt'):
        good = fnmatch.filter(files, pat)
        if good:
            cosim_data[base].extend(os.path.join(base, f) for f in good)

setup(
    name="myhdl-numeric",
    version=version,
    description="MyHDL including fixed point functionality",
    long_description=open('README.md', encoding='utf-8').read(),
    long_description_content_type='text/markdown',
    author="Jose M. Gomez",
    author_email="jm.gomez@ub.edu",
    url="https://github.com/jmgc/myhdl-numeric",
    packages=['myhdl', 'myhdl.conversion', 'myhdl.numeric'],
    python_requires='>=3.10',
    data_files=[(os.path.join(data_root, k), v) for k, v in cosim_data.items()],
    license="LGPL-2.1-or-later",
    license_files=["LICENSE.txt"],
    platforms='any',
    keywords="HDL ASIC FPGA hardware design",
    classifiers=[
        'Development Status :: 5 - Production/Stable',
        'Intended Audience :: Developers',
        'Topic :: Scientific/Engineering :: Electronic Design Automation (EDA)',
        'Operating System :: OS Independent',
        'Programming Language :: Python',
        'Programming Language :: Python :: 3',
        'Programming Language :: Python :: 3.10',
        'Programming Language :: Python :: 3.11',
        'Programming Language :: Python :: 3.12',
        'Programming Language :: Python :: 3.13',
    ]
)
