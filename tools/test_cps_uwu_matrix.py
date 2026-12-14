#!/usr/bin/env python3
"""Run all three CPS UwU workflows against every hash-bound stock image."""
import sys
from pathlib import Path
import test_release_regression as matrix
matrix.CASES={name:(name,[]) for name in ('cps-uwu','cps-uwu-moan','cps-uwu-groan')}
if '--harness' not in sys.argv:sys.argv.extend(['--harness',str(Path(__file__).with_name('test_cps_uwu_pair.py'))])
if __name__=='__main__':raise SystemExit(matrix.main())
