# Hanluku System Monitor: Plan für Windows- und Linux-Unterstützung

Status: Implementierung auditiert; lokal umsetzbare Lücken geschlossen, stabile Release-Freigabe noch offen

Planungsbasis: eine gemeinsame Codebasis, ein Repository, getrennte Plattform-Provider und Build-Artefakte

Empfohlener Rhythmus: zweiwöchige Sprints; Sprint 0 darf als einwöchiger Vorbereitungssprint ausgeführt werden

Primäres Linux-Ziel: X11/XWayland; native Wayland-Unterstützung ist ein separates Folgevorhaben

## Auditierter Umsetzungsstand vom 13. August 2026

Die technische Portierung wurde in derselben Codebasis umgesetzt. Der Anwendungskern liegt als installierbares `src/hanluku_system_monitor`-Paket vor; Windows und Linux verwenden getrennte Provider und Build-Spezifikationen. Ein erneuter Soll-/Ist-Abgleich hat mehrere zuvor zu optimistisch als erledigt markierte Punkte gefunden und in Code, Tests, CI und Dokumentation ergänzt.

| Sprint | Stand | Nachweis |
|---|---|---|
| 0 | umgesetzt | `pyproject.toml`, echtes `src/`-Layout, paketierte Assets, Wheel-Build und Import außerhalb des Checkouts |
| 1 | umgesetzt | Qt-freie Modelle, produktiver deterministischer Fake-Provider, Contract-/Fehler-/Capability-Tests und ADR |
| 2 | Code umgesetzt; natives Gate offen | LibreHardwareMonitor ist isoliert; echte Windows-/LHM-Hardware und die neu konfigurierte EXE-CI müssen auf Windows laufen |
| 3 | umgesetzt | UI/Worker/Tray/Diagnose verwenden Katalog/Snapshots; CSV-Lesestatus, Teilfehler, Latenzen, Backoff und genau-einmal-Shutdown sind getestet |
| 4 | umgesetzt, dokumentierte Abweichung | direkter Kernel-`hwmon`-Adapter statt `sensors -j`; Units, Einzelfehler und stabile IDs sind mit Fake-sysfs getestet |
| 5 | Code umgesetzt; AMD-Realgate offen | NVML, AMD DRM/sysfs einschließlich APU-DPM-Takten, PCI-Deduplizierung, Teilquellenfehler und Multi-GPU-Stabilität sind getestet |
| 6 | umgesetzt | Schema 2, Pre-Migration-Backup, provider-/fingerprintbezogener Cache, portable Importe, Inkompatibilitätsstatus und erweiterter Explorer |
| 7 | Code umgesetzt; Desktopmatrix offen | X11/XWayland-Erkennung, Wayland-Hinweis, No-Tray-Fallback, explizites Autostart-Konzept und `.desktop`; KDE/Multi-Monitor/Skalierung bleiben manuell |
| 8 | Pipeline umgesetzt; native CI-Ausführung offen | getrennte Specs, Linux-Bundle, `.deb`, Install/Upgrade/Uninstall-Job, Checksums, Lizenzhinweise und atomarer Dual-Plattform-Tag-Release |
| 9 | teilweise umgesetzt | lokale Tests, Wheel-/Artefakt-Smoke, reale Linux-Probe, Latenzmessung und Kurzstress sind grün; Langzeit-/Realgates bleiben offen |

Aktueller lokaler Stand nach dem Audit: 186 Tests bestanden; die plattformspezifischen EXE- und regulär deaktivierten Artefakt-Smokes werden im normalen Lauf erwartungsgemäß übersprungen. Der Linux-Artefakt-Smoke wurde separat erfolgreich ausgeführt. Wheel, portables Bundle und `.deb` wurden gebaut; das Bundle enthält keine Windows-DLLs, kein `pythonnet` und auch nicht das nicht auflösbare optionale Qt-TIFF-Plugin. Auf dem Entwicklungsrechner wurden `k10temp`, NVMe und eine NVIDIA-GPU mit 11 von 11 lesbaren Sensorwerten erkannt. Ein Kurzstresstest mit 500 vollständigen Provider-Lesezyklen endete ohne Sensorfehler, mit durchschnittlich rund 0,41 ms Provider-Lesezeit und 16 KiB RSS-Differenz.

Noch keine lokal belegte Freigabe sind der 8-Stunden-Soak, Windows-VM-/LHM-/EXE-Lauf, AMD-Realgardware, KDE-/Multi-Monitor-/Skalierungsprüfung, Suspend/Resume und die Ausführung des neuen `.deb`-Lebenszyklusjobs auf einem sauberen CI-Runner. Diese Punkte bleiben ehrliche externe Release-Gates; der Plan darf deshalb noch nicht als vollständig abgenommen oder als stabiler Release Candidate bezeichnet werden.

### Bewusste Abweichungen vom ursprünglichen Plan

- Linux liest `hwmon` direkt. Dadurch entfallen `sensors -j` und dessen Parser-Fixtures; getestet werden stattdessen temporäre sysfs-Bäume. Das reduziert eine Prozess- und Locale-Abhängigkeit.
- Linux benötigt keinen persistenten Sensor-Mapping-Cache, weil IDs aus sysfs-/PCI-/UUID-Identitäten entstehen. Der heuristische Windows-LHM-Cache ist dagegen explizit nach Provider und Hardwarefingerprint versioniert.
- AppImage war optional und wird im ersten Schritt nicht ausgeliefert. Das unterstützte Linux-Releaseformat ist `.deb` plus portables Tar-Archiv.
- Qt-Offscreen deckt Logik und Start ab; es ersetzt nicht die im Plan ausdrücklich manuell bleibenden Window-Manager-, Tray- und Positionierungstests.

