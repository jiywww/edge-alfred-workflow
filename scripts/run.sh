#!/bin/bash
# Run one of the workflow's Python scripts with the configured interpreter.
# Usage: run.sh <script.py> [args...]
#
# PYTHON_PATH (workflow configuration) wins when it is executable; otherwise
# the first Python 3 found among the usual locations is used.

script="$1"; shift
dir="$(cd "$(dirname "$0")" && pwd)"

py=""
for cand in "${PYTHON_PATH:-}" /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
    if [ -n "$cand" ] && [ -x "$cand" ]; then py="$cand"; break; fi
done

if [ -z "$py" ]; then
    echo '{"items":[{"title":"Python 3 not found","subtitle":"Set Python Path in the workflow configuration","valid":false}]}'
    echo "Python 3 not found; set PYTHON_PATH" >&2
    exit 1
fi

exec "$py" "$dir/$script" "$@"
