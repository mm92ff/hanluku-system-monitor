#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
python_bin="${HANLUKU_PYTHON:-${project_root}/.venv/bin/python}"
bundle_root="${project_root}/dist/hanluku-system-monitor"

if [[ ! -x "${bundle_root}/hanluku-system-monitor" ]]; then
    echo "Linux bundle is missing: ${bundle_root}" >&2
    exit 1
fi
if [[ ! -x "${python_bin}" ]]; then
    echo "Python interpreter is missing: ${python_bin}" >&2
    exit 1
fi

version="$(
    "${python_bin}" -c \
        'from importlib.metadata import version; print(version("hanluku-system-monitor"))'
)"
architecture="$(uname -m)"
archive="${project_root}/dist/hanluku-system-monitor_${version}_linux_${architecture}.tar.gz"

tar --directory "${project_root}/dist" --create --gzip --file "${archive}" \
    hanluku-system-monitor
tar --list --gzip --file "${archive}" >/dev/null

echo "Portable Linux archive created at ${archive}"
