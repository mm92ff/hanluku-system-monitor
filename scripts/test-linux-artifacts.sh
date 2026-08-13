#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
dist_root="${1:-${project_root}/dist}"
python_bin="${HANLUKU_PYTHON:-python3}"
temporary_root="$(mktemp -d)"

cleanup() {
    rm -rf -- "${temporary_root}"
}
trap cleanup EXIT

"${python_bin}" "${project_root}/scripts/verify-checksums.py" \
    "${dist_root}/SHA256SUMS-linux.txt"

mapfile -t archives < <(
    find "${dist_root}" -maxdepth 1 -type f \
        -name 'hanluku-system-monitor_*_linux_*.tar.gz' -print
)
if (( ${#archives[@]} != 1 )); then
    echo "Expected exactly one portable Linux archive, found ${#archives[@]}." >&2
    exit 1
fi

extract_root="${temporary_root}/relocated bundle ü"
outside_root="${temporary_root}/outside working directory"
config_root="${temporary_root}/config"
mkdir -p -- "${extract_root}" "${outside_root}" "${config_root}"
tar --extract --gzip --file "${archives[0]}" --directory "${extract_root}"
executable="${extract_root}/hanluku-system-monitor/hanluku-system-monitor"
if [[ ! -x "${executable}" ]]; then
    echo "Relocated executable is missing or not executable: ${executable}" >&2
    exit 1
fi

for provider in auto null fake; do
    provider_config="${config_root}/${provider}"
    mkdir -p -- "${provider_config}"
    (
        cd "${outside_root}"
        LD_LIBRARY_PATH=/intentionally/incompatible/qt/path \
            QT_QPA_PLATFORM=offscreen \
            XDG_CONFIG_HOME="${provider_config}" \
            HANLUKU_HARDWARE_PROVIDER="${provider}" \
            HANLUKU_SMOKE_TEST_MS=750 \
            "${executable}"
    )
done

if command -v xvfb-run >/dev/null 2>&1; then
    x11_config="${config_root}/x11"
    mkdir -p -- "${x11_config}"
    (
        cd "${outside_root}"
        LD_LIBRARY_PATH=/intentionally/incompatible/qt/path \
            QT_QPA_PLATFORM=xcb \
            XDG_CONFIG_HOME="${x11_config}" \
            HANLUKU_HARDWARE_PROVIDER=null \
            HANLUKU_SMOKE_TEST_MS=750 \
            xvfb-run -a "${executable}"
    )
fi

echo "Relocated Linux archive passed Auto, Null, Fake and available X11 smoke tests."
