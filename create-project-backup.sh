#!/usr/bin/env bash
set -uo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
project_name="Hanluku-system-monitor"
self_test=0
pause_after=0
temporary_archive=""
list_file=""

for argument in "$@"; do
    case "${argument}" in
        --self-test)
            self_test=1
            ;;
        --pause)
            pause_after=1
            ;;
        *)
            echo "[ERROR] Unknown argument: ${argument}" >&2
            echo "Usage: $0 [--self-test] [--pause]" >&2
            exit 2
            ;;
    esac
done

pause_if_requested() {
    if (( pause_after == 1 )); then
        echo
        read -r -p "Press Enter to close this window..." _ || true
    fi
}

cleanup() {
    if [[ -n "${temporary_archive}" && -f "${temporary_archive}" ]]; then
        rm -f -- "${temporary_archive}"
    fi
    if [[ -n "${list_file}" && -f "${list_file}" ]]; then
        rm -f -- "${list_file}"
    fi
}

fail() {
    echo
    echo "[ERROR] $1" >&2
    cleanup
    pause_if_requested
    exit 1
}

command -v tar >/dev/null 2>&1 || fail "The tar program is required but was not found."

if (( self_test == 1 )); then
    archive_path="${project_root}/${project_name}_backup_self-test.tar.gz"
    rm -f -- "${archive_path}"
    echo "Running project backup self-test..."
else
    timestamp="$(date '+%Y-%m-%d_%H-%M-%S')" || fail "Could not create a timestamp."
    archive_path="${project_root}/${project_name}_backup_${timestamp}.tar.gz"
    suffix=2
    while [[ -e "${archive_path}" ]]; do
        archive_path="${project_root}/${project_name}_backup_${timestamp}_${suffix}.tar.gz"
        ((suffix += 1))
    done

    echo
    echo "Project backup"
    echo "=============="
    echo "Project:   ${project_name}"
    echo "Output:    ${archive_path}"
    echo
    echo "WARNING: This archive is not encrypted."
    echo "It contains the Git history, local source changes, tests, assets,"
    echo "bundled hardware DLLs, and project helper scripts."
    echo "Generated files and the local Python environment are excluded."
    echo "Store the archive in a protected location."
    echo
fi

temporary_archive="$(mktemp "${TMPDIR:-/tmp}/${project_name}-backup.XXXXXX.tar.gz")" \
    || fail "Could not create a temporary archive file."

exclude_arguments=(
    "--exclude=./build"
    "--exclude=./dist"
    "--exclude=__pycache__"
    "--exclude=.pytest_cache"
    "--exclude=.mypy_cache"
    "--exclude=.ruff_cache"
    "--exclude=.tox"
    "--exclude=.nox"
    "--exclude=.hypothesis"
    "--exclude=htmlcov"
    "--exclude=.launcher-test-results"
    "--exclude=test-results"
    "--exclude=.venv"
    "--exclude=venv"
    "--exclude=env"
    "--exclude=*.egg-info"
    "--exclude=*.pyc"
    "--exclude=*.pyo"
    "--exclude=.coverage"
    "--exclude=coverage.xml"
    "--exclude=*.log"
    "--exclude=*.lnk"
    "--exclude=*.exe"
    "--exclude=*.7z"
    "--exclude=*.zip"
    "--exclude=*.rar"
    "--exclude=*.tar.gz"
    "--exclude=*.tgz"
    "--exclude=*.partial"
    "--exclude=.DS_Store"
    "--exclude=Thumbs.db"
)

if ! tar --create --gzip --file "${temporary_archive}" \
    --directory "${project_root}" "${exclude_arguments[@]}" .; then
    fail "tar could not create the archive. Partial output was removed."
fi

echo "Verifying archive integrity..."
if ! tar --list --gzip --file "${temporary_archive}" >/dev/null; then
    fail "Archive verification failed. Unverified output was removed."
fi

if ! mv -- "${temporary_archive}" "${archive_path}"; then
    fail "The verified archive could not be moved to its destination."
fi
temporary_archive=""

if (( self_test == 1 )); then
    list_file="$(mktemp "${TMPDIR:-/tmp}/${project_name}-backup-list.XXXXXX")" \
        || fail "Could not create a temporary archive list."
    if ! tar --list --gzip --file "${archive_path}" >"${list_file}"; then
        fail "The self-test could not read the archive list."
    fi

    required_entries=(
        ".git/HEAD"
        "main.py"
        "requirements.txt"
        "requirements-dev.txt"
        "pyproject.toml"
        "packaging/windows.spec"
        "packaging/linux.spec"
        "start-hanluku-system-monitor.bat"
        "start-hanluku-system-monitor.desktop"
        "create-project-backup.bat"
        "create-project-backup.sh"
        "create-project-backup.desktop"
        "__bat_scripts/build_exe.bat"
        "src/hanluku_system_monitor/core/main_window.py"
        "src/hanluku_system_monitor/ui/ui_manager.py"
        "tests/test_regressions.py"
        "src/hanluku_system_monitor/assets/splash.png"
        "src/hanluku_system_monitor/assets/icons/phoenix_outline_on_dark.ico"
        "src/hanluku_system_monitor/assets/fonts/FiraCode-Regular.ttf"
        "src/hanluku_system_monitor/native/windows/LibreHardwareMonitorLib.dll"
        "src/hanluku_system_monitor/native/windows/HidSharp.dll"
    )

    for required_entry in "${required_entries[@]}"; do
        if ! grep -Fqx "./${required_entry}" "${list_file}"; then
            fail "Required project entry is missing from the backup: ${required_entry}"
        fi
    done

    excluded_pattern='(^|/)(build|dist|__pycache__|\.pytest_cache|\.mypy_cache|\.ruff_cache|\.tox|\.nox|\.hypothesis|htmlcov|\.launcher-test-results|test-results|\.venv|venv|env|[^/]+\.egg-info)(/|$)|\.(pyc|pyo|log|lnk|exe|7z|zip|rar|tar\.gz|tgz|partial)$|(^|/)(\.coverage|coverage\.xml)$'
    if grep -Eq "${excluded_pattern}" "${list_file}"; then
        grep -E "${excluded_pattern}" "${list_file}" | head -n 20 || true
        fail "An excluded generated entry is present in the backup."
    fi

    cleanup
    rm -f -- "${archive_path}"
    echo
    echo "Self-test passed: integrity, required content, and exclusions are correct."
    pause_if_requested
    exit 0
fi

archive_size="$(du -h -- "${archive_path}" | cut -f1)"
echo
echo "Backup created and verified successfully."
echo "File: ${archive_path}"
echo "Size: ${archive_size}"
pause_if_requested
