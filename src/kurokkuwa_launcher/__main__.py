"""Run with: PYTHONPATH=src python3 -m kurokkuwa_launcher [--default-keys]"""
import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main())
