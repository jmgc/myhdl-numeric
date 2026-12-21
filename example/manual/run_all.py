"""Run every example script of this folder and report the failures.

Each script is run in its own Python process, in the current directory, so
the converted HDL lands where the command was started. The test_*.py files
are run with pytest. The exit status is 0 only if every script succeeded.

Usage: python run_all.py [name ...]
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# The scripts in the order of the manual, followed by any other script.
FIRST = ('hello1', 'hello2', 'greetings', 'bin2gray', 'bin2gray2',
         'GrayInc', 'hec', 'rs232', 'mux', 'mux2', 'inc', 'fsm', 'fsm2',
         'fsm3', 'queue', 'sparseMemory', 'fifo', 'rom', 'ram', 'custom')


def scripts():
    found = sorted(f[:-3] for f in os.listdir(HERE)
                   if f.endswith('.py') and f != os.path.basename(__file__))
    names = [n for n in FIRST if n in found]
    return names + [n for n in found if n not in names]


def command(name):
    path = os.path.join(HERE, name + '.py')
    if name.startswith('test_'):
        return [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                path]
    return [sys.executable, path]


def main():
    names = sys.argv[1:] or scripts()
    failures = []
    for name in names:
        info = "* %s.py *" % name
        print()
        print('*' * len(info))
        print(info)
        print('*' * len(info), flush=True)
        result = subprocess.run(command(name))
        if result.returncode != 0:
            failures.append(name)
    print()
    if failures:
        print("FAILED: " + ", ".join(failures))
        return 1
    print("All %d scripts ran successfully." % len(names))
    return 0


if __name__ == '__main__':
    sys.exit(main())