## 1. Entscheidung und Zielbild

Die Windows- und Linux-Version bleiben im bestehenden Repository `Hanluku-system-monitor`. Es wird kein dauerhaft getrenntes `Hanluku-linux`-Repository und keine langfristige Linux-Branch angelegt.

Die gemeinsame Anwendung enthält UI, Einstellungen, Layouts, Verlauf, Alarmierung und plattformneutrale Systemmetriken. Hardwarezugriffe und Distribution werden je Plattform getrennt:

```text
Gemeinsame Anwendung
├── UI, Widgets, Layouts, Tray-Fallback
├── Datenformatierung, Alarmierung, Verlauf
├── psutil: CPU, RAM, Disk, Netzwerk und I/O
└── HardwareService
    ├── WindowsLhmProvider
    └── LinuxCompositeProvider
        ├── lm-sensors/libsensors bzw. hwmon
        ├── NVIDIA NVML
        ├── AMD amdgpu sysfs/hwmon
        └── optionale Storage-Erweiterungen
```

### Erfolgsdefinition

Die Portierung gilt als erfolgreich, wenn:

1. Windows-Funktionen und bestehende Einstellungen nicht regressieren.
2. Eine Linux-Version unter X11/XWayland ohne `pythonnet` und ohne Windows-DLLs startet.
3. CPU, RAM, Disk, Disk-I/O und Netzwerk auf beiden Plattformen funktionieren.
4. Linux mindestens CPU-/NVMe-Temperaturen und NVIDIA- beziehungsweise AMD-GPU-Metriken nach erkannten Fähigkeiten anbietet.
5. Sensor Explorer, Custom Sensors und Diagnose keine Objekte eines konkreten Providers mehr direkt verwenden.
6. Windows- und Linux-Artefakte reproduzierbar auf dem jeweiligen Betriebssystem gebaut und getestet werden.
7. Nicht vorhandene Sensoren als nicht verfügbar behandelt werden, ohne leere oder irreführende Widgets zu erzwingen.

## 2. Entscheidung zum `src/`-Layout

Ein `src/`-Layout ist für dieses Vorhaben sinnvoll. Es sollte jedoch als echtes installierbares Python-Paket umgesetzt werden:

```text
Hanluku-system-monitor/
├── pyproject.toml
├── src/
│   └── hanluku_system_monitor/
│       ├── __init__.py
│       ├── __main__.py
│       ├── main.py
│       ├── config/
│       ├── core/
│       ├── detachable/
│       ├── hardware/
│       ├── monitoring/
│       ├── tray/
│       ├── ui/
│       ├── utils/
│       └── assets/
├── tests/
├── packaging/
└── plans/
```

Nicht empfohlen ist eine Struktur wie `src/main.py`, `src/core/`, `src/ui/` mit manuell gesetztem `PYTHONPATH`. Das würde die Import- und Packaging-Probleme nur verschieben.

### Vorteile

- Tests importieren das installierte Paket und nicht zufällig Dateien aus dem Repository-Root.
- PyInstaller, Kommandozeilen-Einstiegspunkt und Plattform-Abhängigkeiten können zentral in `pyproject.toml` beschrieben werden.
- Paketdaten wie Icons, Fonts und Splash lassen sich explizit verwalten.
- Der Name `hanluku_system_monitor` bildet einen stabilen Python-Namespace.
- Windows- und Linux-Builds verwenden denselben installierten Anwendungskern.

### Risiken und Gegenmaßnahmen

- Viele Imports müssen mechanisch angepasst werden. Deshalb erfolgt die Verschiebung separat vor der Provider-Refaktorierung.
- Pfade relativ zu `__file__` müssen auf Paketressourcen oder einen zentralen Resource-Service umgestellt werden.
- Der PyInstaller-Einstiegspunkt und die Tests müssen gleichzeitig aktualisiert werden.
- Der Sprint darf keine fachlichen Sensoränderungen enthalten; dadurch bleiben Fehler leicht lokalisierbar.

## 3. Zielarchitektur

### 3.1 Plattformneutrale Domänenmodelle

Die Anwendung soll nur normalisierte Python-Modelle sehen:

```text
DeviceInfo
- id: stabiler interner Schlüssel
- provider: lhm | hwmon | nvml | amdgpu | ...
- native_id: ID des Quellsystems
- name
- kind: cpu | gpu | storage | motherboard | controller | network | other
- parent_id: optional

SensorInfo
- id: stabiler globaler Sensor-Schlüssel
- device_id
- native_id
- name
- kind: temperature | fan | voltage | clock | load | power | data | ...
- unit
- role: optionale kanonische Rolle wie cpu_package_temp oder gpu_core_temp
- readable
- metadata

SensorSnapshot
- timestamp
- values: sensor_id -> numerischer Wert
- errors: sensor_id -> strukturierter Lesefehler
```

### 3.2 Provider-Vertrag

Jeder Provider implementiert mindestens:

```text
start()
discover() -> HardwareCatalog
read(sensor_ids | None) -> SensorSnapshot
refresh(reset_cache=False) -> HardwareCatalog
diagnostics() -> DiagnosticReport
close()
capabilities() -> CapabilitySet
```

Der Vertrag muss ohne PySide6 testbar sein. Qt-Signale gehören in den `HardwareService` oder die Anwendungsschicht, nicht in die Provider.

### 3.3 Linux-Provider

`LinuxCompositeProvider` vereinigt mehrere Quellen und dedupliziert Sensoren:

