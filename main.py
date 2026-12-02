#!/usr/bin/env python3
"""
Compatibility entry point for running AegisStack from a source checkout.

The supported way to run the tool is the installed `aegis` command:

    pip install aegisstack
    aegis --help

This shim exists so that `python main.py ...` keeps working for contributors
and for the scripts in the documentation. It simply delegates to the same
entry point the console script uses.
"""

import os
import sys

try:
    from aegisstack.cli import main
except ModuleNotFoundError:
    # Running from a checkout that has not been installed yet.
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
    from aegisstack.cli import main

if __name__ == "__main__":
    sys.exit(main())
