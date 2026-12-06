#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
dist_root="${1:-${project_root}/dist}"
temporary_root="$(mktemp -d)"
config_home="${temporary_root}/config"
legacy_deb="${temporary_root}/hanluku-system-monitor_0.9.0_test.deb"
installed_by_test=0

as_root() {
    if (( EUID == 0 )); then
        "$@"
    else
        sudo "$@"
    fi
}

cleanup() {
    local status=$?
    if (( installed_by_test == 1 )); then
        as_root apt-get remove -y hanluku-system-monitor >/dev/null 2>&1 || true
    fi
    rm -rf -- "${temporary_root}"
    return "${status}"
}
trap cleanup EXIT

if [[ "${CI:-}" != "true" && "${HANLUKU_ALLOW_SYSTEM_PACKAGE_TEST:-}" != "1" ]]; then
    echo "Refusing to modify host packages outside CI." >&2
    echo "Set HANLUKU_ALLOW_SYSTEM_PACKAGE_TEST=1 on a disposable test system." >&2
    exit 2
fi

mapfile -t packages < <(
    find "${dist_root}" -maxdepth 1 -type f \
        -name 'hanluku-system-monitor_*.deb' ! -name '*_test.deb' -print
)
if (( ${#packages[@]} != 1 )); then
    echo "Expected exactly one release Debian package, found ${#packages[@]}." >&2
    exit 1
fi
release_deb="$(realpath "${packages[0]}")"
package_name="${release_deb##*/}"
application_version="${package_name#hanluku-system-monitor_}"
application_version="${application_version%_*.deb}"
expected_version="$(dpkg-deb --field "${release_deb}" Version)"
if [[ "${application_version}" =~ ^([0-9]+(\.[0-9]+)*)([ab]|rc)([0-9]+)$ ]]; then
    test "${expected_version}" = "${BASH_REMATCH[1]}~${BASH_REMATCH[3]}${BASH_REMATCH[4]}"
    dpkg --compare-versions "${expected_version}" lt "${BASH_REMATCH[1]}"
else
    test "${expected_version}" = "${application_version}"
fi
expected_architecture="$(dpkg --print-architecture)"
test "$(dpkg-deb --field "${release_deb}" Package)" = "hanluku-system-monitor"
test "$(dpkg-deb --field "${release_deb}" Architecture)" = "${expected_architecture}"
package_contents="$(dpkg-deb --contents "${release_deb}")"
grep -Fq './usr/share/doc/hanluku-system-monitor/THIRD_PARTY_NOTICES.md' \
    <<< "${package_contents}"
grep -Fq './usr/share/doc/hanluku-system-monitor/changelog.gz' \
    <<< "${package_contents}"
corrupt_deb="${temporary_root}/corrupt-release.deb"
cp -- "${release_deb}" "${corrupt_deb}"
truncate --size=100 "${corrupt_deb}"
if dpkg-deb --info "${corrupt_deb}" >/dev/null 2>&1; then
    echo "A deliberately truncated Debian package was not rejected." >&2
    exit 1
fi

bash "${project_root}/scripts/build-legacy-test-deb.sh" "${legacy_deb}"
mkdir -p -- "${config_home}/Hanluku-system-monitor"
cp "${project_root}/tests/fixtures/legacy-settings-v1.json" \
    "${config_home}/Hanluku-system-monitor/settings.json"

as_root apt-get update
as_root apt-get install -y desktop-file-utils xauth xvfb
as_root apt-get install -y "${legacy_deb}"
installed_by_test=1
test "$(dpkg-query --show --showformat='${Version}' hanluku-system-monitor)" = "0.9.0"
test -f /opt/hanluku-system-monitor/legacy-fixture.txt

as_root apt-get install -y "${release_deb}"
test "$(dpkg-query --show --showformat='${Version}' hanluku-system-monitor)" = \
    "${expected_version}"
test -x /opt/hanluku-system-monitor/hanluku-system-monitor
test -L /usr/bin/hanluku-system-monitor
test -f /usr/share/applications/hanluku-system-monitor.desktop
test -f /usr/share/icons/hicolor/256x256/apps/hanluku-system-monitor.png
test -f /usr/share/doc/hanluku-system-monitor/copyright
test ! -e /opt/hanluku-system-monitor/legacy-fixture.txt
desktop-file-validate /usr/share/applications/hanluku-system-monitor.desktop

env -u LD_LIBRARY_PATH \
    QT_QPA_PLATFORM=offscreen \
    XDG_CONFIG_HOME="${config_home}" \
    HANLUKU_HARDWARE_PROVIDER=null \
    HANLUKU_SMOKE_TEST_MS=1000 \
    hanluku-system-monitor
startup_lines="$(grep -F 'Starting Hanluku-system-monitor ' "${config_home}/Hanluku-system-monitor/monitor.log")"
[[ "${startup_lines}" == *"Starting Hanluku-system-monitor ${application_version}" ]]

env -u LD_LIBRARY_PATH \
    QT_QPA_PLATFORM=xcb \
    XDG_CONFIG_HOME="${config_home}" \
    HANLUKU_HARDWARE_PROVIDER=null \
    HANLUKU_SMOKE_TEST_MS=1000 \
    xvfb-run -a hanluku-system-monitor

python3 - "${config_home}/Hanluku-system-monitor/settings.json" <<'PY'
from __future__ import annotations

import json
from pathlib import Path
import sys

settings_path = Path(sys.argv[1])
settings = json.loads(settings_path.read_text(encoding="utf-8"))
assert settings["settings_schema_version"] == 2
assert settings["language"] == "english"
legacy = settings["custom_sensors"]["legacy_cpu"]
assert legacy["provider"] == "windows_lhm"
assert legacy["sensor_id"] == "/cpu/0/temperature/0"
assert list(settings_path.parent.glob("settings_pre_migration_*.json"))
PY

settings_checksum="$(sha256sum "${config_home}/Hanluku-system-monitor/settings.json" | cut -d ' ' -f 1)"
as_root apt-get remove -y hanluku-system-monitor
installed_by_test=0
test ! -e /usr/bin/hanluku-system-monitor
test ! -e /opt/hanluku-system-monitor
test -f "${config_home}/Hanluku-system-monitor/settings.json"
test "$(sha256sum "${config_home}/Hanluku-system-monitor/settings.json" | cut -d ' ' -f 1)" = \
    "${settings_checksum}"

# After `apt-get remove`, a locally installed package has no repository candidate.
# `dpkg --purge` still removes any remaining package metadata/configuration.
as_root dpkg --purge hanluku-system-monitor
test -f "${config_home}/Hanluku-system-monitor/settings.json"

echo "Debian install, real fixture upgrade, migration, X11, remove and purge tests passed."