- `LinuxHwmonProvider`: allgemeine Temperaturen, Lüfter, Spannungen, Leistung und Storage-Sensoren.
- `NvidiaNvmlProvider`: GPU-Auslastung, Temperatur, VRAM, Takte und Leistung.
- `AmdGpuProvider`: amdgpu-hwmon, Auslastung, VRAM und Takte.
- `LinuxStorageProvider`: nur falls hwmon/drivetemp nicht genügt; optionaler `smartctl`-Adapter.
- Intel-GPU-Unterstützung wird fähigkeitsbasiert ergänzt und nicht vorgetäuscht, wenn der Treiber keine Werte liefert.

### 3.4 Stabile IDs und Einstellungen

`/sys/class/hwmon/hwmonN` ist nicht als dauerhafte ID geeignet, weil sich `N` nach Neustarts ändern kann. Linux-IDs werden deshalb aus stabileren Merkmalen erzeugt, beispielsweise:

- realer Gerätepfad unter `/sys/devices`,
- PCI-Adresse oder GPU-UUID,
- Treiber-/Chipname,
- Sensorkanal und Label.

Custom Sensors erhalten ein versioniertes Schema:

```json
{
  "schema_version": 2,
  "provider": "nvml",
  "device_id": "gpu:nvidia:GPU-...",
  "sensor_id": "gpu:nvidia:GPU-...:temperature:core",
  "native_id": "temperature.gpu",
  "display_name": "GPU Temperatur",
  "unit": "°C"
}
```

Visuelle Einstellungen dürfen plattformübergreifend importiert werden. Hardwareauswahl und native Sensor-Identifier werden beim Import nur übernommen, wenn der Ziel-Provider kompatibel ist.

## 4. Sprintplan

### Sprint 0: Baseline sichern und Projekt paketierbar machen

Empfohlene Dauer: 1 Woche

#### Ziele

- Reproduzierbaren Ausgangszustand schaffen.
- Echtes `src/`-Layout und `pyproject.toml` einführen.
- Noch keine fachliche Linux- oder Sensoränderung vornehmen.

#### Arbeitspakete

1. Aktuelle Arbeitskopie und bestehende lokale Änderungen vor Beginn bewusst sichern beziehungsweise committen.
2. Paketnamen `hanluku_system_monitor` festlegen.
3. Module nach `src/hanluku_system_monitor/` verschieben.
4. Paketqualifizierte oder konsistente relative Imports einführen.
5. `__main__.py` und einen Console-/GUI-Entry-Point definieren.
6. Assets als Paketdaten behandeln; Resource-Zugriff zentralisieren.
7. Runtime-, Windows-, Linux- und Entwicklungsabhängigkeiten in `pyproject.toml` trennen.
8. `pythonnet` ausschließlich für Windows markieren.
9. Pytest auf das installierte Paket ausrichten.
10. Minimale CI für Windows und Linux einrichten, zunächst nur Unit-/UI-Offscreen-Tests.

#### Tests

- Importtest aus einem Verzeichnis außerhalb des Repository-Roots.
- `python -m hanluku_system_monitor` startet bis zur QApplication-Erzeugung.
- Alle bestehenden Tests laufen unverändert oder mit rein mechanisch angepassten Imports.
- Asset-Test findet Fonts, PNG-Icon und Splash aus dem installierten Paket.
- Linux-Abhängigkeitsauflösung installiert kein `pythonnet`.
- Windows-Abhängigkeitsauflösung installiert weiterhin `pythonnet`.

#### Abnahmekriterien

- Keine fachliche Verhaltensänderung.
- Keine Manipulation von `sys.path` im Anwendungscode.
- Tests laufen gegen eine Editable-Installation oder ein gebautes Wheel.
- Windows-PyInstaller-Build ist entweder weiterhin grün oder als explizit dokumentierter Folgeschritt in Sprint 2 markiert.

### Sprint 1: Provider-Vertrag und Test-Doubles

Empfohlene Dauer: 2 Wochen

#### Ziele

- Plattformgrenze definieren, bevor LHM verschoben wird.
- UI und Monitoring mit einem vollständig simulierten Provider betreiben können.

#### Arbeitspakete

1. `DeviceInfo`, `SensorInfo`, `HardwareCatalog`, `SensorSnapshot`, `CapabilitySet` und Fehlerklassen definieren.
2. `HardwareProvider` als `Protocol` oder abstrakte Basisklasse einführen.
3. `FakeHardwareProvider` mit deterministischen Geräten und Sensoren implementieren.
4. `HardwareService` als Lebenszyklus- und Auswahl-Fassade einführen.
5. Provider-Factory nach `sys.platform` definieren, jedoch noch LHM als aktuellen Standard verwenden.
6. Regeln für Einheiten, Sensorarten und kanonische Rollen dokumentieren.
7. ADRs für Repository, `src/`-Layout, Provider-Vertrag und X11-first ablegen.

#### Tests

- Provider-Contract-Test-Suite, die gegen jeden Provider wiederverwendet wird.
- Katalog enthält eindeutige Device- und Sensor-IDs.
- Snapshot enthält nur bekannte Sensoren.
- Nicht lesbarer Sensor erzeugt einen strukturierten Fehler, keinen Worker-Absturz.
- `start()` und `close()` sind idempotent.
- Refresh erhält stabile IDs bei unveränderter Hardware.
- Capability-Test blendet nicht unterstützte Metriken aus.

#### Abnahmekriterien

