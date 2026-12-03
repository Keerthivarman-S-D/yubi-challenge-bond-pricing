#!/usr/bin/env sh
# Zero-setup entry point, POSIX shell. Equivalent to `python3 run.py demo`.
set -eu
cd "$(dirname "$0")"
PYTHONPATH=src exec python3 -m bondengine "${@:-demo}"
