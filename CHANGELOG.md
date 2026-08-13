# Changelog

All notable changes to this project will be documented in this file.

The latest tagged version currently available in the repository is `v1.1.1-beta`.

## [Unreleased]

### Added

- Added Linux support through a normalized provider architecture with `hwmon`, NVIDIA NVML and AMD `amdgpu` sources.
- Added stable Linux device/sensor identifiers, capability-driven widgets and provider diagnostics.
- Added Linux PyInstaller, `.desktop` and Debian-package definitions plus native Windows/Linux CI artifact jobs.
- Added settings schema v2 migration for provider-aware custom sensors.
- Added a deterministic production fake provider, provider-latency/partial-error reporting and sensor/provider backoff.
- Added PCI-based Linux GPU deduplication and AMD APU clock parsing from `pp_dpm_*`.
- Added pre-migration settings backups, explicit incompatible-sensor handling and provider/fingerprint-scoped cache metadata.
- Added wheel verification, Debian install/upgrade/uninstall CI, dual-platform tag releases and bundled third-party notices.

### Changed

- Converted the repository to an installable `src/hanluku_system_monitor` package shared by Windows and Linux.
- Isolated LibreHardwareMonitor and `pythonnet` behind the Windows provider.
- Refactored monitoring, tray, diagnosis and sensor explorer code to consume normalized models and snapshots.
- Linux configuration now follows `XDG_CONFIG_HOME`; native Wayland limitations are diagnosed explicitly.
- Sensor Explorer and CSV exports now expose stable/native IDs, provider, unit, role and read status.

### Tests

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