- Provider-Vertrag ist ohne Qt importier- und testbar.
- Fake-Provider kann CPU-, GPU-, Storage- und Custom-Sensor-Szenarien simulieren.
- Noch kein UI-Modul greift aufgrund neuer Arbeit direkt auf einen neuen nativen Provider zu.

### Sprint 2: LibreHardwareMonitor in einen Windows-Provider extrahieren

Empfohlene Dauer: 2 Wochen

#### Ziele

- Bestehendes Windows-Verhalten hinter dem Provider-Vertrag erhalten.
- `core/hardware_manager.py` von LHM-Initialisierung und DLL-Suche entlasten.

#### Arbeitspakete

1. DLL-Suche, `clr.AddReference`, `Computer.Open()` und `Computer.Close()` nach `WindowsLhmProvider` verschieben.
2. LHM-Geräte und Sensoren in normalisierte Modelle übersetzen.
3. Sensor-Mapping und Cache an Provider-IDs anpassen.
4. CPU-/GPU-Auswahl über Device-IDs abbilden.
5. Direkte Stringheuristik für Hardwaretypen durch explizite LHM-Typabbildung ersetzen.
6. Bekannte Fehlklassifikation vermeiden, bei der `amd` oder `intel` vor der GPU-Prüfung als CPU erkannt werden kann.
7. Diagnoseinformationen des Providers strukturieren.
8. Windows-DLLs ausschließlich in Windows-Packaging aufnehmen.

#### Tests

- Bestehende LHM-Fake-Objekte werden in `DeviceInfo` und `SensorInfo` übersetzt.
- `GpuAmd`, `GpuIntel` und `GpuNvidia` werden als GPU klassifiziert.
- Mehrere CPUs und GPUs bleiben auswählbar.
- Fehlende DLLs liefern einen Providerfehler, die Anwendung kann weiterhin Basismetriken anzeigen.
- Ungültige gespeicherte Auswahl fällt kontrolliert auf `auto` zurück.
- Cache-Reset und Refresh behalten die letzte Auswahl, sofern das Gerät noch existiert.
- Windows-Integrationstest öffnet und schließt einen echten LHM-Computer auf geeigneter Hardware.

#### Abnahmekriterien

- Kein Windows-DLL- oder `clr`-Import außerhalb des Windows-Providers und Windows-Packagings.
- Windows-Metriken entsprechen vor der Refaktorierung aufgezeichneten Referenz-Snapshots.
- Windows-Test- und EXE-Smoke-Test sind grün.

### Sprint 3: UI, Worker, Diagnose und Tray vollständig entkoppeln

Empfohlene Dauer: 2 Wochen

#### Ziele

- Keine LHM-Objekte mehr außerhalb des Windows-Providers.
- Fähigkeitsbasierte statt LHM-basierter UI-Steuerung.

#### Arbeitspakete

1. `SensorManager` auf Provider-Snapshots umstellen.
2. `HardwareMonitorWorker` von `lhm_support` auf Capability-/Providerstatus umstellen.
3. Sensor Explorer aus `HardwareCatalog` und `SensorSnapshot` aufbauen.
4. Tray-Hardwareauswahl aus normalisierten Devices erzeugen.
5. Storage- und Custom-Sensor-Widgets aus Sensorinformationen ableiten.
6. Shutdown ausschließlich über `HardwareService.close()` ausführen.
7. Diagnose, CSV-Export und spezifische Sensortests providerneutral machen.
8. Health Report um Providerstatus, Lesezeiten und Teilfehler erweitern.
9. Fehlende Fähigkeiten als `unsupported` statt als allgemeines `N/A` modellieren.

#### Tests

- Repository-Test verbietet `.Hardware`, `.Sensors`, `.SubHardware`, `.Value` und `clr` außerhalb des Windows-Providers und seiner Tests.
- UI-Test mit Fake-Provider für: keine GPU, eine GPU, mehrere GPUs und teilweise GPU-Fähigkeiten.
- Sensor Explorer zeigt verschachtelte Devices und Sensoren ohne native Objekte.
- Custom Sensor bleibt nach Worker-Neustart zugeordnet.
- Providerfehler stoppen nicht `psutil`-Basismetriken.
- Shutdown ruft `close()` genau einmal auf.
- Diagnose-CSV enthält stabile IDs, Provider, Einheit und aktuellen Wert.

#### Abnahmekriterien

- Eine Anwendung mit `NullHardwareProvider` startet und zeigt CPU/RAM/Disk/Netzwerk.
- Alle UI-Komponenten funktionieren mit `FakeHardwareProvider`.
- Keine Produktionsdatei außerhalb des Windows-Providers kennt LHM-Typen.

### Sprint 4: Linux-Basisprovider und erster lauffähiger Linux-Prototyp

Empfohlene Dauer: 2 Wochen

#### Ziele

- Anwendung unter Linux X11 ohne Windows-Komponenten starten.
- Allgemeine Linux-Sensoren entdecken und lesen.

#### Arbeitspakete

1. `LinuxCompositeProvider` und `LinuxHwmonProvider` einführen.
2. Strategie festlegen: zunächst `psutil.sensors_*` plus `sensors -j`, später optional direkte `libsensors`-Bindung.
3. Temperatursensoren, Lüfter und vorhandene hwmon-Metriken normalisieren.
4. CPU-Package-Sensor anhand Rollen/Labels wählen, aber alternative Sensoren im Explorer erhalten.
5. NVMe-/drivetemp-Sensoren als Storage-Geräte klassifizieren.
6. Stabile IDs aus realem sysfs-Gerätepfad, Kanal und Label erzeugen.
7. Fehlendes `sensors` als optionale Capability behandeln.
8. Konfigurationspfade auf `XDG_CONFIG_HOME` beziehungsweise `QStandardPaths` umstellen.
9. Linux-Startskript nur für Entwicklung bereitstellen; Produktstart erfolgt später über Paket/`.desktop`.

