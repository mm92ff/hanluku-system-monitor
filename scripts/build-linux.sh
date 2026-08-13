#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python_bin="${HANLUKU_PYTHON:-${project_root}/.venv/bin/python}"

if [[ "$(uname -s)" != "Linux" ]]; then
    echo "The Linux artifact must be built on Linux." >&2
    exit 1
fi
if [[ ! -x "${python_bin}" ]]; then
    echo "Python environment not found: ${python_bin}" >&2
    exit 1
fi

cd "${project_root}"
env -u LD_LIBRARY_PATH "${python_bin}" -m PyInstaller \
    --noconfirm \
    --clean \
    packaging/linux.spec

artifact="${project_root}/dist/hanluku-system-monitor/hanluku-system-monitor"
if [[ ! -x "${artifact}" ]]; then
    echo "Linux artifact was not created: ${artifact}" >&2
    exit 1
fi

echo "Linux artifact created at ${artifact}"
