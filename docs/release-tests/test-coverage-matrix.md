# Traceability der Linux-Pipeline-Tests

Diese Matrix ordnet jede stabile Test-ID aus dem Pipelineplan einem ausführbaren
Test, einem CI-Schritt oder einem ausdrücklich externen Freigabeprotokoll zu.
`AUTOMATISIERT` bedeutet lokal und in CI ausführbar, `CI` benötigt die genannte
Runner-Plattform und `EXTERN_OFFEN` darf nur durch einen echten manuellen Nachweis
auf `BESTANDEN` gesetzt werden.

## Validierung

| ID | Status | Nachweis |
|---|---|---|
| LIN-VAL-001 | AUTOMATISIERT | CI-Job `validate`: Actionlint 1.7.7 |
| LIN-VAL-002 | AUTOMATISIERT | `scripts/validate-project.sh`: `bash -n` |
| LIN-VAL-003 | AUTOMATISIERT | `scripts/validate-project.sh`: ShellCheck warning+ |
| LIN-VAL-004 | AUTOMATISIERT | `desktop-file-validate` für Root und Paket |
| LIN-VAL-005 | AUTOMATISIERT | `validate-desktop-files.py` und realer GIO-Start |
| LIN-VAL-006 | AUTOMATISIERT | `test_packaging_configuration.py`, DEB-Payloadprüfung |
| LIN-VAL-007 | AUTOMATISIERT | `test_linux_artifact_smoke.py` |

## Launcher

| ID | Status | Nachweis |
|---|---|---|
| LIN-LCH-001 | CI | `linux-launcher-e2e`, Python 3.11 |
| LIN-LCH-002 | CI | `linux-launcher-e2e`, Python 3.12 |
| LIN-LCH-003 | AUTOMATISIERT | `test-linux-launchers.sh`, Wiederverwendung per `pyvenv.cfg` |
| LIN-LCH-004 | AUTOMATISIERT | `test-linux-launchers.sh`, `psutil` entfernen und reparieren |
| LIN-LCH-005 | AUTOMATISIERT | `test_launcher_rejects_existing_venv_with_old_python` |
| LIN-LCH-006 | AUTOMATISIERT | `test_launcher_reports_when_no_supported_python_is_on_path` |
| LIN-LCH-007 | AUTOMATISIERT | `test-linux-launchers.sh`, Unicode-/Leerzeichen-Checkout |
| LIN-LCH-008 | AUTOMATISIERT | `test_launcher_removes_ld_library_path_from_the_gui_process` |
| LIN-LCH-009 | AUTOMATISIERT | `test_desktop_launcher_writes_failure_to_isolated_xdg_cache` |
| LIN-LCH-010 | AUTOMATISIERT | `test-linux-launchers.sh`, `gio launch` |
| LIN-LCH-011 | AUTOMATISIERT | Desktop-Fehlerpfad mit erhaltenem Log und best-effort `notify-send` |

## Projektsicherung

| ID | Status | Nachweis |
|---|---|---|
| LIN-BKP-001 | AUTOMATISIERT | `create-project-backup.sh --self-test` |
| LIN-BKP-002 | AUTOMATISIERT | `test_normal_backup_keeps_git_and_changes_but_excludes_outputs_and_itself` |
| LIN-BKP-003 | AUTOMATISIERT | derselbe Test: `.venv`, Build, Dist und Caches |
| LIN-BKP-004 | AUTOMATISIERT | derselbe Test: `.git` und uncommittete Unicode-Datei |
| LIN-BKP-005 | AUTOMATISIERT | zweiter Backup-Lauf enthält kein älteres Archiv |
| LIN-BKP-006 | AUTOMATISIERT | Fixture `Hanluku Sicherung ü` |
| LIN-BKP-007 | AUTOMATISIERT | `test_backup_failure_never_publishes_or_leaves_temporary_archive[create]` |
| LIN-BKP-008 | AUTOMATISIERT | `test_backup_failure_never_publishes_or_leaves_temporary_archive[verify]` |
| WIN-BKP-001 | CI | Windows-Job: `create-project-backup.bat --self-test` |
| BKP-XPL-001 | AUTOMATISIERT | `test_linux_and_windows_backup_launchers_cover_cross_platform_project_files` |

## Provider und Service

