# Linux-Unterstützung

## Unterstützter Umfang

Die erste Linux-Version zielt auf X11 und XWayland. Getestet werden CPU/RAM, Laufwerksauslastung und -I/O, Netzwerk, `hwmon`-Temperaturen, NVIDIA NVML sowie AMD `amdgpu`-Daten. Die Oberfläche zeigt nur Sensorrollen an, die der aktuelle Rechner tatsächlich bereitstellt.

Native Wayland-Sitzungen dürfen starten, können globale Positionen mehrerer Overlay-Fenster aber nicht zuverlässig kontrollieren. Für das vollständige Layout-, Docking- und Wiederherstellungsverhalten sollte eine X11-Sitzung verwendet oder die Anwendung mit `QT_QPA_PLATFORM=xcb` über XWayland gestartet werden.

## Entwicklung und Start

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
scripts/run-dev-linux.sh
```

Das Startskript entfernt ein eventuell geerbtes `LD_LIBRARY_PATH`, weil fremde Qt-Bibliotheken (beispielsweise aus wissenschaftlichen SDKs) andernfalls mit dem gebündelten PySide6 kollidieren können.

Nach der Einrichtung stehen im Projekt-Root zwei anklickbare Starter bereit:

- `start-hanluku-system-monitor.desktop` erstellt bei Bedarf automatisch die
  lokale `.venv`, installiert die Laufzeitabhängigkeiten und startet die GUI.
- `create-project-backup.desktop` öffnet ein Terminal und erstellt über
  `create-project-backup.sh` eine geprüfte Projektsicherung samt Git-Historie.

Bei GNOME, KDE oder einem Dateimanager kann beim ersten Doppelklick die explizite
Freigabe als vertrauenswürdiger Starter erforderlich sein. Das Backup-Archiv ist
nicht verschlüsselt und sollte anschließend an einen geschützten Ort verschoben
werden. Build-Ausgaben, Cache-Verzeichnisse, virtuelle Umgebungen und ältere
Backup-Archive werden ausgeschlossen.

Die automatische Einrichtung benötigt Python 3.11 oder neuer samt `venv`-Modul
und beim ersten Lauf eine Internetverbindung für noch nicht lokal verfügbare
Python-Pakete. Das Launcher-Protokoll liegt unter
`~/.cache/Hanluku-system-monitor/launcher.log` beziehungsweise unter dem durch
`XDG_CACHE_HOME` vorgegebenen Pfad.

## Sensorquellen

- `linux_hwmon`: liest `/sys/class/hwmon` ohne Root-Rechte und normalisiert Kernel-Einheiten.
- `nvidia_nvml`: liest NVIDIA-Temperatur, Last, VRAM, Takte und Leistung. Benötigt einen funktionsfähigen NVIDIA-Treiber.
- `amdgpu`: liest DRM/sysfs und den zugehörigen `hwmon`-Baum für AMD-GPUs.
- Intel-GPUs werden fähigkeitsbasiert über ihre verfügbaren Kernel-`hwmon`-Kanäle erfasst; fehlende Werte werden nicht simuliert.

Die IDs beruhen auf realen Gerätepfaden, PCI-/DRM-Identität beziehungsweise NVIDIA-UUID und nicht auf dem instabilen Namen `hwmonN`.

## Konfiguration

Standardpfad:

```text
~/.config/Hanluku-system-monitor
```

Wenn `XDG_CONFIG_HOME` gesetzt ist, wird dieser Basispfad verwendet. Einstellungen aus älteren Versionen werden automatisch auf Schema 2 migriert. Alte Windows-Custom-Sensoren bleiben erhalten. Auf einem System ohne passenden Provider werden sie als inkompatibel erklärt und zur Laufzeit deaktiviert; die ursprüngliche Aktivierungspräferenz bleibt für einen späteren Wechsel zurück zu Windows erhalten.

## Autostart

Die Anwendung richtet keinen Autostart stillschweigend ein. Für den ersten
Linux-Release ist Autostart bewusst nur als spätere, explizit vom Benutzer
aktivierte Option vorgesehen. Distributionen oder Benutzer können bis dahin die
installierte Desktop-Datei gezielt in ihre Sitzungskonfiguration aufnehmen.

## Build und Debian-Paket

```bash
scripts/build-linux.sh
scripts/build-deb.sh
```

Ergebnisse:

```text
dist/hanluku-system-monitor/
dist/hanluku-system-monitor_<version>_<arch>.deb
```

Der Linux-Build enthält keine Windows-DLLs, kein `pythonnet` und kein LibreHardwareMonitor. Release-Builds sollten auf Ubuntu 22.04 oder einer vergleichbar alten Zielbasis erzeugt und anschließend auf einer sauberen Ubuntu-/Mint-VM getestet werden.

Der vollständige Installations-, Upgrade-, Deinstallations- und Tag-Ablauf steht
in [`docs/release.md`](release.md). Lizenzhinweise werden im portablen Bundle und
unter `/usr/share/doc/hanluku-system-monitor` installiert.

## Diagnose

Unter `Konfiguration -> Sensor-Diagnose` zeigt der Sensor Explorer den normalisierten Katalog samt Provider, Einheit und stabiler Sensor-ID. Die vollständige Diagnose enthält außerdem den Desktop-Sitzungsmodus und Fehler einzelner Provider. Ein fehlerhafter Sensor blockiert nicht die übrigen Quellen.
