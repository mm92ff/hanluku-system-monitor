#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
output_path="${1:-${project_root}/dist/hanluku-system-monitor_0.9.0_test.deb}"
architecture="$(dpkg --print-architecture)"
package_root="$(mktemp -d)"

cleanup() {
    rm -rf -- "${package_root}"
}
trap cleanup EXIT

install -d \
    "${package_root}/DEBIAN" \
    "${package_root}/opt/hanluku-system-monitor" \
    "${package_root}/usr/bin"

printf '%s\n' \
    "Package: hanluku-system-monitor" \
    "Version: 0.9.0" \
    "Section: utils" \
    "Priority: optional" \
    "Architecture: ${architecture}" \
    "Maintainer: Hanluku" \
    "Description: Versioned legacy fixture for upgrade tests" \
    >"${package_root}/DEBIAN/control"

printf '%s\n' \
    '#!/usr/bin/env bash' \
    'echo "Hanluku legacy package fixture 0.9.0"' \
    >"${package_root}/opt/hanluku-system-monitor/hanluku-system-monitor"
chmod 0755 "${package_root}/opt/hanluku-system-monitor/hanluku-system-monitor"
printf '%s\n' 'legacy-package-fixture=0.9.0' \
    >"${package_root}/opt/hanluku-system-monitor/legacy-fixture.txt"
ln -s /opt/hanluku-system-monitor/hanluku-system-monitor \
    "${package_root}/usr/bin/hanluku-system-monitor"

mkdir -p -- "$(dirname -- "${output_path}")"
dpkg-deb --root-owner-group --build "${package_root}" "${output_path}"
echo "Legacy Debian fixture created at ${output_path}"
