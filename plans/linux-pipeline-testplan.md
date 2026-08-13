# Hanluku System Monitor: Test- und Härtungsplan für die Linux-Pipeline

Status: Automatisierung umgesetzt; externe Beta-/Stable-Nachweise stehen noch aus

Erstellt: 13. August 2026

Bezug: `plans/linux-portierung-plan.md`

Empfohlener Rhythmus: Sprint 0 mit einer Woche, danach fünf Sprints mit jeweils zwei Wochen

Gesamtdauer: ungefähr elf Wochen bis zur stabilen Linux-Freigabe; eine Beta kann
nach Sprint 3 erzeugt werden, sobald zusätzlich der reduzierte reale
Hardware-Nachweis aus Abschnitt 3.2 vorliegt

## Umsetzungsstand vom 13. August 2026

Die technisch automatisierbaren Teile dieses Plans sind implementiert und lokal
verifiziert. Die noch offenen Punkte sind bewusst keine fehlenden Programmteile:
Sie benötigen reale Desktop-Sitzungen, mehrere physische Hardwareprofile oder
verstreichen tatsächlich acht Stunden. Beta-/RC-Tags benötigen den reduzierten
Hardwarebeleg; ein Stable-Tag wird bis zum Vorliegen aller Nachweise maschinell
blockiert.

| Sprint | Stand | Nachweis beziehungsweise verbleibender Schritt |
|---|---|---|
| 0 | umgesetzt | `validate`, Actionlint, ShellCheck, Desktop-/GIO-Validierung, JUnit und Coverage sind in CI definiert und lokal grün |
| 1 | umgesetzt | frischer `.venv`-Bootstrap für Python 3.11/3.12, Wiederverwendung, Unicode-Pfad, realer GIO-Start und Backup-Selbsttests sind automatisiert |
| 2 | umgesetzt | Fehler-, Hotplug-, Redetektions- und 10.000-Lesezyklen-Tests für Linux-Provider sind vorhanden und grün |
| 3 | umgesetzt | Wheel, Bundle, Tar, SHA256 und DEB werden gebaut; relocatierter Start und echter Fixture-Upgrade-/Remove-/Purge-Lebenszyklus sind getestet |
| 4 | Automatisierung umgesetzt | Ubuntu-24.04- und Debian-12-Laufzeitjobs sowie Xvfb sind definiert; GNOME/KDE, XWayland, Multi-Monitor und Skalierung müssen anhand des Protokolls real ausgeführt werden |
| 5 | Testwerkzeuge und Gate umgesetzt | nächtlicher Self-hosted Hardware-Smoke, wöchentlicher Soak, datensparsamer JSON-Bericht und Beta-/Stable-Gates sind vorhanden; reale Matrix, tatsächlich verstrichener 8-Stunden-Soak und drei RC-Läufe bleiben offen |

Lokaler Abschlussstand: 225 bestandene Tests, zwei erwartete Überspringungen und
62 Prozent gemessene Gesamt-Coverage. Die Linux-Provider liegen je nach Modul bei
80 bis 88 Prozent. Zusätzlich bestanden der reale Launcher-/GIO-Test, der
relokalisierte Artefakttest und der Debian-Paketlebenszyklus in einem isolierten
Ubuntu-24.04-Container. Hosted-CI-Läufe können erst nach Push beziehungsweise
Pull Request als externer Nachweis gelten.

Die vollständige Zuordnung aller 62 stabilen Test-IDs zu konkreten Tests,
CI-Schritten oder ausdrücklich offenen externen Protokollen wird in
`docs/release-tests/test-coverage-matrix.md` gepflegt und durch Pytest auf
Vollständigkeit und Eindeutigkeit geprüft.

Die manuellen Vorlagen liegen unter `docs/release-tests/`, die tatsächlich
erzeugten Freigabenachweise gehören nach `release-evidence/<version>/`.

## 1. Zweck und Abgrenzung

Dieser Plan härtet die bestehende Linux-Pipeline vom Quellcode bis zum installierten
Release-Artefakt. Er ergänzt den allgemeinen Portierungsplan und ersetzt ihn nicht.

Abgedeckt werden:

- Python-Tests auf unterstützten Python- und Linux-Versionen,
- Shell-, Desktop-Entry- und Workflow-Validierung,
- echte Einrichtung einer fehlenden `.venv`,
- Projekt-Backup auf Linux und Windows,
- Provider-Verhalten bei normalen und fehlerhaften Sensordaten,
- Wheel, portables Linux-Bundle, Tar-Archiv und Debian-Paket,
- Installation, Upgrade, Start, Deinstallation und Konfigurationserhalt,
- X11, XWayland und dokumentiertes Verhalten unter nativem Wayland,
- reale AMD-, NVIDIA-, Intel-, CPU-, NVMe- und `hwmon`-Hardware,
- Release-Gates, Testprotokolle und Umgang mit instabilen Tests.