#### Tests

- Parser-Fixtures für mehrere `sensors -j`-Ausgaben: AMD CPU, Intel CPU, NVMe, Mainboard und unvollständige Werte.
- Fake-sysfs-Baum testet stabile IDs trotz anderer `hwmonN`-Nummer.
- Milligrad, Millivolt, Mikrowatt und Hertz werden korrekt normalisiert.
- Fehlende Labels erzeugen eindeutige Fallback-Namen.
- Nicht numerische, leere oder verschwundene Dateien erzeugen Teilfehler ohne Absturz.
- Linux-App-Smoke-Test mit Null-/Fake-Provider unter `QT_QPA_PLATFORM=offscreen`.
- X11-Smoke-Test unter Xvfb: Prozess startet, zeigt mindestens ein Widget und beendet sich sauber.

#### Abnahmekriterien

- Linux startet ohne `clr`, LHM-DLLs oder Administratorrechte.
- CPU-, RAM-, Netzwerk- und I/O-Daten funktionieren.
- Auf einem Rechner mit hwmon werden verfügbare CPU-/NVMe-Temperaturen angezeigt.
- Ohne lm-sensors bleibt die Anwendung nutzbar und erklärt die fehlende Capability.

### Sprint 5: Linux-GPU-Unterstützung

Empfohlene Dauer: 2 Wochen

#### Ziele

- NVIDIA und AMD als getrennte optionale Provider integrieren.
- UI pro GPU nur tatsächlich vorhandene Metriken anbieten.

#### Arbeitspakete

1. `NvidiaNvmlProvider` mit GPU-UUID als stabiler ID implementieren.
2. NVIDIA-Metriken: Temperatur, Auslastung, VRAM used/total, Core-/Memory-Clock und Power.
3. NVML-Initialisierung, Shutdown und Fehlercodes kapseln.
4. `AmdGpuProvider` auf Basis von DRM-sysfs und amdgpu-hwmon implementieren.
5. AMD-Metriken: Core-/Hotspot-/Memory-Temperatur soweit vorhanden, Auslastung, VRAM, Takte und Power.
6. Doppelte hwmon-/GPU-Sensoren anhand Device-ID und Rolle deduplizieren.
7. Multi-GPU-Auswahl und `auto`-Regeln definieren.
8. Intel-GPU-Erkennung als capability-basierter Fallback untersuchen; nicht verfügbare Werte nicht simulieren.

#### Tests

- NVML-Adaptertests mit gefaktem NVML-Modul und einzelnen `NOT_SUPPORTED`-Antworten.
- NVIDIA-Einheiten für Bytes, MiB, MHz und Milliwatt werden korrekt konvertiert.
- AMD-Fake-sysfs für dGPU, APU und teilweise vorhandene Attribute.
- Deduplikation verhindert doppelte GPU-Temperatur aus hwmon und Spezialprovider.
- Multi-GPU-Auswahl bleibt nach Refresh stabil.
- GPU-Ausfall während des Betriebs deaktiviert nur den betroffenen Provider.
- Hardwareintegration auf mindestens einem NVIDIA-Linux-System und, vor Release, einem AMD-System.

#### Abnahmekriterien

- NVIDIA-Testsystem zeigt alle vom Gerät unterstützten Kernmetriken.
- AMD-Testsystem zeigt alle durch amdgpu tatsächlich bereitgestellten Kernmetriken.
- Nicht unterstützte Hotspot-/Memory-Temperaturen erscheinen nicht als kaputte Widgets.
- Ende dieses Sprints ist der technische Linux-X11-MVP erreicht.

### Sprint 6: Custom Sensors, Diagnose, Cache und Migration

Empfohlene Dauer: 2 Wochen

#### Ziele

- Funktionsparität für Sensor Explorer und Custom Sensors herstellen.
- Bestehende Windows-Einstellungen sicher migrieren.

#### Arbeitspakete

1. Settings-Schema versionieren.
2. Alte LHM-Custom-Sensoren in das neue providerbezogene Schema migrieren.
3. Plattformfremde Custom Sensors beim Import erhalten, aber deaktivieren und erklären.
4. Visuelle Einstellungen von Hardwarebindungen trennen.
5. Sensorcache pro Provider und Hardwarefingerprint strukturieren.
6. Explorer um Provider, Einheit, Rolle, native ID und Lesestatus erweitern.
7. Export/Import und Layoutdateien auf Abwärtskompatibilität prüfen.
8. Diagnosebericht um Desktop-Backend, Provider-Status, Berechtigungen und optionale Systemwerkzeuge ergänzen.

#### Tests

- Migration realer alter `settings.json`-Fixtures.
- Migration ist idempotent und erzeugt vor einer schreibenden Änderung ein Backup.
- Windows-Custom-Sensor bleibt unter Windows funktionsfähig.
- Derselbe Sensor wird unter Linux als inkompatibel markiert statt falsch zugeordnet.
- Linux-Custom-Sensor bleibt bei geänderter `hwmonN`-Nummer stabil.
- Import visueller Einstellungen überschreibt keine gültige lokale Hardwareauswahl.
- Cache-Korruption führt zu kontrollierter Neuerkennung.

#### Abnahmekriterien

