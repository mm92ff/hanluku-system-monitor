# Linux-Desktop-Freigabeprotokoll

Version/Commit:

Tester und Datum:

Distribution, Kernel, Qt/PySide6:

Desktop und Sitzung:

GPU/Treiber:

Artefakt und SHA256:

## Voraussetzungen

- Test mit neuer isolierter Konfiguration durchgeführt.
- Testartefakt entspricht exakt dem Release Candidate.
- Diagnoseexport und erforderliche Screenshots wurden abgelegt.
- Anwendung läuft ohne Root-Rechte.

## Pflichtmatrix

| ID | Umgebung | Ergebnis | Nachweis/Notiz |
|---|---|---|---|
| LIN-DESK-001 | GNOME/X11: Start, Tray, Docking, Neustartposition | OFFEN | |
| LIN-DESK-002 | KDE Plasma/X11: Start, Tray, Docking, Neustartposition | OFFEN | |
| LIN-DESK-003 | GNOME/Wayland mit `QT_QPA_PLATFORM=xcb` | OFFEN | |
| LIN-DESK-004 | natives Wayland zeigt Positionierungseinschränkung | OFFEN | |
| LIN-DESK-005 | Sitzung ohne System-Tray bleibt bedienbar | OFFEN | |
| LIN-DESK-006 | zwei Monitore inklusive negativer Koordinaten | OFFEN | |
| LIN-DESK-007 | Skalierung 100/125/150/200 Prozent | OFFEN | |
| LIN-DESK-008 | Logout/Login ohne beschädigte Daten/Geisterprozess | OFFEN | |

## Zusätzliche Lebenszyklusprüfungen

- [ ] Suspend/Resume; Sensoren und Worker erholen sich.
- [ ] Monitor im laufenden Betrieb verbunden und getrennt.
- [ ] Hardware-Redetektion nach Treiber-/Geräteänderung.
- [ ] Gespeichertes Layout nach Versionsupgrade wiederhergestellt.
- [ ] Deinstallation lässt Benutzerdaten entsprechend Dokumentation bestehen.

Nach erfolgreicher Prüfung werden zusätzlich die folgenden maschinenlesbaren
Marker aktualisiert:

SUSPEND_RESUME: OFFEN

MONITOR_HOTPLUG: OFFEN

HARDWARE_REDETECTION: OFFEN

UPGRADE_LAYOUT: OFFEN

UNINSTALL_DATA: OFFEN

## Befunde

| Priorität | Beschreibung | Ticket/Entscheidung |
|---|---|---|
| | | |

OFFENE_P0_P1: OFFEN

## Freigabe

Für eine Stable-Freigabe muss in allen acht Tabellenzeilen das Ergebnis
`BESTANDEN` stehen. Danach wird auch der folgende maschinenlesbare Marker von
`OFFEN` auf den bestandenen Status geändert:

ERGEBNIS: OFFEN