Nicht Bestandteil dieses Plans sind:

- eine vollständige native Wayland-Neuimplementierung der Fensterpositionierung,
- neue Sensorfunktionen ohne Bezug zur Testbarkeit,
- AppImage, Flatpak oder RPM als neue Releaseformate,
- automatischer System-Autostart,
- Installation von Python oder Systempaketen ohne ausdrückliche Zustimmung des
  Benutzers.

## 2. Auditierter Ausgangsstand

Der vor der Umsetzung auditierte Stand umfasste 189 bestandene Tests und zwei
erwartete Überspringungen.
Die reguläre CI führt die Python-Suite unter Ubuntu und Windows mit Python 3.11 und
3.12 aus. Der Linux-Artefaktjob baut ein PyInstaller-Bundle und ein Debian-Paket,
startet das Bundle und prüft Installation, ein simuliertes Upgrade, X11 über Xvfb
und Deinstallation.

| Bereich | Aktueller Stand | Wesentliche Lücke |
|---|---|---|
| Python-Logik | gut | keine Coverage-Baseline und keine Flake-Auswertung |
| Linux-Provider | gute Fake-sysfs-/NVML-/AMD-Tests | keine echte Hardware im Hosted Runner |
| Wheel | Build und Installation außerhalb des Checkouts | noch keine Prüfung aller optionalen Plattformabhängigkeiten |
| Portables Bundle | Build und Start mit Auto-/Null-Provider | nicht aus einem frisch entpackten, verschobenen Archiv gestartet |
| Debian-Paket | Installieren, simuliertes Upgrade, X11-Start, Entfernen | kein Upgrade von einem echten vorherigen Release |
| Root-`.desktop` | Inhalt statisch geprüft und lokal validiert | kein tatsächlicher Start über GLib/GIO in CI |
| `.venv`-Bootstrap | Skriptinhalt statisch geprüft | keine reale Einrichtung in einem sauberen Checkout |
| Projekt-Backup | lokaler Linux-Selbsttest grün | Linux- und Windows-Selbsttest fehlen in CI |
| Desktopmatrix | Offscreen und Xvfb | kein GNOME/KDE, XWayland, Multi-Monitor oder Skalierung |
| Langzeitstabilität | kurzer lokaler Provider-Stress | kein 8-Stunden-Soak, Suspend/Resume oder Hotplug |

Die hohe Anzahl vorhandener Tests ist eine gute Basis, aber kein Ersatz für die
fehlenden End-to-End-Pfade. Insbesondere dürfen Tests, die nur nach Text in einem
Skript suchen, nicht als Nachweis gelten, dass der betreffende Starter wirklich
funktioniert.

## 3. Zielzustand und verbindliche Qualitätsgates

### 3.1 Pull-Request-Gate

Jeder Pull Request muss vor dem Merge folgende Prüfungen bestehen:

1. Workflow-, Shell- und Desktop-Entry-Validierung.
2. Python-Suite unter Linux und Windows mit Python 3.11 und 3.12.
3. Wheel-Build und Installation außerhalb des Repositorys.
4. Linux-Launcher-End-to-End-Test in einem Pfad mit Leerzeichen.
5. Linux-Backup-Selbsttest.
6. Linux-Bundle- und Debian-Build mit Artefakt-Smoke.
7. Keine unbeabsichtigten Windows-Bibliotheken im Linux-Artefakt.
8. Keine unaufgelösten Fehler oder ohne Ablaufdatum ausgeblendeten Tests.

### 3.2 Beta-Gate

Eine Beta darf veröffentlicht werden, wenn zusätzlich gilt:

- Ubuntu 22.04 und 24.04 sind grün,
- Debian-Paket und portables Tar-Archiv sind installierbar beziehungsweise
  entpackbar und von einem fremden Pfad startbar,
- Checksummen wurden erzeugt und anschließend verifiziert,
- Upgrade vom letzten veröffentlichten Paket erhält Benutzereinstellungen,
- mindestens ein echter NVIDIA- oder AMD-Rechner und ein Rechner ohne diskrete
  GPU wurden getestet,
- bekannte Desktop-Einschränkungen sind in `docs/linux.md` dokumentiert.

### 3.3 Stable-Gate

Ein stabiler Linux-Release benötigt darüber hinaus:

- die vollständige Realhardwarematrix aus Sprint 5,
- GNOME und KDE unter X11 oder XWayland,
- einen dokumentierten nativen Wayland-Test mit erwartetem Einschränkungshinweis,
- Multi-Monitor und 100/125/150/200 Prozent Skalierung,
- Suspend/Resume und Geräte-Redetektion,
- einen 8-Stunden-Soak ohne Prozessabsturz und ohne fortlaufendes Speicherwachstum,
- drei aufeinanderfolgende grüne Release-Pipeline-Läufe desselben Release
  Candidates,