| ID | Status | Nachweis |
|---|---|---|
| LIN-HW-001 | AUTOMATISIERT | `test_hwmon_parses_units_roles_and_stable_ids` |
| LIN-HW-002 | AUTOMATISIERT | hwmon Read-/Empty-/Extreme-/Removal-Tests |
| LIN-HW-003 | AUTOMATISIERT | `test_hwmon_permission_denial_is_reported_without_blocking_healthy_sensor` |
| LIN-HW-004 | AUTOMATISIERT | `test_hwmon_parses_units_roles_and_stable_ids`, Umbenennung nach `hwmon7` |
| LIN-HW-005 | AUTOMATISIERT | NVML Voll-/Teil-/Init-/Lost-Device-Tests |
| LIN-HW-006 | AUTOMATISIERT | AMD dGPU/APU-/Teilmetrik-/DPM-Tests |
| LIN-HW-007 | AUTOMATISIERT | `test_composite_deduplicates_gpu_roles_by_pci_identity_and_provider_priority` |
| LIN-HW-008 | AUTOMATISIERT | Composite-Isolation, Backoff und Recovery |
| LIN-HW-009 | AUTOMATISIERT | hwmon/AMD/NVML Refresh- und Hotplug-Tests |
| LIN-HW-010 | AUTOMATISIERT | `test_nvml_repeated_start_close_balances_native_resources` |
| LIN-HW-011 | AUTOMATISIERT | `test_composite_ten_thousand_reads_remain_bounded` |

## Releaseartefakte

| ID | Status | Nachweis |
|---|---|---|
| LIN-ART-001 | CI | `scripts/build-linux.sh` im sauberen Ubuntu-22.04-Job |
| LIN-ART-002 | AUTOMATISIERT | `test_linux_artifact_smoke.py`, Bundle-Inventar |
| LIN-ART-003 | AUTOMATISIERT | Auto-/Null-/Fake-Smoke |
| LIN-ART-004 | AUTOMATISIERT | `test-linux-artifacts.sh`, relocatierter Unicode-Pfad |
| LIN-ART-005 | AUTOMATISIERT | Archiv neu entpacken, Ausführungsrecht und Ressourcenstart |
| LIN-ART-006 | AUTOMATISIERT | direkter Bundle-Start mit fremdem `LD_LIBRARY_PATH` |
| LIN-ART-007 | AUTOMATISIERT | Checksum-Roundtrip, Manipulations- und Manifest-Negativtests |
| LIN-DEB-001 | AUTOMATISIERT | `test-debian-lifecycle.sh`, Metadaten und Architektur |
| LIN-DEB-002 | AUTOMATISIERT | Installation und installierte Payload |
| LIN-DEB-003 | AUTOMATISIERT | installierter Offscreen-Smoke |
| LIN-DEB-004 | AUTOMATISIERT | installierter Xcb-Smoke über Xvfb |
| LIN-DEB-005 | AUTOMATISIERT | Upgrade von versionierter 0.9.0-Fixture und Settings-Migration |
| LIN-DEB-006 | AUTOMATISIERT | `apt-get remove`, Programm weg und Nutzerdaten erhalten |
| LIN-DEB-007 | AUTOMATISIERT | `dpkg --purge`, dokumentierter Datenerhalt |
| LIN-DEB-008 | AUTOMATISIERT | absichtlich gekürztes DEB wird von `dpkg-deb --info` abgewiesen |

## Reale Desktopmatrix

| ID | Status | Nachweis |
|---|---|---|
| LIN-DESK-001 | EXTERN_OFFEN | `linux-desktop-template.md`: GNOME/X11 |
| LIN-DESK-002 | EXTERN_OFFEN | `linux-desktop-template.md`: KDE/X11 |
| LIN-DESK-003 | EXTERN_OFFEN | `linux-desktop-template.md`: GNOME/XWayland |
| LIN-DESK-004 | EXTERN_OFFEN | `linux-desktop-template.md`: natives Wayland |
| LIN-DESK-005 | EXTERN_OFFEN | `linux-desktop-template.md`: Sitzung ohne Tray |
| LIN-DESK-006 | EXTERN_OFFEN | `linux-desktop-template.md`: zwei Monitore |
| LIN-DESK-007 | EXTERN_OFFEN | `linux-desktop-template.md`: vier Skalierungsstufen |
| LIN-DESK-008 | EXTERN_OFFEN | `linux-desktop-template.md`: Logout/Login |

Die zusätzlich erforderliche Realhardwarematrix, Suspend/Resume, der wöchentliche
Acht-Stunden-Soak und drei identische Release-Candidate-Läufe werden durch
`verify-release-gates.py` und die übrigen Vorlagen in diesem Verzeichnis
erzwungen. Sie werden nicht durch simulierte Tests als bestanden ausgegeben.
