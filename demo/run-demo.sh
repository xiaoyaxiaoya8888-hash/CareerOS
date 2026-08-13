#!/usr/bin/env sh
# CareerOS synthetic demo: rebuild demo data, then run the self-checking tour.
set -e
cd "$(dirname "$0")/.."
python demo/build_demo.py
python -m careeros demo