- keine offenen Fehler der Priorität P0 oder P1.

## 4. Zielarchitektur der Pipeline

Die Pipeline wird nach Laufzeit und Aussagekraft getrennt:

| Job | Auslöser | Zielzeit | Inhalt |
|---|---|---:|---|
| `validate` | jeder Push/PR | 3 Minuten | Actionlint, ShellCheck, `bash -n`, Desktop-Validierung |
| `tests` | jeder Push/PR | 10 Minuten | Python-Matrix Linux/Windows 3.11/3.12 |
| `launcher-e2e` | jeder Push/PR | 10 Minuten | frischer Checkout, `.venv`-Bootstrap, Desktop-Starter, Backup |
| `linux-artifact` | jeder Push/PR | 20 Minuten | Bundle, Tar, DEB, Checksummen, Smoke |
| `linux-distro` | Hauptbranch/nachts | 30 Minuten | Ubuntu 22.04, Ubuntu 24.04, Debian 12 |
| `desktop-integration` | Hauptbranch/nachts | 30 Minuten | Xvfb/X11, optional Weston/XWayland, Tray-Fallback |
| `hardware-smoke` | nachts/manuell | 30 Minuten | selbst gehostete reale Hardware |
| `hardware-soak` | wöchentlich/manuell | 9 Stunden | 8-Stunden-Lauf plus Vor-/Nachdiagnose |
| `release` | Versions-Tag | 30 Minuten | alle Gates, Artefaktdownload, Signatur/Checksummen, Veröffentlichung |

Schnelle Jobs dürfen parallel laufen. `linux-artifact` darf erst nach erfolgreicher
Validierung und Python-Suite veröffentlichungsfähige Artefakte bereitstellen. Ein
Tag-Release darf nur von allen erforderlichen Plattformjobs abhängen und darf bei
einem fehlenden Artefakt nicht teilweise veröffentlicht werden.

## 5. Testkatalog

Jeder neue Test erhält eine stabile ID im Namen, in einer Markierung oder im
manuellen Protokoll. Dadurch kann ein Releasebericht klar zeigen, welches Gate
bestanden wurde.

### 5.1 Statische und strukturelle Tests

| ID | Test | Erwartung |
|---|---|---|
| LIN-VAL-001 | `.github/workflows/*.yml` mit Actionlint | keine Syntax-, Ausdrucks- oder Jobabhängigkeitsfehler |
| LIN-VAL-002 | alle `*.sh` mit `bash -n` | keine Shell-Syntaxfehler |
| LIN-VAL-003 | alle `*.sh` mit ShellCheck | keine ungeklärten Fehler ab Schweregrad `warning` |
| LIN-VAL-004 | alle `.desktop` mit `desktop-file-validate` | keine Fehler; Hinweise werden geprüft und bewusst entschieden |
| LIN-VAL-005 | Root-Desktopdateien über GLib/GIO laden | `Exec`, Name, Terminalmodus und `%k` sind interpretierbar |
| LIN-VAL-006 | Paketinhalt statisch prüfen | Assets, Lizenz, Hinweise und Entry Points sind vorhanden |
| LIN-VAL-007 | Linux-Spezifikation prüfen | keine Windows-DLLs, `pythonnet`- oder LHM-Laufzeit im Bundle |

### 5.2 Launcher- und `.venv`-Tests

| ID | Szenario | Erwartung |
|---|---|---|
| LIN-LCH-001 | Checkout ohne `.venv`, Python 3.11 | `.venv` wird erzeugt und `--setup-only` endet mit Code 0 |
| LIN-LCH-002 | Checkout ohne `.venv`, Python 3.12 | Verhalten wie LIN-LCH-001 |
| LIN-LCH-003 | vorhandene gültige `.venv` | Umgebung wird wiederverwendet; keine Neuinstallation |
| LIN-LCH-004 | vorhandene unvollständige `.venv` | fehlende Runtime-Abhängigkeiten werden installiert |
| LIN-LCH-005 | vorhandene zu alte Python-Version | klarer Fehler, keine teilweise gestartete GUI |
| LIN-LCH-006 | kein geeignetes Python im `PATH` | verständlicher Fehler und Exitcode ungleich 0 |
| LIN-LCH-007 | Projektpfad mit Leerzeichen und Nicht-ASCII-Zeichen | Setup und Start funktionieren |
| LIN-LCH-008 | fremdes `LD_LIBRARY_PATH` | GUI erhält die Variable nicht |
| LIN-LCH-009 | `XDG_CACHE_HOME` gesetzt | Launcher-Protokoll wird ausschließlich dort geschrieben |
| LIN-LCH-010 | Start über GIO/`.desktop` | `%k` löst den richtigen Checkout auf |
| LIN-LCH-011 | Setupfehler im Desktopmodus | Log bleibt erhalten; Benachrichtigung ist best-effort und blockiert nicht |

