# ADR 0001: Eine gemeinsame plattformübergreifende Codebasis

Status: akzeptiert

Datum: 2026-08-13

## Kontext

Die Anwendung war direkt an LibreHardwareMonitor-, .NET- und Windows-Objekte gekoppelt. Eine separate Linux-Kopie hätte UI, Layout, Verlauf, Alarmierung und Einstellungen dupliziert und dauerhaft auseinanderlaufen lassen.

## Entscheidung

Windows und Linux bleiben in einem Repository und im installierbaren Paket `hanluku_system_monitor`. Gemeinsame Anwendungsschichten verwenden ausschließlich `DeviceInfo`, `SensorInfo`, `HardwareCatalog`, `SensorSnapshot`, `CapabilitySet` und den `HardwareService`.

Native Zugriffe liegen ausschließlich unter `hardware/providers/`:

- Windows: LibreHardwareMonitor über `pythonnet`.
- Linux: `hwmon`, NVIDIA NVML und AMD DRM/sysfs in einem Composite-Provider.

Abhängigkeiten, PyInstaller-Spezifikationen und Release-Artefakte sind plattformspezifisch, die Fachlogik ist gemeinsam.

## Konsequenzen

- Neue Provider können ohne Änderungen am UI-Vertrag ergänzt werden.
- Fehlende Sensoren werden über Fähigkeiten ausgedrückt, nicht durch Dummywerte.
- Windows-DLLs und `pythonnet` werden nicht in Linux-Artefakte aufgenommen.
- Providerverhalten braucht Contract-Tests, und native Providerobjekte dürfen die Providergrenze nicht überschreiten.
