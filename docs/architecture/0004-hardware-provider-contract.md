# ADR 0004: Normalisierter Hardware-Provider-Vertrag

Status: akzeptiert

Datum: 2026-08-13

## Kontext

LibreHardwareMonitor, Linux `hwmon`, NVML und AMD DRM/sysfs haben inkompatible
Objekt-, ID-, Einheiten- und Fehlerkonzepte. UI und Worker dürfen diese nativen
Details nicht kennen.

## Entscheidung

Jede Quelle implementiert `HardwareProvider` mit `start`, `discover`, `read`,
`refresh`, `diagnostics` und idempotentem `close`. Die Grenze überqueren nur
immutable `DeviceInfo`, `SensorInfo`, `HardwareCatalog`, `SensorSnapshot` und
`SensorReadError`. Werte verwenden die kanonischen Einheiten aus
`docs/hardware-model.md`; bekannte Anwendungsmetriken werden über `MetricRole`
statt Namen zugeordnet.

Der `LinuxCompositeProvider` priorisiert GPU-Spezialprovider gegenüber generischem
`hwmon`, dedupliziert Rollen über PCI-Identitäten und isoliert Quellfehler. Der
`HardwareService` ist die einzige Fassade der Anwendungsschicht.

## Konsequenzen

- Provider bleiben Qt-frei und mit Fixtures testbar.
- Teilfehler werden pro Sensor gemeldet und stoppen andere Quellen nicht.
- IDs sind stabil und providerqualifiziert; native IDs bleiben nur Metadaten.
- Neue Provider müssen die wiederverwendbaren Contract-Anforderungen erfüllen.