Der Bootstrap-Test muss das Skript wirklich ausführen. Ein bloßer Vergleich von
Quelltextfragmenten ist nur eine zusätzliche Regressionserkennung und erfüllt
LIN-LCH-001 bis LIN-LCH-011 nicht.

### 5.3 Backup-Tests

| ID | Szenario | Erwartung |
|---|---|---|
| LIN-BKP-001 | `create-project-backup.sh --self-test` | Exitcode 0, erforderliche Dateien enthalten |
| LIN-BKP-002 | normales Linux-Backup | geprüftes `.tar.gz` mit eindeutiger Zeit-/Kollisionskennung |
| LIN-BKP-003 | vorhandene `.venv`, `dist`, `build`, Caches | alle ausgeschlossenen Pfade fehlen im Archiv |
| LIN-BKP-004 | `.git` und nicht committete Datei | beide sind im Archiv enthalten |
| LIN-BKP-005 | vorhandenes älteres Backup | Backup archiviert sich nicht selbst |
| LIN-BKP-006 | Pfad mit Leerzeichen/Nicht-ASCII | Archiv wird erstellt und vollständig gelistet |
| LIN-BKP-007 | simulierter Schreib-/Tar-Fehler | keine fertige unbestätigte Datei, temporäre Datei bereinigt |
| LIN-BKP-008 | Integritätsfehler | Zielarchiv wird nicht veröffentlicht |
| WIN-BKP-001 | `create-project-backup.bat --self-test` | analoger Windows-Inhalt und Ausschlüsse |
| BKP-XPL-001 | Linux-/Windows-Pflichtdateiliste | beide Plattformstarter sichern denselben Projektumfang |

### 5.4 Provider- und Service-Tests

| ID | Szenario | Erwartung |
|---|---|---|
| LIN-HW-001 | lesbare `hwmon`-Temperatur/Fan/Power | korrekte Einheiten und Rollen |
| LIN-HW-002 | ungültiger, leerer oder verschwindender sysfs-Wert | Einzelfehler; andere Sensoren bleiben verfügbar |
| LIN-HW-003 | Berechtigung verweigert | Diagnose statt Prozessabsturz |
| LIN-HW-004 | Umnummerierung `hwmonN` | stabile Sensor-IDs |
| LIN-HW-005 | NVIDIA vollständig/teilweise/nicht installiert | Capability-basierte Sensorliste und sauberer Fallback |
| LIN-HW-006 | AMD dGPU/APU mit Teilmetriken | nur vorhandene Metriken, korrekte DPM-Takte |
| LIN-HW-007 | PCI-Duplikate zwischen hwmon und GPU-Provider | ein logisches Gerät, priorisierte Spezialwerte |
| LIN-HW-008 | Provider fällt während des Lesens aus | Backoff ohne Blockade anderer Provider |
| LIN-HW-009 | Gerät erscheint oder verschwindet | Redetektion aktualisiert Katalog und Auswahl stabil |
| LIN-HW-010 | wiederholtes Start/Close | native Ressourcen genau einmal freigegeben |
| LIN-HW-011 | 10.000 Fake-Lesezyklen | keine unbeschränkte Fehlerliste oder relevante Speicherzunahme |

### 5.5 Bundle-, Tar- und Debian-Tests

| ID | Szenario | Erwartung |
|---|---|---|
| LIN-ART-001 | sauberer PyInstaller-Build | genau ein erwartetes Bundle entsteht |
| LIN-ART-002 | Bundle-Inventar | Assets/Lizenzen vorhanden, Windows-Laufzeit fehlt |
| LIN-ART-003 | Auto-, Null- und Fake-Provider | Bundle startet und beendet den Smoke kontrolliert |
| LIN-ART-004 | Bundle an fremden Pfad verschieben | Start unabhängig vom Checkout und aktuellen Arbeitsordner |
| LIN-ART-005 | Tar erstellen, neu entpacken und starten | ausführbare Rechte und relative Ressourcen bleiben korrekt |
| LIN-ART-006 | absichtlich fremdes `LD_LIBRARY_PATH` | gebündeltes Qt startet weiterhin |
| LIN-ART-007 | SHA256-Datei | `sha256sum --check` bestätigt jedes Releaseartefakt |
| LIN-DEB-001 | Paketmetadaten | Name, Version, Architektur und Abhängigkeiten korrekt |
| LIN-DEB-002 | frische Installation | Binary, Desktopdatei, Icon und Dokumentation korrekt installiert |
| LIN-DEB-003 | Offscreen-Start | Exitcode 0 im kontrollierten Smoke |
| LIN-DEB-004 | X11-Start über Xvfb | Qt verwendet `xcb`, kontrollierter Exitcode 0 |
| LIN-DEB-005 | Upgrade vom letzten echten Release | neue Version aktiv, Konfiguration erhalten |
| LIN-DEB-006 | Deinstallation | Programmdateien entfernt, Benutzerkonfiguration bleibt |
| LIN-DEB-007 | Purge | dokumentiertes Verhalten; keine fremden Dateien entfernt |
| LIN-DEB-008 | beschädigtes oder unvollständiges Paket | Pipeline erkennt den Fehler vor Veröffentlichung |

