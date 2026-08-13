# Release- und Installationsablauf

## Voraussetzungen und Versionsführung

Die Version wird synchron in `pyproject.toml`,
`src/hanluku_system_monitor/__init__.py` und `CHANGELOG.md` gepflegt. Ein Release
wird aus einem signierten oder annotierten Tag im Format `v<PEP-440-Version>`
gebaut, zum Beispiel `v1.1.1b0`. Vor dem Tag müssen beide nativen CI-Jobs grün
sein und die manuellen Freigabegates im Portierungsplan dokumentiert werden.

```bash
git tag -a v1.1.1b0 -m "Hanluku System Monitor 1.1.1 beta"
git push origin v1.1.1b0
```

Ein `v*`-Tag startet Linux- und Windows-Builds auf nativen Runnern. Erst wenn
Tests, Artefakt-Smokes und der Debian-Lebenszyklustest bestanden sind, erstellt
CI eine GitHub-Release mit `.deb`, portablem Linux-Archiv, Windows-EXE und
SHA-256-Dateien. Abhängigkeiten werden auf Ubuntu 22.04 beziehungsweise dem
aktuellen Windows-Runner installiert; für byte-identische Builds wäre zusätzlich
ein vollständig eingefrorener Dependency-/Runner-Snapshot nötig.

## Lokaler Linux-Build

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
scripts/build-linux.sh
scripts/build-deb.sh
.venv/bin/python scripts/generate-checksums.py "dist/*.deb"
(cd dist && sha256sum -c SHA256SUMS.txt)
```

## Installation, Upgrade und Entfernung (`.deb`)

```bash
sudo apt install ./dist/hanluku-system-monitor_<version>_<arch>.deb
hanluku-system-monitor
sudo apt install ./dist/hanluku-system-monitor_<new-version>_<arch>.deb
sudo apt remove hanluku-system-monitor
```

Die Entfernung löscht die Anwendung, aber nicht die Benutzereinstellungen unter
`${XDG_CONFIG_HOME:-~/.config}/Hanluku-system-monitor`. Diese können anschließend
bewusst manuell gelöscht werden. Die Anwendung soll nicht als root gestartet
werden.

## Manuelle Release-Gates

Vor einem stabilen Linux-Release bleiben die im Plan markierten Realhardware- und
Desktopprüfungen verpflichtend: Windows/LHM, AMD-GPU, Cinnamon und KDE unter
X11/XWayland, Multi-Monitor/Skalierung, Suspend/Resume sowie der 8-Stunden-Soak.