- Bestehende Windows-Benutzer verlieren keine Einstellungen.
- Custom Sensors funktionieren auf beiden Plattformen providerneutral.
- Hardwarebezogene Importkonflikte werden sichtbar und nachvollziehbar behandelt.

### Sprint 7: Linux-Desktopintegration und X11-Overlay-Härtung

Empfohlene Dauer: 2 Wochen

#### Ziele

- Overlay-Verhalten auf realen Linux-Desktops absichern.
- Tray, Multimonitor und Layoutwiederherstellung prüfen.

#### Arbeitspakete

1. X11-/XWayland-Erkennung und Diagnosehinweis einführen.
2. Native Wayland-Sitzung erkennen und Einschränkungen klar kommunizieren.
3. Frameless/Tool/Always-on-top-Verhalten auf Cinnamon, KDE und mindestens einem weiteren Window Manager testen.
4. Gruppieren, magnetisches Docking, Multimonitor und Skalierungsfaktoren prüfen.
5. Tray auf StatusNotifier-/klassischen Tray-Umgebungen testen.
6. No-Tray-Fallback unter GNOME beziehungsweise absichtlich deaktiviertem Tray testen.
7. `.desktop`-Datei, PNG-Icon, Kategorien und Startkommando vorbereiten.
8. Autostart nur als explizite optionale Einstellung konzipieren; keine stillschweigende Aktivierung.

#### Tests

- X11-End-to-End: Widget verschieben, Position speichern, Anwendung neu starten, Position wiederherstellen.
- Zwei Widgets vertikal und horizontal gruppieren und nach Neustart wiederherstellen.
- Multimonitor-Test mit negativer und positiver Bildschirmkoordinate.
- Skalierungstests mit 100 %, 125/150 % soweit Desktop unterstützt und 200 %.
- Always-on-top an/aus, Position lock und Overlay hide/show.
- Tray vorhanden und Tray nicht vorhanden.
- Native Wayland: Anwendung darf nicht abstürzen; nicht garantierbare Positionierung wird als Einschränkung ausgewiesen.

#### Abnahmekriterien

- Cinnamon/X11 ist vollständig unterstützt.
- Mindestens KDE X11/XWayland besteht die Kernfälle.
- Unter fehlendem Tray bleibt die Anwendung steuer- und beendbar.
- Native Wayland wird nicht fälschlich als vollständig kompatibel beworben.

### Sprint 8: Packaging und Release-Pipeline

Empfohlene Dauer: 2 Wochen

#### Ziele

- Reproduzierbare Windows- und Linux-Artefakte bauen.
- Installation, Upgrade und Deinstallation testen.

#### Arbeitspakete

1. `packaging/windows.spec` und `packaging/linux.spec` trennen.
2. Windows: DLLs, `.ico`, `pythonnet` und UAC-Verhalten explizit halten.
3. Linux: keine Windows-DLLs, kein `pythonnet`, PNG-Icon und Linux-Runtime-Hooks.
4. Linux-Build auf einer festgelegten älteren Basisdistribution erstellen, um glibc-Kompatibilität zu kontrollieren.
5. Zuerst `.deb` für Ubuntu/Mint und optional AppImage bereitstellen.
6. Externe optionale Abhängigkeiten wie lm-sensors klar erkennen und dokumentieren.
7. CI-Matrix baut jedes Ziel auf seinem nativen Betriebssystem.
8. Checksums, Versionsnummer, Changelog und Drittanbieterhinweise automatisieren.

#### Tests

- Windows-EXE startet auf sauberer Windows-VM ohne Entwicklerumgebung.
- Linux-Artefakt startet auf sauberer Mint-/Ubuntu-VM ohne System-Pythonpakete.
- Installations-, Upgrade- und Deinstallationstest für `.deb`.
- AppImage-Smoke-Test auf mindestens zwei Distributionen, falls angeboten.
- Artefakt enthält auf Linux keine LHM-DLL und kein `pythonnet`.
- Artefakt enthält Fonts, Icons, Splash und Übersetzungen.
- Anwendung schreibt nur in vorgesehene Config-/Cache-/Log-Verzeichnisse.
- Build aus einem Release-Tag ist reproduzierbar dokumentiert.

#### Abnahmekriterien

- Eine GitHub-Release kann Windows- und Linux-Artefakte derselben Version enthalten.
- Buildfehler einer Plattform blockieren deren Release; es wird kein teilweise ungetestetes Artefakt veröffentlicht.
- Start-, Upgrade- und Deinstallationswege sind dokumentiert.

### Sprint 9: Beta-Härtung und Release Candidate

Empfohlene Dauer: 2 Wochen

#### Ziele

- Stabilität auf realer Hardware nachweisen.
- Performance, Fehlerdiagnose und Dokumentation releasefähig machen.

#### Arbeitspakete

1. Hardware-/Desktop-Testmatrix abarbeiten.
2. Langzeittest mit Verlaufsschreibung und mehreren Sensoren durchführen.
3. Provider-Latenzen messen und langsame Quellen mit getrennten Intervallen oder Cache behandeln.
4. Hotplug, Suspend/Resume, GPU-Treiberneustart und Monitorwechsel testen.
5. Berechtigungsfehler verständlich melden; GUI niemals pauschal als root starten.
6. Linux- und Windows-Dokumentation vereinheitlichen.
7. Bekannte Einschränkungen pro Desktop, GPU-Treiber und Sensorquelle dokumentieren.
8. Release Candidate einfrieren und nur noch blockerrelevante Fehler beheben.

#### Tests