### 5.6 Desktop- und manuelle Systemtests

| ID | Umgebung | Prüfung |
|---|---|---|
| LIN-DESK-001 | GNOME/X11 | Start, Tray, Verschieben, Docking, Neustartposition |
| LIN-DESK-002 | KDE Plasma/X11 | dieselben Prüfungen |
| LIN-DESK-003 | GNOME/Wayland mit XWayland | Start mit `QT_QPA_PLATFORM=xcb`, globale Positionierung |
| LIN-DESK-004 | natives Wayland | Start möglich, Einschränkung korrekt angezeigt |
| LIN-DESK-005 | Sitzung ohne Tray | Anwendung bleibt bedienbar und beendbar |
| LIN-DESK-006 | zwei Monitore | Positionen, negative Koordinaten, Monitorwechsel |
| LIN-DESK-007 | 100/125/150/200 Prozent Skalierung | Widgets, Fonts und gespeicherte Positionen bleiben verwendbar |
| LIN-DESK-008 | Logout/Login | keine beschädigten Einstellungen oder Geisterprozesse |

## 6. Sprintplan

### Sprint 0: Messbare Baseline und CI-Validierung

Dauer: eine Woche

#### Ziele

- Die Pipeline selbst wird vor der Anwendung validiert.
- Testresultate und Fehlerartefakte sind nachvollziehbar.
- Statische Texttests werden klar von echten End-to-End-Tests getrennt.

#### Aufgaben

1. Job `validate` vor `tests` und `linux-artifact` einführen.
2. Actionlint, ShellCheck, `bash -n` und `desktop-file-validate` integrieren.
3. GLib/GIO-Parser-Test für alle Root- und Paket-Desktopdateien hinzufügen.
4. Pytest-Markierungen `unit`, `integration`, `artifact`, `desktop`, `hardware`
   registrieren.
5. JUnit-XML und vollständige Logs bei Fehlern als CI-Artefakt hochladen.
6. Testanzahl und Laufzeit je Job dokumentieren.
7. Coverage zunächst nur messen; noch kein willkürliches globales Prozentgate
   setzen. Für `hardware/`, `utils/settings_manager.py` und Launcher-Hilfscode wird
   eine separate Baseline erfasst.
8. Wiederholungen fehlgeschlagener Tests bleiben deaktiviert, damit Flakes nicht
   verdeckt werden.

#### Tests

- LIN-VAL-001 bis LIN-VAL-007.
- Bestehende vollständige Python-Matrix.
- Negativprobe: absichtlich ungültige temporäre `.desktop`-Datei muss den
  Validator fehlschlagen lassen.

#### Abnahmekriterien

- `validate` schlägt bei ungültigem YAML, Shell oder Desktop Entry zuverlässig fehl.
- Alle Prüfwerkzeuge sind mit einer festen Hauptversion oder reproduzierbar
  installierten Version dokumentiert.
- Ein fehlgeschlagener Test liefert ohne erneuten Lauf genügend Diagnosematerial.
- Schnelle PR-Jobs bleiben im Normalfall unter 15 Minuten.

### Sprint 1: Launcher-, `.venv`- und Backup-End-to-End

Dauer: zwei Wochen

#### Ziele

- Der Doppelklick-Starter funktioniert in einem wirklich frischen Checkout.
- Linux- und Windows-Projektsicherungen sind automatisiert verifiziert.

#### Aufgaben

1. Für den Launcher einen temporären Checkout ohne `.venv`, `dist` und `build`
   erzeugen.
2. `scripts/run-dev-linux.sh --setup-only` dort mit Python 3.11 und 3.12 ausführen.
3. Den Checkout zusätzlich in einem Pfad mit Leerzeichen und Unicode testen.
4. Zweiten Lauf ausführen und beweisen, dass die vorhandene `.venv` wiederverwendet
   wird.
5. Fehlerpfade für fehlendes Python, ungültiges `HANLUKU_PYTHON`, fehlendes
   `venv`-Modul und fehlgeschlagene Paketinstallation kontrolliert simulieren.
6. Root-Desktopstarter über GIO oder eine äquivalente GLib-Ausführung starten;
   die GUI beendet sich über `HANLUKU_SMOKE_TEST_MS`.
