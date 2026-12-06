#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python_bin="${HANLUKU_PYTHON:-${project_root}/.venv/bin/python}"
desktop_launch=0
setup_only=0
with_pytest=0
app_arguments=()

for argument in "$@"; do
    case "${argument}" in
        --desktop)
            desktop_launch=1
            ;;
        --setup-only)
            setup_only=1
            ;;
        --with-pytest)
            with_pytest=1
            ;;
        *)
            app_arguments+=("${argument}")
            ;;
    esac
done

cache_root="${XDG_CACHE_HOME:-${HOME}/.cache}/Hanluku-system-monitor"
launcher_log="${cache_root}/launcher.log"

notify_user() {
    local urgency="$1"
    local title="$2"
    local message="$3"
    if (( desktop_launch == 1 )) && command -v notify-send >/dev/null 2>&1; then
        notify-send --urgency="${urgency}" "${title}" "${message}" || true
    fi
}

fail() {
    local message="$1"
    echo "[ERROR] ${message}" >&2
    if (( desktop_launch == 1 )); then
        echo "See launcher log: ${launcher_log}" >&2
        notify_user critical "Hanluku System Monitor" "${message}\nLog: ${launcher_log}"
    fi
    exit 1
}

prepare_log() {
    if (( desktop_launch == 1 )); then
        mkdir -p -- "${cache_root}" || return 1
        {
            echo
            echo "=== $(date --iso-8601=seconds) ==="
        } >>"${launcher_log}"
    fi
}

run_setup_command() {
    if (( desktop_launch == 1 )); then
        "$@" >>"${launcher_log}" 2>&1
    else
        "$@"
    fi
}

find_bootstrap_python() {
    local candidate
    local resolved
    if [[ -n "${HANLUKU_BOOTSTRAP_PYTHON:-}" ]]; then
        if [[ ! -x "${HANLUKU_BOOTSTRAP_PYTHON}" ]]; then
            return 1
        fi
        if "${HANLUKU_BOOTSTRAP_PYTHON}" \
            -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' \
            >/dev/null 2>&1; then
            printf '%s\n' "${HANLUKU_BOOTSTRAP_PYTHON}"
            return 0
        fi
        return 1
    fi
    for candidate in python3.12 python3.11 python3; do
        resolved="$(command -v "${candidate}" 2>/dev/null || true)"
        [[ -n "${resolved}" ]] || continue
        if "${resolved}" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' \
            >/dev/null 2>&1; then
            printf '%s\n' "${resolved}"
            return 0
        fi
    done
    return 1
}

prepare_log || fail "Das Verzeichnis für das Launcher-Protokoll konnte nicht erstellt werden."

if [[ ! -x "${python_bin}" ]]; then
    if [[ -n "${HANLUKU_PYTHON:-}" ]]; then
        fail "Das über HANLUKU_PYTHON angegebene Python wurde nicht gefunden: ${python_bin}"
    fi

    bootstrap_python="$(find_bootstrap_python)" \
        || fail "Python 3.11 oder neuer wurde nicht gefunden. Bitte Python inklusive venv-Modul installieren."

    echo "Creating .venv with ${bootstrap_python}..."
    notify_user normal "Hanluku System Monitor" \
        "Die Python-Umgebung wird einmalig eingerichtet. Dies kann einige Minuten dauern."
    run_setup_command "${bootstrap_python}" -m venv "${project_root}/.venv" \
        || fail "Die virtuelle Python-Umgebung .venv konnte nicht erstellt werden."
fi

if ! "${python_bin}" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' \
    >/dev/null 2>&1; then
    fail "Die vorhandene .venv verwendet eine nicht unterstützte Python-Version. Erwartet wird Python 3.11 oder neuer."
fi

if ! "${python_bin}" -c 'import hanluku_system_monitor, PySide6, psutil' \
    >/dev/null 2>&1; then
    echo "Installing Hanluku System Monitor and runtime dependencies..."
    notify_user normal "Hanluku System Monitor" \
        "Projekt und Laufzeitabhängigkeiten werden installiert."
    run_setup_command "${python_bin}" -m pip install --upgrade pip \
        || fail "pip konnte in .venv nicht aktualisiert werden."
    run_setup_command "${python_bin}" -m pip install --editable "${project_root}" \
        || fail "Das Projekt oder seine Laufzeitabhängigkeiten konnten nicht installiert werden."
    if ! "${python_bin}" -c 'import hanluku_system_monitor, PySide6, psutil' \
        >/dev/null 2>&1; then
        fail "Die Installation wurde beendet, aber benötigte Python-Module fehlen weiterhin."
    fi
    notify_user normal "Hanluku System Monitor" "Einrichtung abgeschlossen. Die GUI wird gestartet."
fi

if (( with_pytest == 1 )) && ! "${python_bin}" -c 'import pytest, pytestqt' \
    >/dev/null 2>&1; then
    echo "Installing pytest and pytest-qt into .venv..."
    notify_user normal "Hanluku System Monitor" \
        "Die Testwerkzeuge pytest und pytest-qt werden installiert."
    run_setup_command "${python_bin}" -m pip install 'pytest>=8,<10' 'pytest-qt>=4.4,<5' \
        || fail "pytest oder pytest-qt konnten nicht in .venv installiert werden."
    "${python_bin}" -c 'import pytest, pytestqt' >/dev/null 2>&1 \
        || fail "Die Installation wurde beendet, aber pytest oder pytest-qt fehlen weiterhin."
fi

if (( setup_only == 1 )); then
    echo "Python environment is ready: ${python_bin}"
    exit 0
fi

cd "${project_root}"
if (( desktop_launch == 1 )); then
    exec env -u LD_LIBRARY_PATH "${python_bin}" -m hanluku_system_monitor \
        "${app_arguments[@]}" >>"${launcher_log}" 2>&1
fi
exec env -u LD_LIBRARY_PATH "${python_bin}" -m hanluku_system_monitor \
    "${app_arguments[@]}"
