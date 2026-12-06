#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python_bin="${HANLUKU_PYTHON:-${project_root}/.venv/bin/python}"
app_dir="${project_root}/dist/hanluku-system-monitor"
version="$("${python_bin}" -c 'from importlib.metadata import version; print(version("hanluku-system-monitor"))')"
# Debian sorts the stable version after a suffix beginning with a tilde.
debian_version="$(sed -E 's/^([0-9]+(\.[0-9]+)*)([ab]|rc)([0-9]+)$/\1~\3\4/' <<< "${version}")"
architecture="$(dpkg --print-architecture)"
package_root="$(mktemp -d)"
trap 'rm -rf "${package_root}"' EXIT

if [[ ! -x "${app_dir}/hanluku-system-monitor" ]]; then
    bash "${project_root}/scripts/build-linux.sh"
fi

install -d \
    "${package_root}/DEBIAN" \
    "${package_root}/opt/hanluku-system-monitor" \
    "${package_root}/usr/bin" \
    "${package_root}/usr/share/applications" \
    "${package_root}/usr/share/icons/hicolor/256x256/apps" \
    "${package_root}/usr/share/doc/hanluku-system-monitor"
cp -a "${app_dir}/." "${package_root}/opt/hanluku-system-monitor/"
install -m 0644 \
    "${project_root}/packaging/hanluku-system-monitor.desktop" \
    "${package_root}/usr/share/applications/hanluku-system-monitor.desktop"
install -m 0644 \
    "${project_root}/src/hanluku_system_monitor/assets/icons/phoenix_outline_on_dark.png" \
    "${package_root}/usr/share/icons/hicolor/256x256/apps/hanluku-system-monitor.png"
ln -s /opt/hanluku-system-monitor/hanluku-system-monitor \
    "${package_root}/usr/bin/hanluku-system-monitor"
install -m 0644 "${project_root}/LICENSE" \
    "${package_root}/usr/share/doc/hanluku-system-monitor/copyright"
install -m 0644 "${project_root}/THIRD_PARTY_NOTICES.md" \
    "${package_root}/usr/share/doc/hanluku-system-monitor/THIRD_PARTY_NOTICES.md"
gzip -9 -c "${project_root}/CHANGELOG.md" \
    > "${package_root}/usr/share/doc/hanluku-system-monitor/changelog.gz"

sed \
    -e "s/@VERSION@/${debian_version}/" \
    -e "s/@ARCH@/${architecture}/" \
    "${project_root}/packaging/debian-control.in" \
    > "${package_root}/DEBIAN/control"

dpkg-deb --root-owner-group --build \
    "${package_root}" \
    "${project_root}/dist/hanluku-system-monitor_${version}_${architecture}.deb"
