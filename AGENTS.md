# Versioning (required)

Before building or distributing a new artifact containing code changes since the
previous build, increment the application version for that change set. A build
date or a different filename does not replace a version increment. Retain the
current prerelease stage unless the user requests a release-stage change; for
example, advance `1.1.1b0` to `1.1.1b1` for the next beta build.

Update these files together before the build:

- `pyproject.toml`: project version.
- `src/hanluku_system_monitor/__init__.py`: `__version__`.
- `CHANGELOG.md`: a section for the new version describing its changes.

Before building, run `scripts/verify-release-version.py` with
`v<new-version>` as its argument and verify that the matching version section is
present in `CHANGELOG.md`. Passing a tag string to this checker does not require
creating or publishing a Git tag. Resolve any mismatch before continuing.

After building, verify that the artifact's version/name and the application's
displayed version match the updated project version. Report the version and
validation results when delivering the artifact. Follow `docs/release.md` for
the remaining release requirements. This rule does not authorize packaging,
commits, tags, pushes, or publication on its own.

# AppImage packaging

Create, rebuild, or copy an AppImage only when the user explicitly requests an
AppImage. Requests to implement features, fix issues, update help, or run tests
do not authorize packaging. This preference applies to current and future work.

# Windows VM testing

Before any requested Windows VM test, read `docs/windows-vm-testing.md` and use
`scripts/windows-vm/host.py`. The project runbook is the primary entry point;
historical reports describe past runs, not an executable procedure.

Inspect the current VM, SPICE display, existing share and guest Python first.
Use a unique prepared job, native Windows Qt, isolated APPDATA before application
imports, and separate temporary directories for elevated tests. Keep one own
SPICE control session active. Validate matching run ID, nonce, version, source
hash, stage results and manual evidence before claiming success. Report VM-only
and synthetic-sensor limitations separately from physical hardware results.

An EXE build requires authorization and `prepare --build-exe`; source-only tests
are the default. A Desktop copy requires a successful `finish --copy-desktop`
and authorization. Do not create an AppImage as part of Windows VM testing.
Do not change protection/network settings, send credentials via clipboard, start
or stop VMs without authorization, or publish/commit results without a request.

The optional central reference on this workstation is
`/home/jemi/Desktop/pyhton_scriping (2)/_wissen/Windows-VM-Testanleitung/windows-vm-testing.md`.
The project runbook and helpers must remain usable without that external file.