7. Launcher-Log mit isoliertem `XDG_CACHE_HOME` als Fehlerartefakt erfassen.
8. Linux-Backup-Selbsttest in den PR-Job aufnehmen.
9. Normales Backup in einem temporären Checkout erzeugen, öffnen und Inhalt sowie
   Ausschlüsse prüfen.
10. Windows-Backup-Selbsttest in den Windows-Job aufnehmen.

#### Tests

- LIN-LCH-001 bis LIN-LCH-011.
- LIN-BKP-001 bis LIN-BKP-008.
- WIN-BKP-001 und BKP-XPL-001.

#### Abnahmekriterien

- Kein Launcher-Test beruht ausschließlich auf Quelltextsuche.
- Ein sauberer Checkout lässt sich allein über den vorgesehenen Linux-Starter
  einrichten.
- Setupfehler produzieren Exitcode ungleich 0 und ein verständliches Log.
- Backup-Selbsttests laufen auf jedem PR für Linux und Windows.
- Es bleiben nach einem fehlgeschlagenen Backup keine als fertig benannten Archive.

### Sprint 2: Provider-Resilienz und Langlauf auf simulierten Daten

Dauer: zwei Wochen

#### Ziele

- Kernel- und Treiberfehler bleiben lokal begrenzt.
- Hotplug, Teilmetriken und lange Läufe werden deterministisch geprüft.

#### Aufgaben

1. Fake-sysfs-Fixtures um Berechtigungsfehler, leere Dateien, extreme Werte,
   verschwindende Symlinks und Gerätetausch erweitern.
2. NVML-Tests für fehlende Bibliothek, Initialisierungsfehler, verlorenes Gerät und
   einzelne nicht unterstützte Funktionen ergänzen.
3. AMD-Tests für dGPU, APU, fehlenden VRAM, wechselnde DPM-Zeilen und mehrere Karten
   erweitern.
4. Redetektion bei Hinzufügen/Entfernen eines Geräts prüfen.
5. Composite-Provider über viele Fehler-/Erholungszyklen testen.
6. 10.000 deterministische Fake-Lesezyklen mit Speicher- und Laufzeitmessung
   ausführen.
7. Grenzwerte nur anhand einer dokumentierten Baseline setzen; langsame Hosted
   Runner dürfen nicht durch unrealistische Millisekundengates flaken.

#### Tests

- LIN-HW-001 bis LIN-HW-011.
- Bestehende Hardware-Contract- und Service-Suite.
- Negative Tests dürfen keine echten `/sys`-Dateien verändern und benötigen keine
  Root-Rechte.

#### Abnahmekriterien

- Ein fehlerhafter Sensor oder Provider stoppt keine gesunde Quelle.
- Redetektion hinterlässt keine ungültige Auswahl oder native Ressource.
- Der Langlauf zeigt keine monoton wachsende Fehlerhistorie und keine relevante,
  reproduzierbare Speicherzunahme.
- Alle simulierten Hardwaretests laufen auf normalen GitHub-Runnern.

### Sprint 3: Releaseartefakte und echter Paketlebenszyklus

Dauer: zwei Wochen

#### Ziele

- Das veröffentlichte Artefakt, nicht nur der Quellcode, wird geprüft.
- Upgrade und Checksummen entsprechen dem echten Releaseablauf.

#### Aufgaben

1. Bundle in einem sauberen Job bauen und Inventar maschinenlesbar erfassen.
2. Portables Tar-Archiv erzeugen, in ein neues Verzeichnis entpacken und von einem
   fremden Arbeitsverzeichnis starten.
3. Ausführungsrechte und Ressourcenzugriff nach dem Entpacken prüfen.
4. Auto-, Null- und Fake-Provider-Smoke aus dem gebauten Bundle ausführen.
5. Checksummen erzeugen und im selben Job mit `sha256sum --check` validieren.
6. Debian-Metadaten, Dateirechte, Desktopdatei, Icon, Lizenzen und changelog prüfen.
7. Letztes echtes Releasepaket als Upgradebasis laden. Falls noch keines existiert,
   wird ein versioniertes Testfixture verwendet; das aktuelle Paket mit nur
   geänderter Versionsnummer ist danach kein ausreichender Upgradebeleg mehr.
8. Vor dem Upgrade Testkonfiguration und Layout anlegen; nach dem Upgrade Inhalt
   und Schema prüfen.
9. Unterschied zwischen `remove` und `purge` dokumentieren und testen.
10. Releasejob darf nur die exakt getesteten Artefakte herunterladen und
    veröffentlichen.

#### Tests

- LIN-ART-001 bis LIN-ART-007.
- LIN-DEB-001 bis LIN-DEB-008.
- Wheel-Installation weiterhin unter Linux und Windows.

#### Abnahmekriterien

