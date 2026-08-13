#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python_bin="${HANLUKU_PYTHON:-${project_root}/.venv/bin/python}"

if [[ ! -x "${python_bin}" ]]; then
    echo "Python environment not found: ${python_bin}" >&2
    echo "Create it with: python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'" >&2
    exit 1
fi

cd "${project_root}"
exec env -u LD_LIBRARY_PATH "${python_bin}" -m hanluku_system_monitor "$@"
