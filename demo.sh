#!/usr/bin/env bash
# Demo: bash demo.sh <data folder>
cd "$(dirname "$0")" || exit 1
DATA="${1:-data/coherent-clinical-data-csv}"
PY=.venv/bin/python
[ -x "$PY" ] || PY=python3
step() { printf '\n=== %s ===\n' "$1"; }

step "1. One command: raw files to private dataset"
$PY pipeline.py --data "$DATA" --out out || exit 1

step "2. The research question"
$PY query.py --saved research_question

step "3. A query that would single out a person is refused"
$PY query.py --diagnosis 427089005

step "4. Bad inputs (invented patients)"
$PY pipeline.py --data tests/bad_data --out out_bad || exit 1
cut -d, -f1-4 out_bad/rejected_rows.csv

step "5. All tests"
$PY -m pytest -q