- Alle veröffentlichten Dateien wurden im selben Workflow gebaut und getestet.
- Das entpackte Tar-Archiv startet ohne Checkout und ohne lokale `.venv`.
- Upgrade erhält Einstellungen und Layouts.
- SHA256-Verifikation schlägt nach einer absichtlichen Byteänderung zuverlässig fehl.
- Nach Deinstallation fehlen Programmdateien; Benutzerdaten entsprechen dem
  dokumentierten Verhalten.

Nach diesem Sprint ist eine als solche gekennzeichnete Beta zulässig, sofern die
Beta-Gates aus Abschnitt 3.2 einschließlich des parallel erbrachten reduzierten
Realhardware-Nachweises erfüllt sind.

### Sprint 4: Distributionen und Desktop-Sitzungen

Dauer: zwei Wochen

#### Ziele

- Die Qt-Anwendung wird nicht nur offscreen, sondern in repräsentativen Linux-
  Sitzungen geprüft.
- Die dokumentierte X11-/XWayland-Grenze ist praktisch belegt.

#### Aufgaben

1. Ubuntu 22.04 als minimale Buildbasis beibehalten.
2. Ubuntu 24.04 als aktuelles Laufzeitziel ergänzen.
3. Debian 12 mindestens für portables Bundle und Paketabhängigkeitsprüfung ergänzen.
4. Xvfb-Test um Fenstererzeugung, kontrolliertes Schließen und No-Tray-Fallback
   erweitern.
5. Optionalen Weston-/XWayland-Nachtjob prototypisieren; bei hoher Instabilität als
   manuelles VM-Gate führen statt PRs zu blockieren.
6. GNOME-, KDE-, Multi-Monitor- und Skalierungsmatrix als wiederholbares manuelles
   Protokoll mit Screenshots und Diagnoseexport definieren.
7. Sicherstellen, dass natives Wayland den Benutzer informiert, aber nicht wegen
   fehlender globaler Positionierung abstürzt.

#### Tests

- LIN-DESK-001 bis LIN-DESK-008.
- LIN-DEB-003 und LIN-DEB-004 auf allen sinnvoll automatisierbaren Zielen.
- Mindestens ein Test ohne verfügbares System-Tray.

#### Abnahmekriterien

- Ubuntu 22.04 und 24.04 sind automatisiert grün.
- GNOME und KDE haben ein vollständig ausgefülltes manuelles Protokoll.
- XWayland ist als vollständiger Overlaypfad bestätigt oder mit konkreter
  Einschränkung dokumentiert.
- Native-Wayland-Abweichungen werden nicht als X11-Regression fehlklassifiziert.

### Sprint 5: Realhardware, Soak und Stable-Freigabe

Dauer: zwei Wochen plus gegebenenfalls Beobachtungszeit

#### Ziele

- Simulierte Providerdaten werden durch echte Kernel- und Treiberpfade ergänzt.
- Der Release Candidate besteht Langzeit- und Lebenszyklustests.

#### Hardwarematrix

| Profil | Mindestabdeckung |
|---|---|
| CPU ohne diskrete GPU | Intel oder AMD, CPU-/Board-/NVMe-`hwmon` |
| NVIDIA | NVML, Temperatur, Last, VRAM, Takt, Power; Teilmetriken zulässig |
| AMD dGPU | DRM/sysfs, `hwmon`, Hotspot, VRAM, DPM-Takte |
| AMD APU | kein erzwungener dedizierter VRAM, verfügbare Teilmetriken |
| Intel-Grafik | vorhandene Kernelmetriken, sauber ausgeblendete fehlende Rollen |
| Multi-GPU | stabile Auswahl und keine doppelte PCI-Geräteanzeige |

#### Aufgaben

1. Selbst gehostete Runner nur mit minimalen Repository-Rechten und ohne
   Release-Schreibrecht konfigurieren.
2. Hardware-Smoke als manuellen und nächtlichen Workflow mit Diagnoseexport
   implementieren.
3. Suspend/Resume, Treiber-Neuladen soweit sicher, Monitorwechsel und
   Geräte-Redetektion testen.
4. Achtstündigen Lauf mit periodischer Erfassung von RSS, CPU-Zeit,
   Providerlatenz, Fehlerrate und offenen Handles durchführen.
5. Release Candidate dreimal vollständig durch die Release-Pipeline laufen lassen.
6. Ergebnisse, Hardware/Driver-Versionen, Desktop und Kernel in einem
   Release-Testbericht festhalten.
7. Alle P0-/P1-Befunde schließen; P2/P3 müssen dokumentiert und bewusst für den
   Release akzeptiert sein.

#### Abnahmekriterien

- Jedes Pflichtprofil der Hardwarematrix hat einen bestandenen Bericht.
- Suspend/Resume erfordert keinen Prozessneustart oder ist als bekannte
  Einschränkung mit sicherem Wiederanlauf dokumentiert.
