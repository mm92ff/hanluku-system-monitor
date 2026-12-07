# Changelog

All notable changes to this project will be documented in this file.

Published versions are listed on [GitHub Releases](https://github.com/mm92ff/hanluku-system-monitor/releases).

## [Unreleased]

### Packaging

- Publish tagged builds as regular GitHub releases and mark them as Latest.

## [1.2.0b1]

### Added

- Added Linux support alongside Windows, with native sensor providers for hwmon, NVIDIA NVML and AMD amdgpu. Added cross-platform autostart and migration for existing custom sensors.
- Added CPU clock and load peaks, GPU load, RAM temperature, configurable fan RPM widgets and expanded history and CSV exports.
- Added grouped widget visibility, undo for hiding widgets and recovery on the primary monitor.

### Packaging

- Added Linux AppImage builds and runtime smoke tests to CI alongside the Debian package, portable Linux archive and versioned Windows EXE.
- Added the AppImage to the verified release checksums and configured GitHub to mark beta tags as prereleases.
- Encoded Debian prerelease package versions so a stable version sorts after its beta.
- Required one passing Linux hardware run with a discrete NVIDIA or AMD GPU for beta releases.

### Development

- Added a repository-local Windows VM runbook, report template and mandatory AGENTS.md entry point.
- Added configurable host/guest helpers with isolated profiles, source hashes, per-run identities, native Qt checks, EXE runtime verification and required manual evidence.
- Validated the reusable build/test workflow in the Windows VM and added regression coverage for archive safety, result identities, source selection and artifact paths.

## [1.1.1b1] - 2026-11-06

### Added

- Added CPU average/max clock and maximum logical-CPU load widgets, GPU load, RAM temperature, and CPU package power/throttling diagnostics where sources are available.
- Added per-sensor fan RPM widgets with persistent CPU/GPU/chassis assignment, names and colors.
- Added interval peaks, metric units, missing-data gaps, legends and unit/aggregation information in monitoring CSV exports.
- Added Linux support through a normalized provider architecture with `hwmon`, NVIDIA NVML and AMD `amdgpu` sources.
- Added stable Linux device/sensor identifiers, capability-driven widgets and provider diagnostics.
- Added Linux PyInstaller, `.desktop` and Debian-package definitions plus native Windows/Linux CI artifact jobs.
- Added settings schema v2 migration for provider-aware custom sensors.
- Added a deterministic production fake provider, provider-latency/partial-error reporting and sensor/provider backoff.
- Added PCI-based Linux GPU deduplication and AMD APU clock parsing from `pp_dpm_*`.
- Added pre-migration settings backups, explicit incompatible-sensor handling and provider/fingerprint-scoped cache metadata.
- Added wheel verification, Debian install/upgrade/uninstall CI, dual-platform tag releases and bundled third-party notices.

### Changed

- Unified widget visibility controls, added hide undo and recovery on the primary monitor, and retained visibility in saved layouts.
- Exposed the application version in Help, the startup log and Windows executable file properties.
- Updated German/English help to describe the current widgets, fan mapping, history and recovery controls.
- Required synchronized versions and a changelog entry before building new artifacts with code changes.

### Fixed

- Kept layout dialogs on the primary monitor and above floating widgets, including the new-layout input dialog.
- Bound the widget manager and its deferred save timer to the main window lifetime.
- Enabled Windows memory discovery and used genuine per-core sensor clocks for CPU average/max readings; missing readings remain unavailable.
- Included Windows hardware DLLs in wheels and all required images/fonts in the EXE while avoiding unused Qt modules.
- Corrected AppImage autostart handling and automatic installation of missing test tools by the development launcher.

### Packaging and platform changes

- Converted the repository to an installable `src/hanluku_system_monitor` package shared by Windows and Linux.
- Isolated LibreHardwareMonitor and `pythonnet` behind the Windows provider.
- Refactored monitoring, tray, diagnosis and sensor explorer code to consume normalized models and snapshots.
- Linux configuration now follows `XDG_CONFIG_HOME`; native Wayland limitations are diagnosed explicitly.
- Sensor Explorer and CSV exports now expose stable/native IDs, provider, unit, role and read status.

### Tests

- Added regression coverage for new metrics, fan mapping, visibility, help, interval aggregation and primary-monitor layout dialogs.
- Verified native Windows UI/source tests, isolated wheel installation, and the standalone EXE in the Windows test VM; recorded hardware limitations separately.
- Added provider contract, Linux fake-sysfs/NVML/AMD, settings migration, architecture and packaging tests.
- Added an executable Linux artifact smoke test and retained the Windows EXE smoke path.
- Added regression coverage for migration backups, portable imports, UI capability scenarios, multi-GPU stability, deduplication and partial provider failure.

## [v1.1.1-beta] - 2026-03-22

### Changed

- Merged font controls into `Customize Widget Appearance`, including `Font`, `Font Size`, and `Bold`.
- Added a quick-select dropdown for built-in `Fira Code` variants plus an in-dialog note that `Fira Code` fonts are bundled with the app.
- Widget width preview now auto-scales when font size, font family, or font weight changes.
- Width changes from `Widget Width` in `Customize Widget Appearance` now keep per-widget width differences in horizontal stacks instead of resetting members to one uniform fallback width.
- Added content-aware minimum width clamping so widget width cannot shrink below visible text requirements, preventing label/value overlap.
- Content minimum width for dynamic value widgets (for example `Network` and `Disk I/O`) now respects display mode, so hidden value parts no longer force unnecessary minimum width.
- Added `Widget Appearance...` to the widget right-click menu for faster access.
- Added `Stack Width...` in the widget right-click menu for horizontal stack groups.
- `Stack Width...` now uses a slider dialog with live width preview while dragging and restore-on-cancel behavior.

### Removed

- Removed the separate `Font Settings` dialog window.
- Removed the standalone `Font...` tray menu entry from Display Settings.

## [v1.1.0-beta]

### Changed

- Corrected `Adjust Width` behavior for grouped widgets.
- Vertical stack groups still keep a synchronized shared width.
- Horizontal stack groups now allow per-widget width adjustments.
- Right-click width adjustment now changes only the selected widget in horizontal stack groups.
- The `Add...` button in `Custom Sensor Management` now opens the `Sensor Explorer` instead of starting with manual identifier entry.

### Improved

- Open `Custom Sensor Management` windows now refresh automatically after custom sensor changes.
- Table refresh behavior now preserves selection more reliably after custom sensor add/edit operations.
- Custom sensors added from the `Sensor Explorer` now store `hardware_name` and `sensor_name` consistently.
- The Windows EXE build now uses the project icon from `assets/icons/phoenix_outline_on_dark.ico`.

### Tests

- Added regression coverage for vertical vs. horizontal stack width adjustment behavior.
- Added UI coverage for the updated custom sensor add flow.
- Added UI coverage for automatic refresh of `Custom Sensor Management` after sensor explorer additions.

## [v1.0-beta]

- Initial tagged beta release.
