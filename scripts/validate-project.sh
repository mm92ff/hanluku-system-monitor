#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${project_root}"

for required_tool in shellcheck desktop-file-validate python3; do
    if ! command -v "${required_tool}" >/dev/null 2>&1; then
        echo "Required validation tool is missing: ${required_tool}" >&2
        exit 1
    fi
done

mapfile -d '' shell_files < <(
    find scripts -type f -name '*.sh' -print0
    printf '%s\0' create-project-backup.sh
)
mapfile -d '' desktop_files < <(
    find . -maxdepth 1 -type f -name '*.desktop' -print0
    find packaging -type f -name '*.desktop' -print0
)

if (( ${#shell_files[@]} == 0 )); then
    echo "No shell scripts found." >&2
    exit 1
fi
if (( ${#desktop_files[@]} == 0 )); then
    echo "No desktop entries found." >&2
    exit 1
fi

for shell_file in "${shell_files[@]}"; do
    bash -n "${shell_file}"
done
shellcheck --severity=warning "${shell_files[@]}"
desktop-file-validate "${desktop_files[@]}"
/usr/bin/python3 scripts/validate-desktop-files.py "${desktop_files[@]}"

echo "Validated ${#shell_files[@]} shell scripts and ${#desktop_files[@]} desktop entries."