- Der Soak endet ohne Absturz und ohne fortlaufenden Ressourcenanstieg.
- Drei identische Release-Candidate-Läufe sind vollständig grün.
- Erst danach wird der Status `stable` freigegeben.

## 7. Testdaten und Isolation

Automatisierte Tests müssen folgende Regeln einhalten:

1. `XDG_CONFIG_HOME`, `XDG_CACHE_HOME`, `HOME` und Arbeitsverzeichnis werden pro
   Test isoliert, soweit das getestete Verhalten dies erlaubt.
2. Tests schreiben niemals in echte Benutzerkonfigurationen.
3. Fake-sysfs liegt ausschließlich unter einem temporären Verzeichnis.
4. Linux-Provider-Tests benötigen keine Root-Rechte.
5. Paketlebenszyklustests dürfen `sudo` nur im dedizierten kurzlebigen CI-Runner
   verwenden.
6. Testarchive und temporäre Pakete werden auch nach Fehlern entfernt oder als
   bewusstes Diagnoseartefakt hochgeladen.
7. Tests dürfen keine vorherige `.venv`, kein lokales `dist` und keine Imports aus
   dem Repository-Root voraussetzen.
8. Zeiten und Speichergrenzen werden mit einer Baseline begründet und nicht so eng
   gewählt, dass normale Hosted-Runner-Schwankungen zu Flakes führen.

## 8. Flake-, Fehler- und Artefaktstrategie

- Ein fehlgeschlagener Test wird nicht automatisch erneut ausgeführt, um ein
  scheinbar grünes Ergebnis zu erzeugen.
- Ein als Flake bestätigter Test erhält ein Ticket, Verantwortlichen und ein
  Ablaufdatum von höchstens zwei Sprints.
- Quarantäneprüfungen laufen weiter, blockieren zeitlich begrenzt aber nicht den
  PR; sie bleiben im Bericht sichtbar.
- Bei GUI-Fehlern werden Log, Qt-Plugin-Diagnose, Sitzungvariablen und wenn möglich
  Screenshot hochgeladen.
- Bei Providerfehlern werden normalisierte Diagnose, Katalog und Fehlerstatus ohne
  private Benutzerpfade veröffentlicht.
- Bei Paketfehlern werden `dpkg-deb --info`, Dateiliste, Installationslog und
  Checksummen hochgeladen.
- Secrets, persönliche Konfigurationen und vollständige Hardware-Seriennummern
  dürfen nie Teil eines CI-Artefakts sein.

## 9. Verantwortliche Nachweise pro Release

Vor jedem Beta- oder Stable-Tag wird eine kompakte Checkliste ausgefüllt:

- Commit-ID und erwartete Versionsnummer,
- Links auf alle erforderlichen CI-Jobs,
- SHA256 der getesteten Releaseartefakte,
- getestete Distributionen, Python-Versionen und Desktop-Sitzungen,
- reale Hardwareprofile samt Kernel-/Treiberversion,
- Upgradequelle und Ergebnis der Konfigurationsmigration,
- Dauer und Ergebnis des Soak-Tests,
- offene bekannte Probleme mit Priorität und Freigabeentscheidung.

Das Protokoll kann als GitHub-Release-Anhang oder versionierte Datei unter
`docs/release-tests/` abgelegt werden. Ein Stable-Release ohne diesen Nachweis ist
nicht zulässig.

## 10. Gesamtabnahme

Der Plan gilt erst als umgesetzt, wenn alle folgenden Punkte erfüllt sind:

1. Sprints 0 bis 5 sind mit ihren Abnahmekriterien abgeschlossen.
2. Alle P0-/P1-Testfälle laufen automatisiert oder besitzen ein reproduzierbares,
   signiertes manuelles Protokoll, wenn Hosted Runner technisch ungeeignet sind.
3. Der `.venv`-Bootstrap und beide Backupskripte werden tatsächlich ausgeführt und
   nicht nur statisch untersucht.
4. Wheel, Bundle, Tar und Debian-Paket werden außerhalb des Checkouts geprüft.
5. Mindestens Ubuntu 22.04 und 24.04 sowie eine Debian-/Mint-nahe Umgebung sind
   belegt.
6. Reale NVIDIA-, AMD- und CPU-/NVMe-hwmon-Pfade wurden geprüft; nicht vorhandene
   Intel-Metriken werden capability-basiert behandelt.
7. Desktop-, Multi-Monitor-, Skalierungs-, Suspend-/Resume- und Soak-Protokolle
   liegen vor.
8. Drei vollständige Release-Candidate-Läufe sind nacheinander grün.

Bis dahin bleibt die korrekte Bezeichnung des Linux-Artefakts `Beta`. Die Pipeline
ist bereits eine belastbare Grundlage, aber erst die End-to-End-, Desktop- und
Realhardware-Gates rechtfertigen die Kennzeichnung als stabiler Linux-Release.