- 8-Stunden-Soak-Test ohne Worker-Abbruch und ohne unbeschränktes Speicherwachstum.
- Verlauf aktiviert, mehrere Custom Sensors, 1- bis 2-Sekunden-Anzeigeintervall.
- Suspend/Resume erzeugt keine dauerhaft falschen I/O-Spitzen.
- Entfernte oder kurzzeitig nicht erreichbare Sensoren erholen sich nach Backoff/Refresh.
- Beschädigte Settings-, Cache- und History-Dateien werden kontrolliert behandelt.
- Installiertes Artefakt wird mit deaktiviertem Netzwerk getestet.
- Regressionstest aller Windows-Kernfunktionen.

#### Abnahmekriterien

- Keine offenen Blocker oder Datenverlustfehler.
- Alle Muss-Fälle der Plattformmatrix sind dokumentiert bestanden.
- Release Notes nennen X11/XWayland als primäres Linux-Ziel und beschreiben Wayland korrekt.

### Folgevorhaben W: Native Wayland-Unterstützung

Dieses Vorhaben beginnt erst nach einem stabilen Linux-X11-Release.

#### Forschungsfragen

1. Kann ein einzelnes transparentes Top-Level-Fenster alle Sensorwidgets als interne Widgets aufnehmen?
2. Welche Funktionen bleiben ohne kontrollierbare globale Fensterposition erhalten?
3. Ist Layer Shell für KDE/wlroots ausreichend und wie wird GNOME behandelt?
4. Ist eine reduzierte native-Wayland-Betriebsart akzeptabel?

#### Prototypen

- Prototyp A: ein normales Top-Level-Fenster mit internem Docking.
- Prototyp B: Layer-Shell-Overlay auf unterstützten Compositors.
- Prototyp C: XWayland als bewusst angebotener Kompatibilitätsmodus.

#### Entscheidungstor

Nach dem Prototyp wird per ADR entschieden:

- nativer gemeinsamer Wayland-Modus,
- compositor-spezifische Modi,
- oder dauerhaft XWayland für die vollständige Overlay-Funktion.

## 5. Durchgehende Teststrategie

### 5.1 Testpyramide

1. Unit-Tests
   - Modelle, ID-Bildung, Einheiten, Parser, Mapping und Capability-Logik.
   - Schnell, ohne Qt und ohne echte Hardware.

2. Provider-Contract-Tests
   - Dieselbe Suite gegen Fake-, LHM-, hwmon-, NVML- und amdgpu-Provider.
   - Native Zugriffe werden bei Unit-Tests gefakt.

3. Integrations-Tests
   - Temporäre Fake-sysfs-Bäume, aufgezeichnete `sensors -j`-Fixtures und simulierte NVML-Antworten.
   - Echte Provider-Tests nur auf passenden Runnern beziehungsweise Testrechnern.

4. UI-Tests
   - Qt-Offscreen mit Fake-Provider für Logik und Darstellung.
   - Keine Annahme, dass Offscreen-Tests Fensterpositionierung beweisen.

5. Desktop-End-to-End-Tests
   - X11/Xvfb für automatisierbare Start-/Move-/Restart-Fälle.
   - Reale Cinnamon-/KDE-Tests für Window-Manager- und Tray-Verhalten.

6. Artefakt-Smoke-Tests
   - Gebaute EXE, `.deb` und AppImage werden als Endprodukt gestartet.

7. Hardware-Akzeptanztests
   - Kleine manuelle Matrix, weil CI keine reale Sensorvielfalt simulieren kann.

### 5.2 Vorgeschlagene CI-Matrix

```text
Linux, Python 3.11
- Unit + Provider Contracts + Qt Offscreen

Linux, Python 3.12
- Unit + Provider Contracts + Qt Offscreen

Windows, Python 3.11
- Unit + Provider Contracts + Qt Offscreen
- Windows-LHM-Adaptertests

Windows, Python 3.12
- mindestens Import- und Unit-Tests, sofern offiziell unterstützt

Linux X11/Xvfb
- Start, Fenstererzeugung, grundlegender Lifecycle

Release Jobs
- Windows-Artefakt auf Windows
- Linux-Artefakte auf Linux
```

Die tatsächlich unterstützten Python-Versionen werden in Sprint 0 verbindlich festgelegt. Der aktuelle Windows-Launcher erwartet Python 3.11; eine Erweiterung auf 3.12 erfolgt nur nach grünem Testlauf.

### 5.3 Hardware- und Desktopmatrix

Muss vor dem ersten stabilen Linux-Release:

| Plattform | Hardware/Desktop | Muss-Fälle |
|---|---|---|
| Windows | Intel/AMD CPU + NVIDIA GPU | LHM, Auswahl, Custom Sensors, EXE |
| Windows | AMD GPU oder Intel GPU | korrekte Klassifikation und Capability-Verhalten |
| Linux | AMD-CPU + NVIDIA-GPU | hwmon + NVML, X11, Multi-GPU-Auswahl soweit vorhanden |
| Linux | AMD-GPU/APU | amdgpu-Temperatur, Last, VRAM und optionale Metriken |
| Linux | NVMe | Storage-Temperatur und stabile ID |
| Linux | Cinnamon X11 | Overlay, Docking, Tray, Layoutrestore |
| Linux | KDE X11/XWayland | Overlay, Always-on-top, Tray |
| Linux | Desktop ohne Tray | sichtbares Fallback-Fenster |
| Linux | native Wayland-Sitzung | kontrollierter Start und klare Einschränkungsdiagnose |

Soll nach Möglichkeit:

- Intel-iGPU-System,
- mehrere Monitore mit gemischter Skalierung,
- SATA-/SAS-Laufwerk mit drivetemp oder smartctl,
- Laptop mit Suspend/Resume und wechselndem Netzbetrieb.

