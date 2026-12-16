#!/usr/bin/env python3
"""Точка входа для запуска из исходников: ``python main.py [--demo]``."""

from __future__ import annotations

import sys

from mandarin.app import run

if __name__ == "__main__":
    sys.exit(run(sys.argv))
