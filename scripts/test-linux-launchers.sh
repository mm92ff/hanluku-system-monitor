#!/usr/bin/env bash
set -euo pipefail

source_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
bootstrap_python="${HANLUKU_BOOTSTRAP_PYTHON:-$(command -v python3)}"
temporary_root="$(mktemp -d)"
checkout_root="${temporary_root}/Hanluku Test ü Project"

cleanup() {
    local status=$?
    if (( status != 0 )); then
        mkdir -p -- "${source_root}/.launcher-test-results"
        if [[ -d "${temporary_root}/cache" ]]; then
            cp -a "${temporary_root}/cache/." \
                "${source_root}/.launcher-test-results/" || true
        fi
    fi
    rm -rf -- "${temporary_root}"
    return "${status}"
}
trap cleanup EXIT

mkdir -p -- "${checkout_root}"
tar \
    --directory "${source_root}" \
    --exclude='./.venv' \
    --exclude='./build' \
    --exclude='./dist' \
    --exclude='./.pytest_cache' \
    --exclude='./htmlcov' \
    --exclude='*.egg-info' \
    --exclude='*.tar.gz' \
    --create --file - . \
    | tar --directory "${checkout_root}" --extract --file -

test ! -e "${checkout_root}/.venv"

echo "Testing first-time virtual-environment bootstrap..."
HANLUKU_BOOTSTRAP_PYTHON="${bootstrap_python}" \
    bash "${checkout_root}/scripts/run-dev-linux.sh" --setup-only
test -x "${checkout_root}/.venv/bin/python"
"${checkout_root}/.venv/bin/python" -c \
    'import hanluku_system_monitor, PySide6, psutil; print(hanluku_system_monitor.__version__)'

environment_marker="${checkout_root}/.venv/pyvenv.cfg"
marker_timestamp="$(stat --format='%Y' "${environment_marker}")"
sleep 1
echo "Testing reuse of the existing virtual environment..."
HANLUKU_BOOTSTRAP_PYTHON="${bootstrap_python}" \
    bash "${checkout_root}/scripts/run-dev-linux.sh" --setup-only
test "$(stat --format='%Y' "${environment_marker}")" = "${marker_timestamp}"

echo "Testing repair of an incomplete virtual environment..."
"${checkout_root}/.venv/bin/python" -m pip uninstall --yes psutil >/dev/null
if "${checkout_root}/.venv/bin/python" -c 'import psutil' >/dev/null 2>&1; then
    echo "psutil unexpectedly remained importable after uninstall." >&2
    exit 1
fi
HANLUKU_BOOTSTRAP_PYTHON="${bootstrap_python}" \
    bash "${checkout_root}/scripts/run-dev-linux.sh" --setup-only
"${checkout_root}/.venv/bin/python" -c 'import psutil'

echo "Testing controlled GUI startup through the Linux launcher..."
config_root="${temporary_root}/config"
cache_root="${temporary_root}/cache"
env \
    LD_LIBRARY_PATH="/intentionally/incompatible/path" \
    QT_QPA_PLATFORM=offscreen \
    XDG_CONFIG_HOME="${config_root}" \
    XDG_CACHE_HOME="${cache_root}" \
    HANLUKU_HARDWARE_PROVIDER=null \
    HANLUKU_SMOKE_TEST_MS=500 \
    bash "${checkout_root}/scripts/run-dev-linux.sh"

echo "Testing desktop entry launch through GIO..."
if "${checkout_root}/.venv/bin/python" -c 'import pytest, pytestqt' >/dev/null 2>&1; then
    echo "pytest unexpectedly exists before the desktop launch." >&2
    exit 1
fi
(
    cd "${checkout_root}"
    env \
        -u GIO_LAUNCHED_DESKTOP_FILE \
        -u GIO_LAUNCHED_DESKTOP_FILE_PID \
        LD_LIBRARY_PATH="/intentionally/incompatible/path" \
        QT_QPA_PLATFORM=offscreen \
        XDG_CONFIG_HOME="${config_root}" \
        XDG_CACHE_HOME="${cache_root}" \
        HANLUKU_HARDWARE_PROVIDER=null \
        HANLUKU_SMOKE_TEST_MS=500 \
        gio launch "${checkout_root}/start-hanluku-system-monitor.desktop"
)

launcher_log="${cache_root}/Hanluku-system-monitor/launcher.log"
for _ in {1..100}; do
    if [[ -f "${launcher_log}" ]] \
        && grep -Fq "Desktop session:" "${launcher_log}"; then
        break
    fi
    sleep 0.1
done
grep -Fq "Desktop session:" "${launcher_log}"
"${checkout_root}/.venv/bin/python" -c 'import pytest, pytestqt'
sleep 2
if grep -Fq "CRITICAL" "${launcher_log}"; then
    echo "Desktop launcher logged a critical application error:" >&2
    tail -n 80 "${launcher_log}" >&2
    exit 1
fi

echo "Testing Linux project backup..."
bash "${checkout_root}/create-project-backup.sh" --self-test

echo "Linux launcher and backup end-to-end tests passed."