## 6. Qualitäts- und Release-Gates

Jeder Sprint muss folgende Gates erfüllen:

1. Neue Providerfunktion besitzt Unit- und Contract-Tests.
2. Windows-Regressionen bleiben grün.
3. Keine nativen Providerobjekte dringen in UI oder Datenverarbeitung ein.
4. Fehlerpfade werden getestet, nicht nur erfolgreiche Sensorwerte.
5. Migrationen besitzen Vorher-/Nachher-Fixtures und sind idempotent.
6. Dokumentation und Changelog werden im selben Sprint aktualisiert.
7. Ein Sprint wird nicht abgeschlossen, wenn nur ein Entwicklungsstart funktioniert, das gebaute Artefakt aber ungetestet ist.

Zusätzliche Release-Gates:

- keine bekannten Crash- oder Datenverlustfehler,
- alle Artefakt-Smoke-Tests grün,
- Drittanbieter-Lizenzen und Abhängigkeiten dokumentiert,
- Config-/Cache-Migration mit Backup getestet,
- bekannte Hardware- und Wayland-Einschränkungen sichtbar dokumentiert,
- Windows- und Linux-Version tragen dieselbe Anwendungs- und Schemasemantik.

## 7. Risiken und Gegenmaßnahmen

| Risiko | Auswirkung | Gegenmaßnahme |
|---|---|---|
| Wayland verbietet freie Top-Level-Positionierung | Docking und Layoutrestore funktionieren nicht wie unter Windows | X11/XWayland zuerst; Wayland separat prototypisieren |
| Linux-Treiber liefern unterschiedliche Sensoren | Funktionsumfang variiert je Hardware | Capability-basiertes UI, keine erzwungenen Widgets |
| `hwmonN` ändert sich | Custom Sensors verlieren Zuordnung | IDs aus realem Gerätepfad, PCI/UUID, Kanal und Label |
| Doppelte Sensoren aus hwmon und GPU-Provider | Doppelte Widgets oder widersprüchliche Werte | Prioritäts- und Deduplizierungsregeln |
| Sensorquelle ist langsam | Worker verpasst Aktualisierungsintervall | Messung, Caching und getrennte Polling-Intervalle |
| Storage-Sensor benötigt Rechte | Temperatur fehlt oder verleitet zu root-Start | optionale Capability, dokumentierte Rechte, später kleiner Helper |
| Zwei große Refaktorierungen gleichzeitig | Fehler schwer zu lokalisieren | `src/`-Umzug und Provider-Umbau in getrennten Sprints |
| Windows regressiert während Linux-Arbeit | bestehende Nutzer verlieren Funktionen | Snapshot-/Contract-Tests und Windows-CI in jedem Sprint |
| PyInstaller-Linux-Artefakt ist distroabhängig | Startfehler durch glibc/Systembibliotheken | auf festgelegter älterer Basis bauen und auf mehreren Distributionen testen |

## 8. Meilensteine

### M1: Saubere gemeinsame Paketbasis

Nach Sprint 1:

- echtes `src/`-Layout,
- installierbares Paket,
- CI-Basis,
- Provider-Vertrag und Fake-Provider.

### M2: Windows hinter sauberer Plattformgrenze

Nach Sprint 3:

- Windows-LHM ist ein isolierter Provider,
- UI, Worker, Tray und Diagnose sind providerneutral,
- Windows-Verhalten ist regressionstestbar.

### M3: Linux-X11-MVP

Nach Sprint 5:

- Linux startet ohne Windows-Komponenten,
- Basismetriken, allgemeine Temperaturen und NVIDIA/AMD nach Capability,
- grundlegender X11-Smoke-Test.

### M4: Linux Beta

Nach Sprint 7:

- Custom Sensors und Migration,
- Sensor Explorer und Diagnose,
- getestete X11-Desktopintegration.

### M5: Plattformübergreifender Release Candidate

Nach Sprint 9:

- Windows- und Linux-Artefakte,
- Hardware-/Desktopmatrix,
- Soak-Tests und Release-Dokumentation.

## 9. Nicht-Ziele des ersten Linux-Releases

- Vollständige native Wayland-Parität mit frei positionierten Einzelfenstern.
- Garantierte Unterstützung jedes Mainboard- oder Embedded-Controller-Sensors.
- Schreibender Hardwarezugriff wie Lüfterkurven oder Power-Limits.
- Start der gesamten GUI als root.
- Automatische verlustfreie Zuordnung eines Windows-LHM-Custom-Sensors zu einer fachlich ähnlichen Linux-Sensorquelle.
- Gleichzeitige macOS-Portierung.

## 10. Zusammenfassung der empfohlenen Reihenfolge

1. `src/`-Layout sauber und isoliert einführen.
2. Provider-Vertrag und Fake-Provider erstellen.
3. Windows-LHM hinter den Vertrag verschieben.
4. Alle Verbraucher von LHM-Objekten entkoppeln.
5. Linux-hwmon-Basis umsetzen.
6. NVIDIA und AMD ergänzen.
7. Einstellungen und Custom Sensors migrieren.
8. X11-Desktopverhalten härten.
9. Plattformnative Builds und Release-Pipeline erstellen.
10. Erst danach native Wayland-Unterstützung untersuchen.

Diese Reihenfolge minimiert das Risiko, weil nach jedem Meilenstein eine funktionsfähige Windows-Anwendung erhalten bleibt und Linux schrittweise über denselben stabilen Vertrag hinzukommt.
